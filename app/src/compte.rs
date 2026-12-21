//! Le compte de l'hote, lu et ecrit par l'app.
//!
//! Le fichier est celui que partager.py tient pour ce compte:
//! comptes/<empreinte du pseudo>.json. L'app n'y touche qu'a « donnees » et
//! « maj »: ni au mot de passe, ni aux sessions des appareils connectes par
//! le lien. La fusion suit fusionner_donnees de partager.py regle pour
//! regle, et fusionnerDonnees de js/16-compte.js: plusieurs appareils
//! envoient au meme compte, aucun n'efface ce qu'un autre vient d'y mettre.

use serde_json::{Map, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub type Objet = Map<String, Value>;

/// comptes/<id>.json: les 32 premiers chiffres du sha256 du pseudo, en minuscules.
pub fn id_compte(pseudo: &str) -> String {
    let h = Sha256::digest(pseudo.trim().to_lowercase().as_bytes());
    h.iter().map(|o| format!("{o:02x}")).collect::<String>()[..32].to_string()
}

/* ------------------------------------------------- vrai et faux de JS -- */
/* La fusion est ecrite en Python et en JavaScript avec leurs « x or 0 » et
   « x || 0 »: ici les memes, pour que les trois donnent la meme chose. */

fn vrai(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|x| x != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(_) => true,
    }
}

/// « x || 0 » ramene a un nombre (NaN pour ce qui n'en est pas un: JS ne
/// le compare a rien, comme ici).
fn nombre(v: Option<&Value>) -> f64 {
    if !vrai(v) {
        return 0.0;
    }
    v.and_then(Value::as_f64).unwrap_or(f64::NAN)
}

fn champ<'a>(v: &'a Value, k: &str) -> Option<&'a Value> {
    v.as_object().and_then(|o| o.get(k))
}

/// moment_du_coeur: quand le coeur d'un edit a ete decide — jt (pose ou
/// retire), sinon le like lui-meme (j est son heure), sinon jamais.
fn moment_du_coeur(s: &Value) -> f64 {
    if !s.is_object() {
        return 0.0;
    }
    for k in ["jt", "j"] {
        if vrai(champ(s, k)) {
            return nombre(champ(s, k));
        }
    }
    0.0
}

/// Object.assign({}, a, b): les cles de a a leur place, b par-dessus.
fn assembler(a: &Objet, b: &Objet) -> Objet {
    let mut out = a.clone();
    for (k, v) in b {
        out.insert(k.clone(), v.clone());
    }
    out
}

/// edvus: les deux listes, et pour chaque edit le plus fort — 2 (vu quand il
/// etait permis) ne redescend pas a 1. Les memes regles que partager.py et
/// js/16-compte.js: avant, l'envoi recent ecrasait un 2 par un 1.
pub fn fusionner_edvus(ancien: &Objet, recent: &Objet) -> Objet {
    let mut out = assembler(ancien, recent);
    for (rel, x) in ancien {
        let a = x.as_f64().unwrap_or(0.0);
        let r = out.get(rel).and_then(Value::as_f64).unwrap_or(0.0);
        if x.is_number() && a > r {
            out.insert(rel.clone(), x.clone());
        }
    }
    out
}

/// fusionner_edstats: les mesures de l'envoi recent, mais le coeur de la
/// decision la plus recente, d'ou qu'elle vienne.
pub fn fusionner_edstats(ancien: &Objet, recent: &Objet) -> Objet {
    let mut out = assembler(ancien, recent);
    let cles: Vec<String> = out.keys().cloned().collect();
    for rel in cles {
        let (Some(a), Some(r)) = (ancien.get(&rel), recent.get(&rel)) else { continue };
        if !a.is_object() || !r.is_object() {
            continue;
        }
        // la fiche en place est celle de l'envoi recent: a ne gagne que plus recent
        if moment_du_coeur(a) > moment_du_coeur(r) {
            let mut t = r.as_object().cloned().unwrap_or_default();
            let j = champ(a, "j").filter(|v| vrai(Some(v))).cloned().unwrap_or(Value::from(0));
            t.insert("j".into(), j);
            if vrai(champ(a, "jt")) {
                t.insert("jt".into(), champ(a, "jt").cloned().unwrap_or(Value::Null));
            }
            out.insert(rel, Value::Object(t));
        }
    }
    out
}

fn prefixe_date(k: &str) -> bool {
    // bilan.<mois>.<appareil>: le journal de « Ton annee », un seul appareil l'ecrit
    ["pg.", "rd.", "sc.", "fav.", "bilan."].iter().any(|p| k.starts_with(p))
}

/// fusionner_donnees de partager.py.
pub fn fusionner_donnees(serveur: &Value, recu: &Objet) -> Objet {
    let mut out = serveur.as_object().cloned().unwrap_or_default();
    for (k, v) in recu {
        let ici = out.get(k).cloned().unwrap_or(Value::Null);
        if ici.is_null() || v.is_null() {
            if !v.is_null() {
                out.insert(k.clone(), v.clone());
            }
            continue;
        }
        let nouveau = if prefixe_date(k) && v.is_object() && ici.is_object() {
            if nombre(champ(v, "at")) >= nombre(champ(&ici, "at")) { v.clone() } else { ici }
        } else if k.starts_with("oubli.") && v.is_number() && ici.is_number() {
            if v.as_f64() >= ici.as_f64() { v.clone() } else { ici }
        } else if k == "edstats" && v.is_object() && ici.is_object() {
            Value::Object(fusionner_edstats(ici.as_object().unwrap(), v.as_object().unwrap()))
        } else if k == "edvus" && v.is_object() && ici.is_object() {
            Value::Object(fusionner_edvus(ici.as_object().unwrap(), v.as_object().unwrap()))
        } else {
            v.clone()
        };
        out.insert(k.clone(), nouveau);
    }
    // une serie retiree de « Reprendre »: ses positions d'avant l'oubli partent
    let cles: Vec<String> = out.keys().cloned().collect();
    for k in cles {
        let Some((genre, reste)) = k.split_once('.') else { continue };
        if !["pg", "rd", "sc"].contains(&genre) || reste.is_empty() {
            continue;
        }
        let Some(fiche) = out.get(&k) else { continue };
        if !fiche.is_object() {
            continue;
        }
        let serie = reste.split(if genre == "sc" { '|' } else { '/' }).next().unwrap_or("");
        let at = nombre(champ(fiche, "at"));
        if let Some(Value::Number(oubli)) = out.get(&format!("oubli.{serie}")) {
            if at <= oubli.as_f64().unwrap_or(f64::NAN) {
                out.shift_remove(&k);
            }
        }
    }
    out
}

/* ------------------------------------------------------------- le compte -- */

pub struct Compte {
    /// le fichier du compte; il peut changer en route: un compte renomme
    /// depuis comptes.html est retrouve par sa marque « hote »
    fichier: Mutex<Option<PathBuf>>,
    racine: PathBuf,
    /// date du fichier tel que l'app l'a lu ou ecrit
    vu: Mutex<Option<SystemTime>>,
    abime_dit: AtomicBool,
}

/* Le verrou des comptes, commun avec partager.py: comptes/.verrou, cree en
   exclusif le temps d'une relecture-fusion-ecriture. Sans lui, l'app et le
   partage relisaient le meme compte en meme temps, et le second effacait ce
   que le premier venait d'ecrire. Un verrou de plus de 10 s est un reste
   (programme arrete net): il est repris. Au bout de 3 s on ecrit quand
   meme: jamais bloque pour de bon. */
struct Verrou(Option<PathBuf>);

impl Verrou {
    fn prendre(dossier: &Path) -> Verrou {
        let f = dossier.join(".verrou");
        for _ in 0..60 {
            match fs::OpenOptions::new().write(true).create_new(true).open(&f) {
                Ok(mut o) => {
                    let _ = write!(o, "app {}", std::process::id());
                    return Verrou(Some(f));
                }
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
                    let vieux = fs::metadata(&f)
                        .and_then(|m| m.modified())
                        .ok()
                        .and_then(|t| t.elapsed().ok())
                        .is_some_and(|d| d > Duration::from_secs(10));
                    if vieux {
                        let _ = fs::remove_file(&f);
                    } else {
                        thread::sleep(Duration::from_millis(50));
                    }
                }
                Err(_) => return Verrou(None),
            }
        }
        Verrou(None)
    }
}

impl Drop for Verrou {
    fn drop(&mut self) {
        if let Some(f) = &self.0 {
            let _ = fs::remove_file(f);
        }
    }
}

/// Une erreur passagere de Windows (le partage lit le fichier au meme moment):
/// on reessaie. Le reste — fichier illisible, JSON abime — ne passe pas.
fn passagere(e: &io::Error) -> bool {
    matches!(e.kind(), io::ErrorKind::PermissionDenied | io::ErrorKind::ResourceBusy)
        || matches!(e.raw_os_error(), Some(5) | Some(32) | Some(33))
}

fn lire_objet(f: &Path) -> io::Result<Objet> {
    let texte = fs::read_to_string(f)?;
    match serde_json::from_str::<Value>(&texte) {
        Ok(Value::Object(c)) => Ok(c),
        Ok(_) => Err(io::Error::new(io::ErrorKind::InvalidData, "compte illisible")),
        Err(e) => Err(io::Error::new(io::ErrorKind::InvalidData, e)),
    }
}

fn date(f: &Path) -> Option<SystemTime> {
    fs::metadata(f).and_then(|m| m.modified()).ok()
}

pub fn maintenant_ms() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as f64).unwrap_or(0.0)
}

impl Compte {
    pub fn new(fichier: Option<PathBuf>, racine: &Path) -> Compte {
        Compte { fichier: Mutex::new(fichier), racine: racine.to_path_buf(), vu: Mutex::new(None), abime_dit: AtomicBool::new(false) }
    }

    pub fn a_un_fichier(&self) -> bool {
        self.fichier.lock().unwrap().is_some()
    }

    fn fichier(&self) -> Option<PathBuf> {
        self.fichier.lock().unwrap().clone()
    }

    /// { pseudo, hote, donnees } en JSON, ou « null ». si_change: null aussi
    /// quand rien n'a bouge depuis la derniere lecture ou ecriture de l'app.
    pub fn lire(&self, si_change: bool) -> String {
        let Some(f) = self.fichier() else { return "null".into() };
        let f = &f;
        let maintenant = date(f);
        let mut vu = self.vu.lock().unwrap();
        if si_change && maintenant.is_some() && maintenant == *vu {
            return "null".into();
        }
        let Ok(c) = lire_objet(f) else { return "null".into() };
        *vu = maintenant;
        let pseudo = c.get("pseudo").and_then(Value::as_str).unwrap_or("").to_string();
        let mut rep = Objet::new();
        rep.insert("pseudo".into(), Value::from(pseudo));
        rep.insert("hote".into(), Value::from(vrai(c.get("hote"))));
        rep.insert("donnees".into(), c.get("donnees").filter(|d| d.is_object()).cloned().unwrap_or(Value::Object(Objet::new())));
        Value::Object(rep).to_string()
    }

    /// Relu juste avant d'ecrire: le partage a pu y poser ce qu'on a regarde
    /// sur le telephone. Ecrit a cote puis remplace: jamais un fichier a moitie.
    fn tenter(&self, f: &Path, donnees: &Objet) -> io::Result<()> {
        let _verrou = Verrou::prendre(f.parent().unwrap_or(Path::new(".")));
        let mut c = lire_objet(f)?;
        let fusion = fusionner_donnees(c.get("donnees").unwrap_or(&Value::Null), donnees);
        c.insert("donnees".into(), Value::Object(fusion));
        c.insert("maj".into(), Value::from((maintenant_ms() / 1000.0).floor() as i64));
        let mut tmp = f.as_os_str().to_owned();
        tmp.push(".app.tmp");
        let tmp = PathBuf::from(tmp);
        {
            // compact: le compte de l'hote faisait ~280 Ko mis en forme, reecrit
            // a chaque sauvegarde; partager.py et comptes.html le lisent pareil
            let mut sortie = fs::File::create(&tmp)?;
            sortie.write_all(serde_json::to_string(&Value::Object(c)).unwrap_or_default().as_bytes())?;
            sortie.sync_all()?;
        }
        fs::rename(&tmp, f)?;
        *self.vu.lock().unwrap() = date(f);
        Ok(())
    }

    pub fn ecrire(&self, donnees: &Objet) {
        let Some(mut f) = self.fichier() else { return };
        let mut retrouve = false;
        let mut essais = 0;
        loop {
            match self.tenter(&f, donnees) {
                Ok(()) => return,
                Err(e) if passagere(&e) && essais < 4 => {
                    essais += 1;
                    thread::sleep(Duration::from_millis(200));
                }
                // cinq essais bloques: on ne se tait plus
                Err(e) if passagere(&e) => return self.abime(&f, &e),
                // le fichier n'est plus la: le compte a ete renomme depuis
                // comptes.html (nouveau nom de fichier). On retrouve le compte
                // de l'hote une fois, au lieu de le dire « illisible ».
                Err(e) if e.kind() == io::ErrorKind::NotFound && !retrouve => {
                    retrouve = true;
                    match compte_hote(&self.racine.join("comptes")) {
                        Some((autre, _)) if autre != f => {
                            *self.fichier.lock().unwrap() = Some(autre.clone());
                            *self.vu.lock().unwrap() = None;
                            f = autre;
                        }
                        _ => return self.abime(&f, &e),
                    }
                }
                Err(e) => return self.abime(&f, &e),
            }
        }
    }

    /// Un fichier de compte illisible (tronque, edite a la main): on n'ecrit
    /// pas par-dessus, mais on ne se tait pas — la page croyait sauvegarder.
    fn abime(&self, f: &Path, e: &io::Error) {
        crate::journal::ecrire(&format!("Compte pas ecrit : {} {e}", f.display()));
        if self.abime_dit.swap(true, Ordering::SeqCst) {
            return;
        }
        let texte = if passagere(e) {
            format!(
                "Le fichier de ton compte reste bloqué (un autre programme le tient, ou il est en lecture seule) : \
                 la dernière progression n'y est pas enregistrée.\n\n{}\n\nElle reste dans les fichiers de chaque série.",
                f.display()
            )
        } else if e.kind() == io::ErrorKind::NotFound {
            format!(
                "Le fichier de ton compte n'existe plus (compte renommé ou supprimé ?) : la progression n'y est plus \
                 enregistrée.\n\n{}\n\nElle reste dans les fichiers de chaque série. Marque un compte comme celui de \
                 l'hôte dans comptes.html, puis relance Netflox.",
                f.display()
            )
        } else {
            format!(
                "Le fichier de ton compte est illisible : la progression n'y est plus enregistrée.\n\n{}\n\n\
                 Elle reste dans les fichiers de chaque série. Une copie saine du compte est dans sauvegardes-auto.",
                f.display()
            )
        };
        thread::spawn(move || {
            rfd::MessageDialog::new()
                .set_level(rfd::MessageLevel::Warning)
                .set_title("Netflox")
                .set_description(texte)
                .show();
        });
    }
}

/// Le compte demande (--compte), sinon celui retenu, sinon celui qui est
/// declare comme le compte de l'hote — le dernier mis a jour s'il y en a
/// plusieurs. Renvoie le fichier et, s'il vient d'etre trouve, le pseudo a
/// retenir.
pub fn trouver(racine: &Path, demande: Option<&str>, retenu: Option<&str>) -> (Option<PathBuf>, Option<String>) {
    let dossier = racine.join("comptes");
    if let Some(voulu) = demande.or(retenu) {
        let f = dossier.join(format!("{}.json", id_compte(voulu)));
        if f.exists() {
            return (Some(f), None);
        }
        // un --compte qui n'existe pas: on le dit, plutot que de laisser croire qu'on est dessus
        if demande.is_some() {
            rfd::MessageDialog::new()
                .set_level(rfd::MessageLevel::Warning)
                .set_title("Netflox")
                .set_description(format!(
                    "Aucun compte « {voulu} » dans {}.\n\nLa progression reste dans les fichiers de chaque série, \
                     mais ne suivra pas de compte.",
                    dossier.display()
                ))
                .show();
            return (None, None);
        }
        // le compte retenu n'existe plus (renomme depuis comptes.html): celui
        // marque « hote », et son nouveau pseudo est retenu a sa place
    }
    match compte_hote(&dossier) {
        Some((f, pseudo)) => (Some(f), Some(pseudo)),
        None => (None, None),
    }
}

/// Le compte declare comme celui de l'hote — le dernier mis a jour s'il y en
/// a plusieurs: son fichier et son pseudo.
fn compte_hote(dossier: &Path) -> Option<(PathBuf, String)> {
    let mut noms: Vec<PathBuf> = fs::read_dir(dossier)
        .map(|it| it.filter_map(|e| e.ok().map(|e| e.path())).collect())
        .unwrap_or_default();
    noms.retain(|p| {
        p.file_name().and_then(|n| n.to_str()).is_some_and(|n| {
            n.len() == 37 && n.ends_with(".json") && n[..32].bytes().all(|o| o.is_ascii_digit() || (b'a'..=b'f').contains(&o))
        })
    });
    noms.sort();
    let mut meilleur: Option<(PathBuf, String, f64)> = None;
    for f in noms {
        let Ok(c) = lire_objet(&f) else { continue };
        let Some(pseudo) = c.get("pseudo").and_then(Value::as_str) else { continue };
        let maj = nombre(c.get("maj"));
        if vrai(c.get("hote")) && meilleur.as_ref().is_none_or(|m| maj > m.2) {
            meilleur = Some((f.clone(), pseudo.to_string(), maj));
        }
    }
    meilleur.map(|(f, pseudo, _)| (f, pseudo))
}
