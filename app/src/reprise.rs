//! Reprise, au premier lancement, de ce que le navigateur gardait pour la page.
//!
//! La page range ses reglages dans le navigateur (cles « ad2. » de l'origine
//! file://). On les relit dans le profil qui en a — l'ancienne app Electron
//! d'abord, la plus a jour, puis le navigateur qui en a le plus — sur une
//! copie: l'original n'est jamais ouvert, et le navigateur peut rester lance.
//! Le format est celui de Chromium: cle « _file://\0 » + octet d'encodage +
//! nom, valeur prefixee de meme (0: UTF-16, sinon Latin-1).

use rusty_leveldb::{LdbIterator, Options, DB};
use serde_json::{Map, Value};
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub struct Reprise {
    pub de: String,
    pub cles: Map<String, Value>,
}

const DEBUT: &[u8] = b"_file://\x00";
const FIN: &[u8] = b"_file://\x01";
const PREFIXE_COPIE: &str = "netflox-import-";

fn decoder(o: &[u8]) -> Option<String> {
    let (&genre, reste) = o.split_first()?;
    if genre == 0 {
        let unites: Vec<u16> = reste.chunks_exact(2).map(|p| u16::from_le_bytes([p[0], p[1]])).collect();
        Some(String::from_utf16_lossy(&unites))
    } else {
        Some(reste.iter().map(|&c| c as char).collect())
    }
}

fn profils() -> Vec<(&'static str, PathBuf)> {
    let roaming = PathBuf::from(env::var_os("APPDATA").unwrap_or_default());
    let local = PathBuf::from(env::var_os("LOCALAPPDATA").unwrap_or_default());
    vec![
        // l'ancienne app (Electron): son profil est le dossier lui-meme
        ("Netflox (Electron)", roaming.join("Netflox")),
        ("Opera", roaming.join("Opera Software").join("Opera Stable").join("Default")),
        ("Opera GX", roaming.join("Opera Software").join("Opera GX Stable").join("Default")),
        ("Chrome", local.join("Google").join("Chrome").join("User Data").join("Default")),
        ("Edge", local.join("Microsoft").join("Edge").join("User Data").join("Default")),
    ]
}

fn suffixe() -> String {
    const SIGNES: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    let mut x = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0) as u64
        ^ ((std::process::id() as u64) << 32);
    (0..6)
        .map(|_| {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            SIGNES[(x % SIGNES.len() as u64) as usize] as char
        })
        .collect()
}

/// Les cles « ad2. » d'un profil, lues sur une copie de son stockage.
pub fn lire_profil(dossier: &Path) -> Option<Map<String, Value>> {
    let source = dossier.join("Local Storage").join("leveldb");
    if !source.is_dir() {
        return None;
    }
    let copie = env::temp_dir().join(format!("{PREFIXE_COPIE}{}", suffixe()));
    fs::create_dir_all(&copie).ok()?;
    let resultat = (|| {
        for e in fs::read_dir(&source).ok()?.flatten() {
            if e.file_name() == "LOCK" {
                continue; // tenu par le navigateur ouvert
            }
            let _ = fs::copy(e.path(), copie.join(e.file_name()));
        }
        let options = Options { create_if_missing: false, ..Options::default() };
        let mut db = DB::open(&copie, options).ok()?;
        let mut cles = Map::new();
        {
            let mut it = db.new_iter().ok()?;
            it.seek(DEBUT);
            while let Some((k, v)) = it.current() {
                if k.as_ref() >= FIN {
                    break;
                }
                if let (Some(nom), Some(valeur)) = (decoder(&k[DEBUT.len()..]), decoder(&v)) {
                    if nom.starts_with("ad2.") && !v.is_empty() {
                        cles.insert(nom, Value::from(valeur));
                    }
                }
                if !it.advance() {
                    break;
                }
            }
        }
        let _ = db.close();
        Some(cles)
    })();
    let _ = fs::remove_dir_all(&copie);
    resultat
}

/// Une copie laissee par un arret brutal pendant la reprise (elle contient
/// le stockage d'autres sites): retiree au lancement suivant. Seulement les
/// dossiers que l'app cree, a leur prefixe.
pub fn nettoyer_copies() {
    let Ok(it) = fs::read_dir(env::temp_dir()) else { return };
    for e in it.flatten() {
        let nom = e.file_name().to_string_lossy().into_owned();
        if let Some(fin) = nom.strip_prefix(PREFIXE_COPIE) {
            if fin.len() == 6 && fin.bytes().all(|c| c.is_ascii_alphanumeric()) {
                let _ = fs::remove_dir_all(e.path());
            }
        }
    }
}

/// Ce qu'il y a a reprendre: l'ancienne app si elle a quelque chose, sinon
/// le navigateur qui en a le plus. Rien si c'est deja fait.
pub fn preparer(deja_fait: bool, sans_import: bool) -> Option<Reprise> {
    nettoyer_copies();
    if deja_fait || sans_import {
        return None;
    }
    let mut meilleur: Option<Reprise> = None;
    for (nom, dossier) in profils() {
        let Some(cles) = lire_profil(&dossier) else { continue };
        if cles.is_empty() {
            continue;
        }
        if nom.starts_with("Netflox") {
            return Some(Reprise { de: nom.into(), cles });
        }
        if meilleur.as_ref().is_none_or(|m| cles.len() > m.cles.len()) {
            meilleur = Some(Reprise { de: nom.into(), cles });
        }
    }
    meilleur
}
