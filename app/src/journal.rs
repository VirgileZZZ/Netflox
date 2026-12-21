//! Le journal de l'app: netflox.log dans son dossier de donnees.
//!
//! Avant, les erreurs partaient sur une console que personne ne voit (l'exe
//! n'en a pas). Y sont ecrits: la version de l'app et de WebView2 au
//! demarrage, la racine, le compte choisi, la reprise, les permissions et
//! fenetres refusees, les echecs d'ecriture du compte, un moteur de page qui
//! plante, et une panique (avec une boite qui dit ou lire le detail). Au-dela
//! de 1 Mo, le fichier repart neuf (l'ancien devient netflox.log.1).

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

static FICHIER: Mutex<Option<PathBuf>> = Mutex::new(None);

pub fn ouvrir(donnees: &Path) {
    let f = donnees.join("netflox.log");
    if fs::metadata(&f).map(|m| m.len() > 1_000_000).unwrap_or(false) {
        let _ = fs::rename(&f, donnees.join("netflox.log.1"));
    }
    if let Ok(mut g) = FICHIER.lock() {
        *g = Some(f);
    }
    // le crochet tourne avant l'arret, meme avec panic = "abort"
    std::panic::set_hook(Box::new(|info| {
        ecrire(&format!("PANIQUE {info}"));
        let chemin = FICHIER.lock().ok().and_then(|g| g.clone()).map(|p| p.display().to_string()).unwrap_or_default();
        rfd::MessageDialog::new()
            .set_level(rfd::MessageLevel::Error)
            .set_title("Netflox")
            .set_description(format!(
                "Netflox a rencontré une erreur et doit s'arrêter.\n\nTa progression déjà écrite ne bouge pas. \
                 Le détail est dans :\n{chemin}"
            ))
            .show();
    }));
}

pub fn ecrire(message: &str) {
    eprintln!("{message}");
    let Ok(g) = FICHIER.lock() else { return };
    let Some(f) = g.as_ref() else { return };
    if let Ok(mut o) = OpenOptions::new().create(true).append(true).open(f) {
        let _ = writeln!(o, "{} {message}", crate::iso_maintenant());
    }
}
