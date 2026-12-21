//! Ce que l'app fait pour la page, en plus de la montrer:
//!  - le partage (outils/partager.py) lance d'un clic, sans fenetre console:
//!    la page montre l'etape en cours, puis le lien et son QR code, et
//!    l'arrete. Il s'arrete aussi quand l'app se ferme (partager.py surveille
//!    l'app: un partage que plus rien ne montre ne reste pas ouvert);
//!  - l'installation sur ce PC, pour l'utilisateur seul (pas besoin d'etre
//!    administrateur): l'exe dans %LOCALAPPDATA%\Programs\Netflox, un
//!    raccourci dans le menu Demarrer, et une entree dans « Applications
//!    installees » de Windows pour la desinstaller proprement. Les donnees
//!    (%APPDATA%\Netflox) et la bibliotheque ne sont jamais touchees;
//!  - l'etat des mises a jour (maj.rs fait le travail).

use crate::{journal, maj};
use serde_json::{json, Value};
use std::env;
use std::fs;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;
use windows::core::{Interface, HSTRING};
use windows::Win32::Foundation::{CloseHandle, ERROR_ACCESS_DENIED};
use windows::Win32::Foundation::FILETIME;
use windows::Win32::System::Threading::{GetExitCodeProcess, GetProcessTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION};

/// Sans fenetre console (CREATE_NO_WINDOW).
pub const SANS_FENETRE: u32 = 0x0800_0000;
pub const AUMID: &str = "VirgileZZZ.Netflox";

pub fn processus_vivant(pid: u32) -> bool {
    if pid == 0 {
        return false;
    }
    unsafe {
        match OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) {
            Ok(h) => {
                let mut code = 0u32;
                let ok = GetExitCodeProcess(h, &mut code).is_ok();
                let _ = CloseHandle(h);
                ok && code == 259 // STILL_ACTIVE
            }
            // refuse: il existe, il n'est pas a nous
            Err(e) => e.code() == ERROR_ACCESS_DENIED.to_hresult(),
        }
    }
}

/// Le processus `pid` est-il ne apres `moment` (a une seconde pres) ?
/// Un fichier d'etat laisse par un partage coupe net (PC eteint, processus
/// tue) garde son pid; Windows peut le redonner a un autre programme, ne
/// forcement apres la derniere ecriture du fichier. Dans le doute: non.
fn ne_apres(pid: u32, moment: std::time::SystemTime) -> bool {
    use std::time::{Duration, UNIX_EPOCH};
    unsafe {
        let Ok(h) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) else { return false };
        let (mut creation, mut fin, mut noyau, mut user) = (FILETIME::default(), FILETIME::default(), FILETIME::default(), FILETIME::default());
        let ok = GetProcessTimes(h, &mut creation, &mut fin, &mut noyau, &mut user).is_ok();
        let _ = CloseHandle(h);
        if !ok {
            return false;
        }
        // des centaines de nanosecondes depuis 1601
        let cent_ns = ((creation.dwHighDateTime as u64) << 32) | creation.dwLowDateTime as u64;
        let Some(depuis_1970) = cent_ns.checked_sub(116_444_736_000_000_000) else { return false };
        let ne = UNIX_EPOCH + Duration::from_nanos(depuis_1970.saturating_mul(100));
        ne > moment + Duration::from_secs(1)
    }
}

/* -------------------------------------------------------------- partage -- */

pub struct Partage {
    racine: PathBuf,
    /// outils/partager.py (un essai donne le sien: --essai-partage)
    script: PathBuf,
    /// celui que l'app a lance, et son mode
    enfant: Mutex<Option<(Child, String)>>,
    /// comment le dernier partage lance par l'app s'est arrete, s'il s'est arrete seul
    fin: Mutex<Option<Value>>,
}

/// Python 3.8 ou plus: celui du PATH s'il marche vraiment (l'alias du
/// Microsoft Store ne fait qu'ouvrir le Store), sinon le lanceur py.
/// Comme partager.bat.
fn trouver_python() -> Option<(String, Vec<String>)> {
    let essais: [(&str, &[&str]); 2] = [("python", &[]), ("py", &["-3"])];
    for (exe, pre) in essais {
        let ok = Command::new(exe)
            .args(pre)
            .args(["-c", "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(SANS_FENETRE)
            .status()
            .map(|s| s.success())
            .unwrap_or(false);
        if ok {
            return Some((exe.to_string(), pre.iter().map(|s| s.to_string()).collect()));
        }
    }
    None
}

/// Un code de partage: lettres, chiffres, tiret, 32 au plus (il passe en argument).
pub fn code_valide(c: &str) -> bool {
    !c.is_empty() && c.chars().count() <= 32 && c.chars().all(|x| x.is_alphanumeric() || x == '-' || x == '_')
}

impl Partage {
    pub fn new(racine: &Path, script: PathBuf) -> Partage {
        Partage { racine: racine.to_path_buf(), script, enfant: Mutex::new(None), fin: Mutex::new(None) }
    }
    fn journaux(&self) -> PathBuf {
        self.racine.join("journaux")
    }
    fn fichier(&self) -> PathBuf {
        self.journaux().join("partage-actif.json")
    }
    fn sortie(&self) -> PathBuf {
        self.journaux().join("partage-app.log")
    }
    fn arret(&self) -> PathBuf {
        self.journaux().join("partage-arreter")
    }

    fn lire(&self) -> Option<Value> {
        fs::read_to_string(self.fichier()).ok().and_then(|t| serde_json::from_str::<Value>(&t).ok()).filter(Value::is_object)
    }

    /// Ce qu'un partage arrete sur une erreur a dit en dernier (sa sortie).
    fn dernier_mot(&self) -> String {
        let texte = fs::read_to_string(self.sortie()).unwrap_or_default();
        let lignes: Vec<&str> = texte.lines().map(str::trim).filter(|l| !l.is_empty()).collect();
        let utile = lignes.iter().rev().find(|l| l.starts_with('!')).or(lignes.last()).copied().unwrap_or("");
        utile.trim_start_matches(['!', ' ']).chars().take(240).collect()
    }

    /// Le partage lance par l'app tourne-t-il encore ? (et le ramasse s'il s'est arrete)
    fn le_notre(&self) -> Option<(u32, String)> {
        let mut enfant = self.enfant.lock().unwrap();
        let (c, mode) = enfant.as_mut()?;
        match c.try_wait() {
            Ok(None) => Some((c.id(), mode.clone())),
            Ok(Some(statut)) => {
                let code = statut.code();
                // arrete a la demande (ou Ctrl+C): code 0, rien a dire
                let fin = (code != Some(0)).then(|| json!({ "code": code, "message": self.dernier_mot() }));
                *self.fin.lock().unwrap() = fin;
                *enfant = None;
                None
            }
            Err(_) => {
                *enfant = None;
                None
            }
        }
    }

    /// Pour la page: { partage: null | {...}, fin: null | { code, message } }.
    /// Un partage lance a la main (partager.bat) se voit aussi, sans le bouton
    /// « Arreter » (sa fenetre l'arrete).
    pub fn etat(&self) -> Value {
        let notre = self.le_notre();
        let lu = self.lire();
        let pid = lu.as_ref().and_then(|v| v.get("pid")).and_then(Value::as_u64).unwrap_or(0) as u32;
        let ecrit = fs::metadata(self.fichier()).and_then(|m| m.modified()).ok();
        // un pid repris par un autre programme, ne apres la derniere ecriture: pas notre partage
        let vivant = lu.is_some() && processus_vivant(pid) && !ecrit.is_some_and(|t| ne_apres(pid, t));
        if lu.is_some() && !vivant {
            // un partage arrete net (PC eteint, processus tue): son etat ne vaut plus.
            // Relu juste avant: un partage tout neuf a pu ecrire le sien entre-temps
            if self.lire().and_then(|v| v.get("pid").and_then(Value::as_u64)) == Some(pid as u64) {
                let _ = fs::remove_file(self.fichier());
            }
        }
        if vivant {
            let mut v = lu.unwrap_or_default();
            v["de_l_app"] = Value::from(notre.is_some());
            return json!({ "partage": v, "fin": null });
        }
        if let Some((_, mode)) = notre {
            return json!({ "partage": { "mode": mode, "de_l_app": true, "etape": "Démarrage", "detail": "", "lien": null },
                           "fin": null });
        }
        json!({ "partage": null, "fin": self.fin.lock().unwrap().clone() })
    }

    /// Lance partager.py dans ce mode, sans fenetre. Sa sortie va dans
    /// journaux/partage-app.log; ce qu'il fait, la page le lit dans
    /// journaux/partage-actif.json (etat()).
    pub fn lancer(&self, mode: &str, code: Option<&str>, parent: u32) -> Result<(), String> {
        if mode != "local" && mode != "internet" {
            return Err("mode de partage inconnu".into());
        }
        if let Some(c) = code {
            if !code_valide(c) {
                return Err("le code ne prend que des lettres, des chiffres et des tirets (32 au plus)".into());
            }
        }
        if self.etat()["partage"].is_object() {
            return Err("un partage est déjà ouvert".into());
        }
        if !self.script.is_file() {
            return Err(format!("{} est introuvable", self.script.display()));
        }
        let (python, pre) = trouver_python()
            .ok_or("Python est introuvable : installe-le depuis python.org (3.8 ou plus, case « Add to PATH » cochée), puis réessaie.")?;
        fs::create_dir_all(self.journaux()).map_err(|e| e.to_string())?;
        let _ = fs::remove_file(self.arret());
        let sortie = fs::File::create(self.sortie()).map_err(|e| e.to_string())?;
        let erreurs = sortie.try_clone().map_err(|e| e.to_string())?;
        let mut cmd = Command::new(&python);
        cmd.args(&pre)
            .args(["-X", "utf8"])
            .arg(&self.script)
            .arg(mode)
            .arg("--depuis-app")
            .arg(format!("--parent={parent}"));
        if let Some(c) = code {
            cmd.arg(format!("--code={c}"));
        }
        let enfant = cmd
            .current_dir(&self.racine)
            .env("NETFLOX_SOBRE", "1")
            .env("NO_COLOR", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::null())
            .stdout(sortie)
            .stderr(erreurs)
            .creation_flags(SANS_FENETRE)
            .spawn()
            .map_err(|e| format!("le partage n'a pas démarré ({e})"))?;
        journal::ecrire(&format!("Partage lance depuis l'app : {mode} (pid {})", enfant.id()));
        *self.fin.lock().unwrap() = None;
        *self.enfant.lock().unwrap() = Some((enfant, mode.to_string()));
        Ok(())
    }

    /// Demande l'arret (partager.py ferme le tunnel et s'en va), puis, s'il
    /// traine encore au bout de 10 s, l'arrete net. Seulement celui de l'app.
    pub fn arreter(&self) -> Result<(), String> {
        let Some((pid, _)) = self.le_notre() else {
            return Err(if self.lire().is_some() {
                "ce partage a été lancé hors de l'app : ferme sa fenêtre pour l'arrêter".into()
            } else {
                "aucun partage ouvert".into()
            });
        };
        let _ = fs::create_dir_all(self.journaux());
        fs::write(self.arret(), b"").map_err(|e| e.to_string())?;
        journal::ecrire("Partage : arret demande par la page");
        let fichier = self.fichier();
        thread::spawn(move || {
            for _ in 0..50 {
                if !processus_vivant(pid) {
                    return;
                }
                thread::sleep(Duration::from_millis(200));
            }
            journal::ecrire("Partage : toujours la apres 10 s, arrete net");
            let _ = Command::new("taskkill")
                .args(["/PID", &pid.to_string(), "/T", "/F"])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .creation_flags(SANS_FENETRE)
                .status();
            let _ = fs::remove_file(fichier);
        });
        Ok(())
    }
}

/* --------------------------------------------------------- installation -- */

pub struct Lieux {
    pub dossier: PathBuf,
    pub exe: PathBuf,
    pub raccourci: PathBuf,
    pub cle: String,
}

/// Ou Netflox s'installe, pour cet utilisateur. Un essai garde sa cle a part
/// (pas dans la liste des applications de Windows), et ses dossiers suivent
/// LOCALAPPDATA et APPDATA (que l'essai fait pointer dans son dossier).
pub fn lieux(essai: bool) -> Option<Lieux> {
    let var = |n: &str| env::var_os(n).map(PathBuf::from).filter(|p| p.is_absolute());
    let dossier = var("LOCALAPPDATA")?.join("Programs").join("Netflox");
    Some(Lieux {
        exe: dossier.join(maj::NOM),
        dossier,
        raccourci: var("APPDATA")?.join(r"Microsoft\Windows\Start Menu\Programs\Netflox.lnk"),
        cle: if essai { r"Software\Netflox-essai\Uninstall\Netflox" } else { r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Netflox" }
            .to_string(),
    })
}

fn meme_fichier(a: &Path, b: &Path) -> bool {
    match (fs::canonicalize(a), fs::canonicalize(b)) {
        (Ok(x), Ok(y)) => x == y,
        _ => false,
    }
}

pub fn etat_installation(exe: &Path, essai: bool) -> Value {
    match lieux(essai) {
        Some(l) => json!({ "possible": true, "installe": l.exe.is_file() && l.raccourci.is_file(),
                           "ici": meme_fichier(exe, &l.exe), "dossier": l.dossier }),
        None => json!({ "possible": false, "installe": false, "ici": false }),
    }
}

/// Le raccourci du menu Demarrer, avec l'identifiant d'appli de la fenetre:
/// une app epinglee depuis le menu et la fenetre ouverte se regroupent.
fn creer_raccourci(cible: &Path, lnk: &Path, dossier: &Path) -> Result<(), String> {
    use windows::Win32::Storage::EnhancedStorage::PKEY_AppUserModel_ID;
    use windows::Win32::System::Com::{
        CoCreateInstance, CoInitializeEx, CoUninitialize, IPersistFile, CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED,
    };
    use windows::Win32::System::Com::StructuredStorage::{PropVariantChangeType, PROPVARIANT, PROPVAR_CHANGE_FLAGS};
    use windows::Win32::System::Variant::VT_LPWSTR;
    use windows::Win32::UI::Shell::PropertiesSystem::IPropertyStore;
    use windows::Win32::UI::Shell::{IShellLinkW, ShellLink};
    if let Some(d) = lnk.parent() {
        fs::create_dir_all(d).map_err(|e| e.to_string())?;
    }
    unsafe {
        let init = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        let r = (|| -> windows::core::Result<()> {
            let lien: IShellLinkW = CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER)?;
            lien.SetPath(&HSTRING::from(cible.as_os_str()))?;
            lien.SetWorkingDirectory(&HSTRING::from(dossier.as_os_str()))?;
            lien.SetDescription(&HSTRING::from("Ta bibliothèque de séries, dans sa fenêtre"))?;
            lien.SetIconLocation(&HSTRING::from(cible.as_os_str()), 0)?;
            // l'identifiant attend une chaine VT_LPWSTR (PROPVARIANT::from donne un BSTR)
            let mut valeur = PROPVARIANT::default();
            PropVariantChangeType(&mut valeur, &PROPVARIANT::from(AUMID), PROPVAR_CHANGE_FLAGS(0), VT_LPWSTR)?;
            let proprietes: IPropertyStore = lien.cast()?;
            proprietes.SetValue(&PKEY_AppUserModel_ID, &valeur)?;
            proprietes.Commit()?;
            let fichier: IPersistFile = lien.cast()?;
            fichier.Save(&HSTRING::from(lnk.as_os_str()), true)?;
            Ok(())
        })();
        if init.is_ok() {
            CoUninitialize();
        }
        r.map_err(|e| format!("le raccourci du menu Démarrer n'a pas pu être créé ({e})"))
    }
}

fn ecrire_cle(l: &Lieux, version: &str, date: &str, valeurs_completes: bool) -> Result<(), String> {
    use windows::Win32::System::Registry::{
        RegCloseKey, RegCreateKeyExW, RegSetValueExW, HKEY, HKEY_CURRENT_USER, KEY_SET_VALUE, REG_DWORD, REG_OPTION_NON_VOLATILE,
        REG_SZ,
    };
    unsafe {
        let mut h = HKEY::default();
        RegCreateKeyExW(HKEY_CURRENT_USER, &HSTRING::from(l.cle.as_str()), None, None, REG_OPTION_NON_VOLATILE, KEY_SET_VALUE, None, &mut h, None)
            .ok()
            .map_err(|e| format!("l'entrée de désinstallation n'a pas pu être écrite ({e})"))?;
        let texte = |nom: &str, val: &str| {
            let large: Vec<u8> = val.encode_utf16().chain(Some(0)).flat_map(u16::to_le_bytes).collect();
            RegSetValueExW(h, &HSTRING::from(nom), None, REG_SZ, Some(&large)).ok()
        };
        let nombre = |nom: &str, val: u32| RegSetValueExW(h, &HSTRING::from(nom), None, REG_DWORD, Some(&val.to_le_bytes())).ok();
        let exe = l.exe.display().to_string();
        let mut r = texte("DisplayVersion", version);
        if valeurs_completes {
            let taille = fs::metadata(&l.exe).map(|m| (m.len() / 1024) as u32).unwrap_or(0);
            r = r
                .and(texte("DisplayName", "Netflox"))
                .and(texte("Publisher", "VirgileZZZ"))
                .and(texte("DisplayIcon", &format!("{exe},0")))
                .and(texte("InstallLocation", &l.dossier.display().to_string()))
                .and(texte("UninstallString", &format!("\"{exe}\" --desinstaller")))
                .and(texte("QuietUninstallString", &format!("\"{exe}\" --desinstaller --silencieux")))
                .and(texte("URLInfoAbout", "https://github.com/VirgileZZZ/Netflox"))
                .and(texte("InstallDate", date))
                .and(nombre("NoModify", 1))
                .and(nombre("NoRepair", 1))
                .and(nombre("EstimatedSize", taille));
        }
        let _ = RegCloseKey(h);
        r.map_err(|e| format!("l'entrée de désinstallation n'a pas pu être écrite ({e})"))
    }
}

fn supprimer_cle(l: &Lieux, essai: bool) {
    use windows::Win32::System::Registry::{RegDeleteTreeW, HKEY_CURRENT_USER};
    let cle = if essai { r"Software\Netflox-essai".to_string() } else { l.cle.clone() };
    unsafe {
        let _ = RegDeleteTreeW(HKEY_CURRENT_USER, &HSTRING::from(cle.as_str()));
        if essai {
            let _ = windows::Win32::System::Registry::RegDeleteKeyW(HKEY_CURRENT_USER, &HSTRING::from(cle.as_str()));
        }
    }
}

/// Installe Netflox pour cet utilisateur (date: AAAAMMJJ). Rend l'exe installe.
/// Deja installe: l'exe est remplace par celui-ci, le raccourci et l'entree refaits.
pub fn installer(exe: &Path, version: &str, date: &str, essai: bool) -> Result<PathBuf, String> {
    let l = lieux(essai).ok_or("le dossier de ton profil Windows est introuvable")?;
    fs::create_dir_all(&l.dossier).map_err(|e| format!("{} : {e}", l.dossier.display()))?;
    if !meme_fichier(exe, &l.exe) {
        let nouveau = l.dossier.join(format!("{}.nouveau", maj::NOM));
        fs::copy(exe, &nouveau).map_err(|e| format!("la copie de Netflox a échoué ({e})"))?;
        if l.exe.exists() {
            // un Netflox installe ouvert se renomme (pas s'efface): il part au lancement suivant
            let ancien = l.dossier.join(format!("{}.ancien", maj::NOM));
            let _ = fs::remove_file(&ancien);
            fs::rename(&l.exe, &ancien).map_err(|e| format!("le Netflox déjà installé ne se remplace pas ({e})"))?;
        }
        fs::rename(&nouveau, &l.exe).map_err(|e| e.to_string())?;
    }
    creer_raccourci(&l.exe, &l.raccourci, &l.dossier)?;
    ecrire_cle(&l, version, date, true)?;
    journal::ecrire(&format!("Installe dans {}", l.dossier.display()));
    Ok(l.exe)
}

/// L'exe installe tourne: sa version, a jour dans « Applications installees ».
pub fn rafraichir_version(exe: &Path, version: &str, essai: bool) {
    if let Some(l) = lieux(essai) {
        if meme_fichier(exe, &l.exe) && l.raccourci.is_file() {
            let _ = ecrire_cle(&l, version, "", false);
        }
    }
}

/// Retire le raccourci, l'entree de Windows et l'exe installe. Les donnees
/// (%APPDATA%\Netflox) et la bibliotheque restent. L'exe qui tourne (celui
/// qu'on desinstalle, lance par Windows) est efface juste apres sa sortie.
pub fn desinstaller(exe: &Path, essai: bool) -> Result<(), String> {
    let l = lieux(essai).ok_or("le dossier de ton profil Windows est introuvable")?;
    let _ = fs::remove_file(&l.raccourci);
    supprimer_cle(&l, essai);
    for nom in [format!("{}.ancien", maj::NOM), format!("{}.nouveau", maj::NOM)] {
        let _ = fs::remove_file(l.dossier.join(nom));
    }
    if meme_fichier(exe, &l.exe) {
        // cmd attend la sortie de l'app (2 s), efface l'exe puis le dossier s'il est vide
        let commande = format!("ping -n 3 127.0.0.1 >nul & del /f /q \"{}\" & rmdir \"{}\"", l.exe.display(), l.dossier.display());
        Command::new("cmd")
            .arg("/c")
            .raw_arg(&commande)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(SANS_FENETRE)
            .spawn()
            .map_err(|e| e.to_string())?;
    } else {
        let _ = fs::remove_file(&l.exe);
        let _ = fs::remove_dir(&l.dossier);
    }
    journal::ecrire("Desinstalle");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, SystemTime, UNIX_EPOCH};

    #[test]
    fn pid_repris() {
        let moi = std::process::id();
        assert!(processus_vivant(moi));
        // ne avant maintenant: un fichier ecrit a l'instant est bien le sien
        assert!(!ne_apres(moi, SystemTime::now()));
        // un fichier de 1990: ce processus est ne apres, le pid a ete repris
        assert!(ne_apres(moi, UNIX_EPOCH + Duration::from_secs(631_152_000)));
        // un pid qui n'existe pas: dans le doute, non
        assert!(!ne_apres(0, UNIX_EPOCH));
    }
}

/* ------------------------------------------------------- mises a jour -- */

pub struct EtatMaj {
    pub auto: bool,
    pub verifie_le: u64,
    pub offre: Option<maj::Offre>,
    /// "cherche" ou "installe"
    pub en_cours: Option<&'static str>,
    pub erreur: Option<String>,
}

/* ------------------------------------------------------ tout, pour la page -- */

pub struct Appli {
    pub exe: PathBuf,
    pub essai: bool,
    pub version: String,
    pub partage: Partage,
    pub maj: Mutex<EtatMaj>,
    /// un essai donne sa release (un fichier), au lieu de GitHub
    pub essai_maj: Option<PathBuf>,
}

impl Appli {
    pub fn etat(&self) -> Value {
        let mut v = self.partage.etat();
        let m = self.maj.lock().unwrap();
        v["version"] = Value::from(self.version.clone());
        v["maj"] = json!({
            "auto": m.auto,
            "verifie_le": m.verifie_le,
            "offre": m.offre.as_ref().map(maj::Offre::pour_la_page),
            "en_cours": m.en_cours,
            "erreur": m.erreur,
            // construit depuis les sources: cargo le refait, la page renvoie vers GitHub
            "sources": maj::depuis_les_sources(&self.exe),
        });
        v["installation"] = etat_installation(&self.exe, self.essai);
        v
    }
}
