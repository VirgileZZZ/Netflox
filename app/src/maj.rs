//! Les mises a jour: la derniere version publiee sur GitHub, verifiee, posee
//! a la place de l'exe.
//!
//! Prudent par principe:
//!  - une seule adresse acceptee pour le fichier: celle des releases du depot
//!    (https://github.com/VirgileZZZ/Netflox/releases/download/...);
//!  - le fichier doit avoir l'empreinte sha256 que GitHub annonce pour lui
//!    (le champ « digest » de la release): sans elle, rien n'est installe;
//!  - l'exe en place n'est jamais efface avant que le nouveau soit verifie: il
//!    est renomme « Netflox.exe.ancien », et retire au lancement suivant;
//!  - un exe construit depuis les sources (dans un dossier target\) n'est pas
//!    remplace: cargo l'ecraserait. La page propose alors la page de la release.
//!  - jamais en essai (--essai), et le reglage « Mises a jour automatiques »
//!    de la page l'eteint.

use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use windows::core::HSTRING;
use windows::Win32::System::Com::Urlmon::URLDownloadToFileW;

pub const API: &str = "https://api.github.com/repos/VirgileZZZ/Netflox/releases/latest";
pub const PREFIXE: &str = "https://github.com/VirgileZZZ/Netflox/releases/download/";
pub const PAGE: &str = "https://github.com/VirgileZZZ/Netflox/releases/";
pub const NOM: &str = "Netflox.exe";
pub const INTERVALLE: u64 = 12 * 3600; // secondes entre deux verifications automatiques

/// « v1.0.1 », « V1.2 », « 1.2.3 » -> (1, 2, 3). Ce qui suit un tiret (« -beta ») est ignore.
pub fn version(t: &str) -> Option<(u32, u32, u32)> {
    let t = t.trim().trim_start_matches(['v', 'V']);
    let t = t.split(['-', '+', ' ']).next()?;
    let mut n = t.split('.').map(|p| p.parse::<u32>());
    let a = n.next()?.ok()?;
    let b = n.next().unwrap_or(Ok(0)).ok()?;
    let c = n.next().unwrap_or(Ok(0)).ok()?;
    Some((a, b, c))
}

/// Ce que la release propose, si elle vaut d'etre installee.
#[derive(Clone, Debug)]
pub struct Offre {
    pub version: String,
    pub url: String,
    pub sha256: String,
    pub taille: u64,
    pub page: String,
    pub notes: String,
}

impl Offre {
    /// Ce que la page en montre (pas l'adresse ni l'empreinte: elles restent ici).
    pub fn pour_la_page(&self) -> Value {
        json!({ "version": self.version, "taille": self.taille, "page": self.page,
                "notes": self.notes.chars().take(600).collect::<String>() })
    }
}

/// La release (le JSON de l'API GitHub) contre la version qui tourne. Une
/// release brouillon ou en pre-version, sans fichier Netflox.exe a la bonne
/// adresse, ou sans empreinte sha256: rien. (Un essai sert la sienne depuis
/// le disque: file:/// lui est permis, a lui seul.)
pub fn choisir(release: &Value, actuelle: &str, essai: bool) -> Option<Offre> {
    if release.get("draft").and_then(Value::as_bool) == Some(true)
        || release.get("prerelease").and_then(Value::as_bool) == Some(true)
    {
        return None;
    }
    let tag = release.get("tag_name").and_then(Value::as_str)?;
    if version(tag)? <= version(actuelle)? {
        return None;
    }
    let fichier = release.get("assets")?.as_array()?.iter().find(|a| a.get("name").and_then(Value::as_str) == Some(NOM))?;
    let url = fichier.get("browser_download_url").and_then(Value::as_str)?;
    let permise = (url.starts_with(PREFIXE) && !url[PREFIXE.len()..].contains("://")) || (essai && url.starts_with("file:///"));
    if !permise || url.contains("..") {
        return None;
    }
    let sha = fichier.get("digest").and_then(Value::as_str)?.strip_prefix("sha256:")?.to_ascii_lowercase();
    if sha.len() != 64 || !sha.bytes().all(|o| o.is_ascii_hexdigit()) {
        return None;
    }
    let page = release.get("html_url").and_then(Value::as_str).filter(|p| p.starts_with(PAGE)).unwrap_or(PAGE);
    Some(Offre {
        version: tag.trim_start_matches(['v', 'V']).to_string(),
        url: url.to_string(),
        sha256: sha,
        taille: fichier.get("size").and_then(Value::as_u64).unwrap_or(0),
        page: page.to_string(),
        notes: release.get("body").and_then(Value::as_str).unwrap_or("").to_string(),
    })
}

/// Le fichier a l'adresse, pose a cet endroit (par Windows: proxy et
/// certificats du systeme, redirections suivies).
pub fn telecharger(url: &str, vers: &Path) -> Result<(), String> {
    let _ = fs::remove_file(vers);
    unsafe { URLDownloadToFileW(None, &HSTRING::from(url), &HSTRING::from(vers.as_os_str()), 0, None) }
        .map_err(|e| format!("téléchargement impossible ({e})"))
}

pub fn empreinte(fichier: &Path) -> Option<String> {
    let mut f = fs::File::open(fichier).ok()?;
    let mut h = Sha256::new();
    let mut tampon = vec![0u8; 1 << 16];
    loop {
        let n = f.read(&mut tampon).ok()?;
        if n == 0 {
            break;
        }
        h.update(&tampon[..n]);
    }
    Some(h.finalize().iter().map(|o| format!("{o:02x}")).collect())
}

/// La derniere release, demandee a GitHub (ou lue dans le fichier d'un
/// essai). Ok(None): rien de plus recent.
pub fn chercher(actuelle: &str, temp: &Path, essai: Option<&Path>) -> Result<Option<Offre>, String> {
    if let Some(f) = essai {
        let release: Value = fs::read_to_string(f).ok().and_then(|t| serde_json::from_str(&t).ok()).ok_or("release d'essai illisible")?;
        return Ok(choisir(&release, actuelle, true));
    }
    let f = temp.join("netflox-release.json");
    // la date dans l'adresse: Windows ne ressert pas une reponse gardee d'avant
    let secondes = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    telecharger(&format!("{API}?t={secondes}"), &f)?;
    let texte = fs::read_to_string(&f).map_err(|e| e.to_string());
    let _ = fs::remove_file(&f);
    let release: Value = serde_json::from_str(&texte?).map_err(|_| "réponse de GitHub illisible".to_string())?;
    Ok(choisir(&release, actuelle, false))
}

/// Un exe construit depuis les sources: cargo le refait, on n'y touche pas.
pub fn depuis_les_sources(exe: &Path) -> bool {
    exe.components().any(|c| c.as_os_str().eq_ignore_ascii_case("target"))
}

fn ancien(exe: &Path) -> PathBuf {
    exe.with_file_name(format!("{NOM}.ancien"))
}

/// Au lancement: l'exe remplace la derniere fois part.
pub fn nettoyer(exe: &Path) {
    let _ = fs::remove_file(ancien(exe));
    let _ = fs::remove_file(exe.with_file_name(format!("{NOM}.nouveau")));
}

/// Telecharge, verifie, et pose la nouvelle version a la place de l'exe.
/// Rend le chemin a relancer.
pub fn installer(offre: &Offre, exe: &Path) -> Result<PathBuf, String> {
    installer_avec(offre, exe, telecharger)
}

fn installer_avec(offre: &Offre, exe: &Path, recuperer: impl Fn(&str, &Path) -> Result<(), String>) -> Result<PathBuf, String> {
    if depuis_les_sources(exe) {
        return Err("version construite depuis les sources".into());
    }
    let nouveau = exe.with_file_name(format!("{NOM}.nouveau"));
    recuperer(&offre.url, &nouveau)?;
    match empreinte(&nouveau) {
        Some(e) if e == offre.sha256 => {}
        _ => {
            let _ = fs::remove_file(&nouveau);
            return Err("le fichier reçu n'a pas l'empreinte annoncée par GitHub : rien n'est changé".into());
        }
    }
    // un exe qui tourne se renomme (pas s'efface): l'ancien reste a cote jusqu'au prochain lancement
    let vieux = ancien(exe);
    let _ = fs::remove_file(&vieux);
    fs::rename(exe, &vieux).map_err(|e| format!("l'exe en place ne se déplace pas ({e})"))?;
    if let Err(e) = fs::rename(&nouveau, exe) {
        let _ = fs::rename(&vieux, exe);
        return Err(format!("la nouvelle version ne se pose pas ({e})"));
    }
    Ok(exe.to_path_buf())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn release(tag: &str, url: &str, digest: Option<&str>) -> Value {
        let mut a = json!({ "name": NOM, "browser_download_url": url, "size": 1234 });
        if let Some(d) = digest {
            a["digest"] = Value::from(d);
        }
        json!({ "tag_name": tag, "html_url": format!("{PAGE}tag/{tag}"), "assets": [a], "body": "notes" })
    }
    const SHA: &str = "sha256:b14c5142a537c359bd9aa8e8cc30bb725c35c3305aa28d72dfd04f5f325f7eae";

    #[test]
    fn versions() {
        assert_eq!(version("v1.0.1"), Some((1, 0, 1)));
        assert_eq!(version("V1.2"), Some((1, 2, 0)));
        assert_eq!(version("2.0.0-beta"), Some((2, 0, 0)));
        assert_eq!(version("abc"), None);
    }

    #[test]
    fn choix() {
        let u = format!("{PREFIXE}v1.2.0/{NOM}");
        assert!(choisir(&release("v1.2.0", &u, Some(SHA)), "1.1.0", false).is_some());
        assert!(choisir(&release("v1.1.0", &u, Some(SHA)), "1.1.0", false).is_none(), "meme version");
        assert!(choisir(&release("v1.0.9", &u, Some(SHA)), "1.1.0", false).is_none(), "plus ancienne");
        assert!(choisir(&release("v1.2.0", &u, None), "1.1.0", false).is_none(), "sans empreinte");
        assert!(choisir(&release("v1.2.0", "https://exemple.com/Netflox.exe", Some(SHA)), "1.1.0", false).is_none(), "autre adresse");
        let detour = format!("{PREFIXE}https://exemple.com/{NOM}");
        assert!(choisir(&release("v1.2.0", &detour, Some(SHA)), "1.1.0", false).is_none(), "adresse dans l'adresse");
        assert!(choisir(&release("v1.2.0", "file:///C:/x/Netflox.exe", Some(SHA)), "1.1.0", false).is_none(), "le disque, hors essai");
        assert!(choisir(&release("v1.2.0", "file:///C:/x/Netflox.exe", Some(SHA)), "1.1.0", true).is_some(), "le disque, en essai");
        let mut pre = release("v1.2.0", &u, Some(SHA));
        pre["prerelease"] = Value::from(true);
        assert!(choisir(&pre, "1.1.0", false).is_none(), "pre-version");
    }

    fn offre(contenu: &[u8]) -> Offre {
        let mut h = Sha256::new();
        h.update(contenu);
        Offre { version: "9.9.9".into(), url: format!("{PREFIXE}v9.9.9/{NOM}"), taille: contenu.len() as u64, page: PAGE.into(),
                notes: String::new(), sha256: h.finalize().iter().map(|o| format!("{o:02x}")).collect() }
    }

    #[test]
    fn installation() {
        let d = std::env::temp_dir().join(format!("netflox-maj-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        let exe = d.join(NOM);
        fs::write(&exe, b"ancienne").unwrap();
        // le fichier recu n'a pas l'empreinte annoncee: rien ne bouge
        let o = offre(b"nouvelle");
        let r = installer_avec(&o, &exe, |_, vers| fs::write(vers, b"piegee").map_err(|e| e.to_string()));
        assert!(r.is_err());
        assert_eq!(fs::read(&exe).unwrap(), b"ancienne");
        assert!(!d.join(format!("{NOM}.nouveau")).exists(), "le fichier rate est retire");
        // la bonne: elle prend la place, l'ancienne attend a cote
        let r = installer_avec(&o, &exe, |_, vers| fs::write(vers, b"nouvelle").map_err(|e| e.to_string()));
        assert_eq!(r.unwrap(), exe);
        assert_eq!(fs::read(&exe).unwrap(), b"nouvelle");
        assert_eq!(fs::read(d.join(format!("{NOM}.ancien"))).unwrap(), b"ancienne");
        nettoyer(&exe);
        assert!(!d.join(format!("{NOM}.ancien")).exists());
        // un exe construit par cargo n'est pas remplace
        let src = d.join("target").join(NOM);
        assert!(installer_avec(&o, &src, |_, _| Ok(())).is_err());
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn sources() {
        assert!(depuis_les_sources(Path::new(r"F:\SERIES\app\target\release\Netflox.exe")));
        assert!(!depuis_les_sources(Path::new(r"D:\Apps\Netflox\Netflox.exe")));
    }
}
