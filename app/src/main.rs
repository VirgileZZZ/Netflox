/* Netflox, l'app: la bibliotheque dans sa propre fenetre, sur ce PC seulement.
 *
 * Pas de serveur, pas de tunnel: la fenetre ouvre la vraie page du projet
 * (index.html et js/), exactement comme un double-clic dans le navigateur.
 * Ce qu'on change sur le site arrive donc tel quel dans l'app. Elle tourne
 * sur WebView2, le moteur de Chromium que Windows a deja: quelques Mo, au
 * lieu d'un Chromium entier embarque.
 *
 * Ce que l'app fait en plus d'un onglet:
 *  - RTX Video Super Resolution allumee d'office (le drapeau qu'Opera perd a
 *    chaque mise a jour);
 *  - le dossier videos rouvert sans clic d'une fois sur l'autre;
 *  - au premier lancement, ce que l'ancienne app ou le navigateur gardait
 *    pour la page (edits vus, favoris, titres, volume...) est recopie;
 *  - a la fermeture, la page finit d'ecrire ses fiches avant que la fenetre
 *    parte: un onglet ferme pouvait couper l'ecriture en route;
 *  - le compte de l'hote est celui de l'app: sa progression et ses edits vus
 *    y arrivent, et ce qu'on regarde ici y repart — dans le meme
 *    comptes/<id>.json que le serveur de partage, avec les memes regles;
 *  - le partage d'un clic, sans fenetre console: la page montre le lien et
 *    son QR code (appli.rs);
 *  - les mises a jour depuis les releases GitHub, verifiees avant d'etre
 *    posees, jamais sans un clic (maj.rs);
 *  - l'installation pour l'utilisateur: menu Demarrer, desinstallation
 *    depuis les Parametres de Windows (appli.rs).
 *
 * Options, surtout pour les essais:
 *   --racine <dossier>    le dossier qui contient index.html (sinon: trouve tout seul)
 *   --donnees <dossier>   ou l'app range ses donnees (sinon: %APPDATA%/Netflox)
 *   --sans-import         ne rien reprendre d'ailleurs
 *   --compte <pseudo>     un autre compte que celui de l'hote
 *   --essai               fenetre hors de l'ecran, sans prendre la main (tests)
 *   --remote-debugging-port=<port>   pour piloter la page (tests)
 *   --desinstaller [--silencieux]    ce que lance « Desinstaller » dans Windows
 * Et pour les essais seulement (avec --essai):
 *   --essai-maj=<release.json>       une release lue sur le disque au lieu de GitHub
 *   --essai-version=<x.y.z>          la version que l'app croit etre
 *   --essai-partage=<script.py>      un faux partager.py
 */
#![windows_subsystem = "windows"]

mod appli;
mod compte;
mod journal;
mod maj;
mod reprise;

use compte::{Compte, Objet};
use serde_json::{json, Value};
use std::borrow::Cow;
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;
use tao::dpi::{LogicalPosition, LogicalSize, PhysicalPosition, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::platform::windows::{IconExtWindows, WindowBuilderExtWindows, WindowExtWindows};
use tao::window::{Fullscreen, Icon, Theme, Window, WindowBuilder};
use webview2_com::Microsoft::Web::WebView2::Win32::{
    ICoreWebView2ContextMenuRequestedEventArgs, ICoreWebView2_11, COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND,
    COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR, COREWEBVIEW2_PERMISSION_KIND, COREWEBVIEW2_PERMISSION_KIND_FILE_READ_WRITE,
    COREWEBVIEW2_PERMISSION_STATE_ALLOW, COREWEBVIEW2_PERMISSION_STATE_DENY, COREWEBVIEW2_PROCESS_FAILED_KIND,
    COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED,
};
use webview2_com::{
    take_pwstr, CallDevToolsProtocolMethodCompletedHandler, ContainsFullScreenElementChangedEventHandler,
    ContextMenuRequestedEventHandler, PermissionRequestedEventHandler, ProcessFailedEventHandler,
    WebMessageReceivedEventHandler,
};
use windows::core::{w, Interface, HSTRING, PCWSTR, PWSTR};
use windows::Win32::Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS, HWND, LPARAM, WPARAM};
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::Shell::{SetCurrentProcessExplicitAppUserModelID, ShellExecuteW};
use windows::Win32::UI::WindowsAndMessaging::{
    GetWindowThreadProcessId, IsIconic, IsWindow, PostMessageW, SetForegroundWindow, ShowWindow, SW_RESTORE, SW_SHOWNORMAL,
    WM_CLOSE,
};
use wry::http::{Request, Response};
use wry::{
    NewWindowResponse, PageLoadEvent, PermissionKind, PermissionResponse, WebContext, WebView, WebViewBuilder,
    WebViewBuilderExtWindows, WebViewExtWindows,
};

/* --------------------------------------------------------------- options -- */

/// « --compte pseudo » comme « --compte=pseudo ».
fn option(nom: &str, argv: &[String]) -> Option<String> {
    let egal = format!("{nom}=");
    if let Some(a) = argv.iter().find(|a| a.starts_with(&egal)) {
        return Some(a[egal.len()..].to_string());
    }
    let i = argv.iter().position(|a| a == nom)?;
    (i > 0 && i + 1 < argv.len()).then(|| argv[i + 1].clone())
}

fn absolu(p: &str) -> PathBuf {
    let p = std::path::absolute(p).unwrap_or_else(|_| PathBuf::from(p));
    normaliser(&p)
}

/// Les « .. » et « . » retires sans toucher au disque.
fn normaliser(p: &Path) -> PathBuf {
    let mut out = PathBuf::new();
    for c in p.components() {
        match c {
            Component::ParentDir => {
                out.pop();
            }
            Component::CurDir => {}
            autre => out.push(autre.as_os_str()),
        }
    }
    out
}

/* ------------------------------------------------------------------ etat -- */
/* netflox.json: le dossier de la page, le compte retenu, la fenetre, la
   reprise deja faite. Le meme fichier que l'ancienne app. */

struct Etat {
    chemin: PathBuf,
    v: Objet,
}

impl Etat {
    fn lire(chemin: PathBuf) -> Etat {
        let v = fs::read_to_string(&chemin)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .and_then(|v| v.as_object().cloned())
            .unwrap_or_default();
        Etat { chemin, v }
    }
    fn ecrire(&self) {
        let _ = (|| -> std::io::Result<()> {
            if let Some(d) = self.chemin.parent() {
                fs::create_dir_all(d)?;
            }
            let mut tmp = self.chemin.as_os_str().to_owned();
            tmp.push(".tmp");
            {
                // pousse sur le disque avant d'etre mis en place: une coupure
                // de courant ne laisse pas un netflox.json vide
                let mut f = fs::File::create(&tmp)?;
                std::io::Write::write_all(&mut f, serde_json::to_string_pretty(&self.v).unwrap_or_default().as_bytes())?;
                f.sync_all()?;
            }
            fs::rename(&tmp, &self.chemin)
        })();
    }
    fn texte(&self, k: &str) -> Option<String> {
        self.v.get(k).and_then(Value::as_str).map(str::to_string)
    }
}

/* ---------------------------------------------------------- ou est la page -- */

fn est_racine(d: &Path) -> bool {
    d.join("index.html").is_file() && d.join("js").join("01-outils.js").is_file()
}

/// L'exe vit sous app/target/... dans le projet: en remontant, on tombe sur
/// index.html. Deplace ailleurs, il se souvient du dernier dossier, ou le demande.
fn trouver_racine(argv: &[String], etat: &Etat) -> Option<PathBuf> {
    if let Some(d) = option("--racine", argv) {
        let d = absolu(&d);
        return est_racine(&d).then_some(d);
    }
    if let Some(exe) = env::current_exe().ok().and_then(|e| e.parent().map(Path::to_path_buf)) {
        let mut d = Some(exe.as_path());
        while let Some(x) = d {
            if est_racine(x) {
                return Some(x.to_path_buf());
            }
            d = x.parent();
        }
    }
    if let Some(r) = etat.texte("racine").map(PathBuf::from).filter(|r| est_racine(r)) {
        return Some(r);
    }
    rfd::FileDialog::new()
        .set_title("Où est Netflox ? (le dossier qui contient index.html)")
        .pick_folder()
        .filter(|d| est_racine(d))
}

/// Les entrees du menu du clic droit qui restent; les autres, et les
/// separateurs en trop, sont retires. Rend les noms gardes.
const MENU_GARDE: &[&str] = &[
    "cut", "copy", "paste", "pasteAndMatchStyle", "selectAll", "undo", "redo", "emoji", "spellCheck",
    "copyImage", "copyLinkLocation", "copyImageLocation",
];
unsafe fn reduire_menu(args: &ICoreWebView2ContextMenuRequestedEventArgs) -> windows::core::Result<Vec<String>> {
    let items = args.MenuItems()?;
    let mut n = 0u32;
    items.Count(&mut n)?;
    for i in (0..n).rev() {
        let item = items.GetValueAtIndex(i)?;
        let mut nom = PWSTR::null();
        item.Name(&mut nom)?;
        let nom = take_pwstr(nom);                // rendu dans tous les cas, separateurs compris
        let mut genre = COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND::default();
        item.Kind(&mut genre)?;
        if genre != COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR && !MENU_GARDE.contains(&nom.as_str()) {
            items.RemoveValueAtIndex(i)?;
        }
    }
    // les separateurs: jamais au bord, jamais deux de suite
    let mut gardees = Vec::new();
    let mut precedent_separe = true;
    items.Count(&mut n)?;
    let mut i = 0;
    while i < n {
        let item = items.GetValueAtIndex(i)?;
        let mut genre = COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND::default();
        item.Kind(&mut genre)?;
        let separe = genre == COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR;
        if separe && (precedent_separe || i + 1 == n) {
            items.RemoveValueAtIndex(i)?;
            n -= 1;
            continue;
        }
        if !separe {
            let mut nom = PWSTR::null();
            item.Name(&mut nom)?;
            gardees.push(take_pwstr(nom));
        }
        precedent_separe = separe;
        i += 1;
    }
    // un separateur reste au bout si l'entree d'apres a ete retiree
    if n > 0 {
        let item = items.GetValueAtIndex(n - 1)?;
        let mut genre = COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND::default();
        item.Kind(&mut genre)?;
        if genre == COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR {
            items.RemoveValueAtIndex(n - 1)?;
        }
    }
    Ok(gardees)
}

/// file:///F:/SERIES/index.html, chaque caractere hors du commun encode.
fn url_fichier(p: &Path) -> String {
    let brut = p.to_string_lossy().replace('\\', "/");
    let mut out = String::from("file:///");
    for o in brut.bytes() {
        if o.is_ascii_alphanumeric() || b"-._~/:".contains(&o) {
            out.push(o as char);
        } else {
            out.push_str(&format!("%{o:02X}"));
        }
    }
    out
}

fn decoder_pourcent(s: &str) -> String {
    let o = s.as_bytes();
    let mut out = Vec::with_capacity(o.len());
    let mut i = 0;
    while i < o.len() {
        if o[i] == b'%' && i + 2 < o.len() {
            let chiffre = |c: u8| (c as char).to_digit(16);
            if let (Some(h), Some(l)) = (chiffre(o[i + 1]), chiffre(o[i + 2])) {
                out.push((h * 16 + l) as u8);
                i += 3;
                continue;
            }
        }
        out.push(o[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// Un fichier sous le dossier de Netflox (un document de la bibliotheque).
/// Le chemin sur le disque d'une adresse file:///, sans son #... ni son ?...
fn chemin_local(url: &str) -> Option<PathBuf> {
    let reste = url.get(..8).filter(|d| d.eq_ignore_ascii_case("file:///")).map(|_| &url[8..])?;
    let sans = reste.split(['#', '?']).next().unwrap_or("");
    Some(normaliser(Path::new(&decoder_pourcent(sans).replace('/', "\\"))))
}

fn sous_la_racine(url: &str, racine: &Path) -> bool {
    let Some(p) = chemin_local(url) else { return false };
    let r = racine.to_string_lossy().to_lowercase();
    let r = r.trim_end_matches('\\');
    let p = p.to_string_lossy().to_lowercase();
    p.len() > r.len() + 1 && p.starts_with(r) && p.as_bytes()[r.len()] == b'\\'
}

/// L'adresse est-elle celle de la page du projet (index.html), a son #... ou
/// son ?... pres? Seule elle a droit au compte, aux messages et au dossier.
fn page_du_projet(url: &str, page: &Path) -> bool {
    chemin_local(url).is_some_and(|p| p.to_string_lossy().eq_ignore_ascii_case(&page.to_string_lossy()))
}

/* Ce qu'un document de la bibliotheque peut etre, quand la page l'ouvre a
   part: Windows le donne a son programme (lecteur PDF, liseuse, lecteur
   video). Jamais une page web (.html, .svg) ni un programme: il tournerait
   hors de tout garde-fou. */
const A_PART: &[&str] = &["pdf", "epub", "cbz", "cbr", "cb7", "mobi", "azw3", "djvu", "txt", "md", "jpg", "jpeg",
                          "png", "webp", "gif", "avif", "mp4", "mkv", "webm", "mov", "avi", "m4v", "mp3", "m4a", "flac",
                          "ogg", "opus"];

fn ouvrir_a_part(chemin: &Path) -> bool {
    let ext = chemin.extension().and_then(|e| e.to_str()).unwrap_or("").to_ascii_lowercase();
    if !A_PART.contains(&ext.as_str()) || !chemin.is_file() {
        return false;
    }
    let r = unsafe {
        ShellExecuteW(None, w!("open"), &HSTRING::from(chemin.as_os_str()), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL)
    };
    if (r.0 as isize) <= 32 {
        journal::ecrire(&format!("Document pas ouvert ({}) : {}", r.0 as isize, chemin.display()));
    }
    true
}

/// Un jeton par lancement, pour le pont vers l'app: seul le script pose dans
/// index.html le connait. Pas besoin d'aleatoire cryptographique: il ne sert
/// qu'a ecarter les autres pages de la meme fenetre.
fn jeton_du_lancement() -> String {
    let pile = 0u8;
    compte::id_compte(&format!("{:?}|{}|{:p}", std::time::SystemTime::now(), std::process::id(), &pile))
}

/// Un lien vers le web (IMDb...) part dans le navigateur.
fn ouvrir_dehors(url: &str) {
    let r = unsafe { ShellExecuteW(None, w!("open"), &HSTRING::from(url), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL) };
    if (r.0 as isize) <= 32 {
        journal::ecrire(&format!("Lien pas ouvert ({}) : {url}", r.0 as isize));
    }
}

fn est_web(url: &str) -> bool {
    let u = url.to_ascii_lowercase();
    u.starts_with("http://") || u.starts_with("https://")
}

fn iso_maintenant() -> String {
    let ms = compte::maintenant_ms() as i64;
    let (s, milli) = (ms.div_euclid(1000), ms.rem_euclid(1000));
    let (jours, sec) = (s.div_euclid(86400), s.rem_euclid(86400));
    // jours depuis 1970 -> date civile (Howard Hinnant)
    let z = jours + 719468;
    let ere = z.div_euclid(146097);
    let doe = z - ere * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let j = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let a = yoe + ere * 400 + if m <= 2 { 1 } else { 0 };
    format!("{a:04}-{m:02}-{j:02}T{:02}:{:02}:{:02}.{milli:03}Z", sec / 3600, sec % 3600 / 60, sec % 60)
}

/* --------------------------------------------------- ce que la page recoit -- */

/* Avant les scripts de la page, dans le cadre principal:
   1. au tout premier lancement, ce que l'ancienne app ou le navigateur
      gardait pour Netflox est pose dans le stockage de l'app — seulement
      s'il est encore vide: on n'ecrase jamais ce que l'app a deja appris;
   2. window.netfloxApp.compte: le compte de l'hote (js/16-compte.js). La
      page le lit d'un trait, sans attendre: une requete synchrone a l'app;
   3. F5, F11, F12 et les boutons « precedent » de la souris. */
const AVANT_LA_PAGE: &str = r#"(function () {
  'use strict';
  if (location.protocol !== 'file:') return;
  if (window !== window.top) return;            // pas dans un cadre (un document ouvert dans la page)
  // la page du projet seulement: une autre page locale n'a ni le compte ni le jeton
  try { if (decodeURIComponent(location.pathname).toLowerCase() !== __PAGE__) return; } catch (e) { return; }
  var APP = 'http://netflox.localhost/', JETON = __JETON__;
  function demander(chemin) {
    var x = new XMLHttpRequest();
    x.open('GET', APP + chemin + (chemin.indexOf('?') < 0 ? '?' : '&') + 'jeton=' + JETON, false);
    x.send(null);
    return x.status === 200 ? JSON.parse(x.responseText) : null;
  }
  // le canal de WebView2: celui de wry perd les messages des pages file://
  function envoyer(m) { try { window.chrome.webview.postMessage(JSON.stringify(m)); } catch (e) {} }
  try {
    var recu = demander('import');
    if (recu && recu.cles) {
      var vide = true;
      for (var i = 0; i < localStorage.length; i++)
        if (String(localStorage.key(i)).indexOf('ad2.') === 0) { vide = false; break; }
      var n = 0;
      if (vide) for (var k in recu.cles) { try { localStorage.setItem(k, recu.cles[k]); n++; } catch (e) {} }
      demander('import-fait?n=' + n);
    }
  } catch (e) {}
  var compte = Object.freeze({
    // { pseudo, hote, donnees }, ou null; siChange: null aussi quand rien n'a bouge depuis
    lire: function (siChange) { try { return demander('compte/lire?siChange=' + (siChange ? 1 : 0)); } catch (e) { return null; } },
    // part tout de suite a l'app, qui ecrit meme si la page s'en va
    sauver: function (donnees) { envoyer({ t: 'sauver', donnees: donnees }); }
  });
  /* Le reste de l'app: etat() se lit d'un trait (partage, mises a jour,
     installation); agir() part tout de suite, et la reponse revient plus
     tard par l'evenement « netflox-app » de window. */
  function etat() { try { return demander('app/etat'); } catch (e) { return null; } }
  function agir(quoi, d) {
    var m = { t: 'app', quoi: String(quoi) };
    if (d) for (var k in d) if (k !== 't' && k !== 'quoi') m[k] = d[k];
    envoyer(m);
  }
  Object.defineProperty(window, 'netfloxApp', { value: Object.freeze({ compte: compte, version: __VERSION__, etat: etat, agir: agir }), enumerable: false });

  /* Ce que la page fait en quittant (position de l'episode, fiches a ecrire,
     temps passe sur l'edit), lance a la main, puis le temps que le disque
     suive: ses ecritures sont asynchrones, une fermeture seche les coupait. */
  function vider() {
    try { dispatchEvent(new Event('beforeunload')); } catch (e) {}
    try { if (typeof compteSauver === 'function') compteSauver(); } catch (e) {}
    return new Promise(function (r) { setTimeout(r, 900); });
  }
  var recharge = false;
  addEventListener('keydown', function (e) {
    var k = e.key || '', bas = k.toLowerCase();
    // F11 pendant une video en plein ecran: on sort de la video (sinon la
    // fenetre et la page ne savaient plus qui etait en plein ecran)
    if (k === 'F11') { e.preventDefault(); if (document.fullscreenElement) document.exitFullscreen().catch(function () {}); else envoyer({ t: 'plein-ecran' }); }
    // Alt + fleches: precedent et suivant, comme dans le navigateur
    else if (e.altKey && (k === 'ArrowLeft' || k === 'ArrowRight') && !e.ctrlKey && !e.shiftKey) {
      e.preventDefault(); if (k === 'ArrowLeft') history.back(); else history.forward();
    }
    else if (k === 'F5' || (e.ctrlKey && bas === 'r')) {
      e.preventDefault();
      if (!recharge) { recharge = true; vider().then(function () { location.reload(); }); }
    }
    else if (k === 'F12' || (e.ctrlKey && e.shiftKey && bas === 'i')) { e.preventDefault(); envoyer({ t: 'outils' }); }
    // Echap sort aussi du plein ecran de F11 (la page garde sa touche: rien n'est empeche)
    else if (k === 'Escape' && !document.fullscreenElement) envoyer({ t: 'quitter-plein-ecran' });
  }, true);
  // les boutons « precedent » de la souris: le retour de la page, comme dans le navigateur
  addEventListener('mouseup', function (e) {
    if (e.button === 3) { e.preventDefault(); history.back(); }
    else if (e.button === 4) { e.preventDefault(); history.forward(); }
  }, true);
})();"#;

/// Lance a la fermeture: la page vide ce qu'elle a en cours, puis le dit.
const VIDER_PUIS_FERMER: &str = r#"(async () => {
  try { dispatchEvent(new Event('beforeunload')); } catch (e) {}
  try { if (typeof compteSauver === 'function') compteSauver(); } catch (e) {}
  await new Promise(r => setTimeout(r, 900));
  try { window.chrome.webview.postMessage('{"t":"vide"}'); } catch (e) {}
})();"#;

/// Le clic sur « Rouvrir » de l'accueil (voir rouvrir_dossier).
const CLIC_ROUVRIR: &str = "(() => { const b = document.getElementById('btnResume'); if (b){ b.click(); return 'clic'; } \
     const w = document.getElementById('welcome'); return w && w.hidden ? 'ouvert' : 'attente'; })()";

/* ---------------------------------------------------------------- events -- */

enum Evt {
    PageChargee(String),
    Titre(String),
    PleinEcranPage(bool),
    Message(String),
    Rouvrir(u32),
    ImportFait(String, u64),
    FermerMaintenant,
    MoteurArrete,
    /// a dire a la page (evenement « netflox-app »)
    AppDit(Value),
    /// une verification des mises a jour a eu lieu (l'heure, en secondes)
    MajVerifiee(u64),
    /// la nouvelle version est posee: fermer, puis la lancer
    Relancer(PathBuf),
}

enum Ecriture {
    Donnees(Objet),
    Fin(mpsc::Sender<()>),
}

/// Ce que lit la page pendant qu'elle se charge (requetes synchrones).
struct Partage {
    jeton: String,
    compte: Arc<Compte>,
    reprise: Mutex<Option<reprise::Reprise>>,
    proxy: Mutex<EventLoopProxy<Evt>>,
    app: Arc<appli::Appli>,
}

fn reponse(corps: String, origine: &str) -> Response<Cow<'static, [u8]>> {
    let mut r = Response::builder()
        .header("Content-Type", "application/json; charset=utf-8")
        .header("Cache-Control", "no-store");
    // une page locale (file://, que Chromium annonce « null » ou « file:// »)
    // lit la reponse; une page du web, jamais
    if origine == "null" || origine.starts_with("file:") {
        r = r.header("Access-Control-Allow-Origin", origine);
    }
    r.body(Cow::Owned(corps.into_bytes())).unwrap()
}

fn servir(p: &Partage, req: &Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    let chemin = req.uri().path().trim_start_matches('/');
    let requete = req.uri().query().unwrap_or("");
    let param = |nom: &str| {
        requete.split('&').find_map(|kv| kv.strip_prefix(nom).and_then(|r| r.strip_prefix('='))).unwrap_or("")
    };
    // sans le jeton du lancement (que seule index.html recoit), rien: une autre
    // page de la fenetre ne lit pas le compte de l'hote
    if param("jeton") != p.jeton || req.method() != "GET" {
        return Response::builder().status(403).body(Cow::Borrowed(&b""[..])).unwrap();
    }
    let origine = req.headers().get("Origin").and_then(|v| v.to_str().ok()).unwrap_or("null").to_string();
    let reponse = |corps: String| reponse(corps, &origine);
    match chemin {
        "compte/lire" => reponse(p.compte.lire(param("siChange") == "1")),
        "app/etat" => reponse(p.app.etat().to_string()),
        "import" => {
            let r = p.reprise.lock().unwrap();
            reponse(match r.as_ref() {
                Some(r) => json!({ "de": r.de, "cles": r.cles }).to_string(),
                None => "null".into(),
            })
        }
        "import-fait" => {
            if let Some(r) = p.reprise.lock().unwrap().take() {
                let n = param("n").parse().unwrap_or(0);
                let _ = p.proxy.lock().unwrap().send_event(Evt::ImportFait(r.de, n));
            }
            reponse("true".into())
        }
        _ => Response::builder().status(404).body(Cow::Borrowed(&b""[..])).unwrap(),
    }
}

/* ------------------------------------------------------- une seule fenetre -- */
/* Relancee pendant qu'elle tourne: la fenetre deja ouverte revient devant.
   Une par dossier de donnees, comme Electron: les essais ne derangent pas
   l'app ouverte. */

fn verrou(donnees: &Path) -> bool {
    let empreinte = compte::id_compte(&donnees.to_string_lossy());
    let nom = HSTRING::from(format!("Local\\Netflox-{}", &empreinte[..16]));
    unsafe {
        // le handle n'est jamais ferme: le mutex vit autant que l'app (c'est le
        // verrou). Personne n'a besoin d'en etre proprietaire.
        let h = CreateMutexW(None, false, &nom);
        let seule = GetLastError() != ERROR_ALREADY_EXISTS;
        match h {
            Ok(h) if !seule => {
                // pas le notre: on le lache, sinon il survivrait a l'autre
                // instance (une relance apres mise a jour l'attend)
                let _ = CloseHandle(h);
            }
            h => std::mem::forget(h),
        }
        seule
    }
}

fn ramener_l_autre(donnees: &Path, argv: &[String]) {
    let lu = fs::read_to_string(donnees.join("fenetre.hwnd")).unwrap_or_default();
    let mut morceaux = lu.split_whitespace();
    let h = morceaux.next().and_then(|s| s.parse::<isize>().ok());
    let pid = morceaux.next().and_then(|s| s.parse::<u32>().ok());
    if let (Some(h), Some(pid)) = (h, pid) {
        let hwnd = HWND(h as *mut _);
        unsafe {
            let mut proprio = 0u32;
            GetWindowThreadProcessId(hwnd, Some(&mut proprio));
            if IsWindow(Some(hwnd)).as_bool() && proprio == pid {
                if IsIconic(hwnd).as_bool() {
                    let _ = ShowWindow(hwnd, SW_RESTORE);
                }
                let _ = SetForegroundWindow(hwnd);
            }
        }
    }
    let autres: Vec<&str> = ["--compte", "--racine"].into_iter().filter(|o| option(o, argv).is_some()).collect();
    if !autres.is_empty() {
        rfd::MessageDialog::new()
            .set_level(rfd::MessageLevel::Info)
            .set_title("Netflox")
            .set_description(format!(
                "Netflox est déjà ouvert.\n\nFerme-le, puis relance-le pour appliquer {}.",
                autres.join(", ")
            ))
            .show();
    }
}

/* ------------------------------------------------------------------ main -- */

fn main() {
    let argv: Vec<String> = env::args().collect();

    // pour les essais: la fusion du compte, sans fenetre (entree.json -> sortie.json)
    if let Some(i) = argv.iter().position(|a| a == "--essai-fusion") {
        let lire = |k: usize| -> Value {
            argv.get(i + k).and_then(|f| fs::read_to_string(f).ok()).and_then(|s| serde_json::from_str(&s).ok()).unwrap_or(Value::Null)
        };
        let entree = lire(1);
        let sortie = match (&entree[0], &entree[1]) {
            (a, Value::Object(r)) if entree.get(2).and_then(Value::as_str) == Some("edstats") => {
                Value::Object(compte::fusionner_edstats(a.as_object().unwrap_or(&Objet::new()), r))
            }
            (a, Value::Object(r)) => Value::Object(compte::fusionner_donnees(a, r)),
            _ => Value::Null,
        };
        if let Some(f) = argv.get(i + 2) {
            let _ = fs::write(f, sortie.to_string());
        }
        return;
    }

    // pour les essais: ce que la reprise lirait dans un profil (le nombre de cles, sans leur contenu)
    if let Some(i) = argv.iter().position(|a| a == "--essai-reprise") {
        let cles = argv.get(i + 1).and_then(|d| reprise::lire_profil(Path::new(d)));
        let resume = match cles {
            Some(c) => json!({ "cles": c.len(), "octets": c.values().map(|v| v.as_str().map_or(0, str::len)).sum::<usize>() }),
            None => Value::Null,
        };
        if let Some(f) = argv.get(i + 2) {
            let _ = fs::write(f, resume.to_string());
        }
        return;
    }

    let donnees = match option("--donnees", &argv) {
        Some(d) => absolu(&d),
        None => {
            // %APPDATA% absent ou relatif (lance par un autre programme): le
            // dossier du profil Windows, jamais le dossier courant
            let appdata = env::var_os("APPDATA").map(PathBuf::from).filter(|p| p.is_absolute())
                .or_else(|| env::var_os("USERPROFILE").map(|u| PathBuf::from(u).join("AppData").join("Roaming")))
                .filter(|p| p.is_absolute());
            let Some(appdata) = appdata else {
                rfd::MessageDialog::new()
                    .set_level(rfd::MessageLevel::Error)
                    .set_title("Netflox")
                    .set_description("Le dossier de ton profil Windows (%APPDATA%) est introuvable : Netflox ne sait pas où ranger ses données.")
                    .show();
                return;
            };
            appdata.join("Netflox")
        }
    };
    let _ = fs::create_dir_all(&donnees);
    let essai = argv.iter().any(|a| a == "--essai");
    if argv.iter().any(|a| a == "--desinstaller") {
        return desinstaller(&donnees, &argv, essai);
    }
    // relancee apres une mise a jour: l'ancienne finit de se fermer
    let apres_maj = argv.iter().any(|a| a == "--apres-maj");
    let mut seule = verrou(&donnees);
    for _ in 0..if apres_maj { 60 } else { 0 } {
        if seule {
            break;
        }
        thread::sleep(Duration::from_millis(250));
        seule = verrou(&donnees);
    }
    if !seule {
        return ramener_l_autre(&donnees, &argv);
    }
    journal::ouvrir(&donnees);
    // un identifiant d'appli: la fenetre et un raccourci epingle se regroupent
    // dans la barre des taches, ou que soit l'exe
    if !essai {
        let _ = unsafe { SetCurrentProcessExplicitAppUserModelID(w!("VirgileZZZ.Netflox")) };
    }

    // WebView2 absent ou en panne: l'app disparaissait sans un mot
    let moteur = match wry::webview_version() {
        Ok(v) => v,
        Err(e) => {
            journal::ecrire(&format!("WebView2 introuvable : {e}"));
            moteur_absent(&e.to_string());
            return;
        }
    };
    journal::ecrire(&format!("Netflox {} demarre (WebView2 {moteur})", env!("CARGO_PKG_VERSION")));

    let mut etat = Etat::lire(donnees.join("netflox.json"));
    let Some(racine) = trouver_racine(&argv, &etat) else {
        rfd::MessageDialog::new()
            .set_level(rfd::MessageLevel::Error)
            .set_title("Netflox")
            .set_description("Le dossier de Netflox (celui qui contient index.html) est introuvable.")
            .show();
        return;
    };
    let racine_txt = racine.to_string_lossy().into_owned();
    if option("--racine", &argv).is_none() && etat.texte("racine").as_deref() != Some(racine_txt.as_str()) {
        etat.v.insert("racine".into(), Value::from(racine_txt));
        etat.ecrire();
    }

    // l'ancienne app notait « importFait »: la sienne ne compte pas, son
    // stockage a elle n'arrive pas dans celui-ci sans cette reprise
    let deja_repris = etat.v.contains_key("reprise");
    let sans_import = argv.iter().any(|a| a == "--sans-import");
    if !deja_repris && !sans_import {
        // si la lecture d'un profil plante, la note reste: le lancement
        // suivant saute la reprise au lieu de replanter
        etat.v.insert("reprise".into(), json!({ "en_cours": true, "le": iso_maintenant() }));
        etat.ecrire();
    }
    let a_importer = reprise::preparer(deja_repris, sans_import);
    if !deja_repris && !sans_import {
        match &a_importer {
            // lue sans encombre: la page la posera, et import-fait la notera
            Some(r) => {
                journal::ecrire(&format!("Reprise : {} cles depuis {}", r.cles.len(), r.de));
                etat.v.shift_remove("reprise");
            }
            // rien a reprendre: c'est note, on ne cherche plus a chaque lancement
            None => {
                etat.v.insert("reprise".into(), json!({ "de": null, "cles": 0, "le": iso_maintenant() }));
            }
        }
        etat.ecrire();
    } else if etat.v.get("reprise").and_then(|r| r.get("en_cours")).is_some() {
        journal::ecrire("Reprise sautee : la precedente s'est arretee en route");
    }

    let demande = option("--compte", &argv);
    let (fichier, retenir) = compte::trouver(&racine, demande.as_deref(), etat.texte("compte").as_deref());
    if let Some(pseudo) = retenir {
        etat.v.insert("compte".into(), Value::from(pseudo));
        etat.ecrire();
    }
    journal::ecrire(&format!("Racine {} ; compte {}", racine.display(),
        fichier.as_ref().map(|f| f.display().to_string()).unwrap_or_else(|| "aucun".into())));
    let compte = Arc::new(Compte::new(fichier, &racine));

    // partage, mises a jour, installation (appli.rs, maj.rs)
    let exe = env::current_exe().unwrap_or_default();
    let version = option("--essai-version", &argv).filter(|_| essai).unwrap_or_else(|| env!("CARGO_PKG_VERSION").to_string());
    if !maj::depuis_les_sources(&exe) {
        maj::nettoyer(&exe);
    }
    appli::rafraichir_version(&exe, &version, essai);
    let script = option("--essai-partage", &argv).filter(|_| essai).map(|s| absolu(&s))
        .unwrap_or_else(|| racine.join("outils").join("partager.py"));
    let reglage_maj = etat.v.get("maj").and_then(Value::as_object).cloned().unwrap_or_default();
    let app = Arc::new(appli::Appli {
        exe: exe.clone(),
        essai,
        version: version.clone(),
        partage: appli::Partage::new(&racine, script),
        maj: Mutex::new(appli::EtatMaj {
            auto: reglage_maj.get("auto").and_then(Value::as_bool).unwrap_or(true),
            verifie_le: reglage_maj.get("verifie_le").and_then(Value::as_u64).unwrap_or(0),
            offre: None,
            en_cours: None,
            erreur: None,
        }),
        essai_maj: option("--essai-maj", &argv).filter(|_| essai).map(|s| absolu(&s)),
    });

    // les ecritures du compte, dans l'ordre, sans bloquer la fenetre
    let (ecrire, file) = mpsc::channel::<Ecriture>();
    {
        let compte = compte.clone();
        thread::spawn(move || {
            for e in file {
                match e {
                    Ecriture::Donnees(d) => compte.ecrire(&d),
                    Ecriture::Fin(fait) => {
                        let _ = fait.send(());
                    }
                }
            }
        });
    }

    /* ---------------------------------------------------------- fenetre -- */
    let event_loop = EventLoopBuilder::<Evt>::with_user_event().build();
    let proxy = event_loop.create_proxy();

    let bornes = etat.v.get("fenetre").and_then(Value::as_object).cloned().unwrap_or_default();
    let nb = |k: &str| bornes.get(k).and_then(Value::as_f64);
    let maximise = bornes.get("maximise").and_then(Value::as_bool).unwrap_or(false);
    // une place retenue sur un ecran debranche depuis: la fenetre ne s'ouvre plus dans le vide
    let sur_un_ecran = |x: f64, y: f64| {
        event_loop.available_monitors().any(|m| {
            let e = m.scale_factor();
            let (p, t) = (m.position().to_logical::<f64>(e), m.size().to_logical::<f64>(e));
            x + 80.0 >= p.x && x + 80.0 <= p.x + t.width && y + 16.0 >= p.y && y + 16.0 <= p.y + t.height
        })
    };
    let icone = |cote: u32| Icon::from_resource(1, Some(PhysicalSize::new(cote, cote))).ok();
    let mut wb = WindowBuilder::new()
        .with_title("Netflox")
        .with_inner_size(LogicalSize::new(nb("width").unwrap_or(1400.0), nb("height").unwrap_or(860.0)))
        .with_min_inner_size(LogicalSize::new(720.0, 480.0))
        .with_theme(Some(Theme::Dark))
        .with_background_color((8, 8, 12, 255))
        .with_window_icon(icone(32))
        .with_taskbar_icon(icone(256))
        // tout de suite, sur son fond sombre: plus rien a l'ecran pendant tout le demarrage
        .with_maximized(maximise && !essai)
        // en essai: creee cachee, montree une fois hors de l'ecran (plus bas)
        .with_visible(!essai);
    if essai {
        // les essais tournent pendant qu'on travaille: sans prendre le clavier
        // ni s'afficher dans la barre des taches
        wb = wb.with_focused(false).with_skip_taskbar(true);
    } else if let (Some(x), Some(y)) = (nb("x"), nb("y")) {
        if sur_un_ecran(x, y) {
            wb = wb.with_position(LogicalPosition::new(x, y));
        }
    }
    let window: Window = match wb.build(&event_loop) {
        Ok(w) => w,
        Err(e) => {
            journal::ecrire(&format!("Fenetre impossible : {e}"));
            return;
        }
    };
    if essai {
        // tao remplace une position de depart hors des ecrans par celle de
        // Windows (sur l'ecran); SetWindowPos, lui, la garde. Montree ensuite
        // seulement: WebView2 ne dessine pas dans une fenetre cachee.
        window.set_outer_position(PhysicalPosition::new(-32000, -32000));
        window.set_visible(true);
    }
    // la fenetre et son processus: une seconde instance verifie que c'est bien la sienne
    let _ = fs::write(donnees.join("fenetre.hwnd"), format!("{} {}", window.hwnd(), std::process::id()));

    /* ----------------------------------------------------------- la page -- */
    let jeton = jeton_du_lancement();
    let partage = Arc::new(Partage {
        jeton: jeton.clone(),
        compte: compte.clone(),
        reprise: Mutex::new(a_importer),
        proxy: Mutex::new(proxy.clone()),
        app: app.clone(),
    });
    let mut contexte = WebContext::new(Some(donnees.join("WebView2")));
    // RTX Video Super Resolution: Chromium a le code, il faut le lui demander.
    // Le reste: ce que wry passe d'habitude, et l'episode suivant qui demarre seul.
    // SmartScreen reste allume: la page n'en a pas besoin coupe
    let mut arguments = format!(
        "--enable-features=NvidiaVpSuperResolution --disable-features=msWebOOUI,msPdfOOUI{} \
         --autoplay-policy=no-user-gesture-required",
        if essai { ",CalculateNativeWinOcclusion" } else { "" }
    );
    /* Les essais donnent leur bibliotheque par le stockage prive de la page
       (OPFS), que WebView2 ne laisse aux pages file:// qu'avec cette option.
       La page n'en a pas besoin (en file:// elle ne lit rien par requete):
       hors essai, elle ne l'a pas. */
    if essai {
        arguments.push_str(" --allow-file-access-from-files");
    }
    // une porte de pilotage a distance: seulement pour les essais, jamais
    // depuis un raccourci modifie
    for a in argv.iter().filter(|a| {
        essai && a.strip_prefix("--remote-debugging-port=").is_some_and(|p| !p.is_empty() && p.bytes().all(|o| o.is_ascii_digit()))
    }) {
        arguments.push(' ');
        arguments.push_str(a);
    }

    let page_index = normaliser(&racine.join("index.html"));
    let accueil = url_fichier(&page_index);
    let racine_fen = racine.clone();
    let (page_nav, page_msg, page_perm) = (page_index.clone(), page_index.clone(), page_index.clone());
    let (p1, p2, p3, p4) = (proxy.clone(), proxy.clone(), proxy.clone(), partage.clone());
    let avant_la_page = AVANT_LA_PAGE
        .replace("__PAGE__", &Value::from(format!("/{}", page_index.to_string_lossy().replace('\\', "/")).to_lowercase()).to_string())
        .replace("__JETON__", &Value::from(jeton.clone()).to_string())
        .replace("__VERSION__", &Value::from(env!("CARGO_PKG_VERSION")).to_string());
    let webview = WebViewBuilder::new_with_web_context(&mut contexte)
        .with_url(&accueil)
        .with_background_color((8, 8, 12, 255))
        .with_devtools(true)
        .with_initialization_script_for_main_only(avant_la_page, true)
        .with_custom_protocol("netflox".into(), move |_, req| servir(&p4, &req))
        /* La fenetre ne montre que la page du projet (et ce qu'elle fabrique:
           blob:, about:blank). Un lien vers le web part dans le navigateur.
           Le reste (un autre fichier du disque, un partage reseau, un
           protocole d'application): rien. */
        .with_navigation_handler(move |url| {
            if est_web(&url) {
                ouvrir_dehors(&url);
                return false;
            }
            let u = url.to_ascii_lowercase();
            page_du_projet(&url, &page_nav) || u.starts_with("blob:file:") || u == "about:blank"
        })
        /* Jamais de fenetre surgissante: elle echapperait a tous ces
           garde-fous. Un document de la bibliotheque part dans son programme
           (Windows choisit), un lien vers le web dans le navigateur. */
        .with_new_window_req_handler(move |url, _| {
            if est_web(&url) {
                ouvrir_dehors(&url);
            } else if sous_la_racine(&url, &racine_fen) {
                if let Some(p) = chemin_local(&url) {
                    if !ouvrir_a_part(&p) {
                        journal::ecrire(&format!("Fenetre refusee : {url}"));
                    }
                }
            } else {
                journal::ecrire(&format!("Fenetre refusee : {url}"));
            }
            NewWindowResponse::Deny
        })
        .with_on_page_load_handler(move |ev, url| {
            if matches!(ev, PageLoadEvent::Finished) {
                let _ = p2.send_event(Evt::PageChargee(url));
            }
        })
        .with_document_title_changed_handler(move |t| {
            let _ = p3.send_event(Evt::Titre(t));
        })
        /* Une app locale: la page recoit ce qu'elle utilise — le dossier en
           lecture-ecriture, la lecture automatique — et rien d'autre: ni
           camera, ni micro, ni position. Un refus est note, pour qu'un besoin
           nouveau se voie. Plein ecran, presse-papier en ecriture et ecran
           allume ne demandent rien a WebView2. */
        .with_permission_handler(|genre| match genre {
            PermissionKind::Autoplay => PermissionResponse::Allow,
            // le dossier: decide plus bas, la ou WebView2 donne l'adresse de la page
            PermissionKind::FileSystemAccess => PermissionResponse::Default,
            autre => {
                journal::ecrire(&format!("Permission refusee : {autre:?}"));
                PermissionResponse::Deny
            }
        })
        .with_additional_browser_args(arguments)
        .with_browser_accelerator_keys(false)
        .with_theme(wry::Theme::Dark)
        // Ctrl + molette, Ctrl +/- : le zoom de la page, comme dans le navigateur
        // (le lecteur de scans garde Ctrl + molette pour son propre zoom)
        .with_hotkeys_zoom(true)
        .build(&window);
    let webview = match webview {
        Ok(w) => w,
        Err(e) => {
            journal::ecrire(&format!("WebView2 n'a pas demarre : {e}"));
            moteur_absent(&e.to_string());
            return;
        }
    };

    let coeur = webview.webview();
    unsafe {
        if let Ok(reglages) = coeur.Settings() {
            let _ = reglages.SetIsStatusBarEnabled(false);
        }
        /* Les messages de la page (compte a sauver, F11, F12, fin de la
           fermeture): directement par WebView2. Celui de wry passe l'adresse
           de la page dans un format qui refuse file:///, et les perd. */
        let mut jeton = Default::default();
        let _ = coeur.add_WebMessageReceived(
            &WebMessageReceivedEventHandler::create(Box::new(move |_, args| {
                let Some(args) = args else { return Ok(()) };
                let mut source = PWSTR::null();
                args.Source(&mut source)?;
                let mut texte = PWSTR::null();
                if args.TryGetWebMessageAsString(&mut texte).is_ok() {
                    let texte = take_pwstr(texte);
                    // seulement la page du projet, et pas plus de 8 Mo (un compte entier en fait ~300 Ko)
                    if page_du_projet(&take_pwstr(source), &page_msg) && texte.len() <= 8 * 1024 * 1024 {
                        let _ = p1.send_event(Evt::Message(texte));
                    }
                }
                Ok(())
            })),
            &mut jeton,
        );
        /* Le clic droit: le menu de WebView2, reduit a ce qui sert dans une
           app (couper, copier, coller, copier une image ou un lien). Ses
           entrees de navigateur (precedent, actualiser, imprimer, inspecter...)
           n'y ont pas leur place: elles ont leurs touches. La ou il ne reste
           rien, pas de menu. La page garde ses propres clics droits (un
           episode, les scans): ceux-la n'arrivent jamais ici. */
        if let Ok(coeur11) = coeur.cast::<ICoreWebView2_11>() {
            let trace = essai.then(|| donnees.join("menu.txt"));
            let _ = coeur11.add_ContextMenuRequested(
                &ContextMenuRequestedEventHandler::create(Box::new(move |_, args| {
                    let Some(args) = args else { return Ok(()) };
                    let gardees = reduire_menu(&args)?;
                    if let Some(f) = &trace {
                        /* En essai, le menu n'est jamais montre: hors de l'ecran,
                           Windows le ramenerait sur celui de l'utilisateur. */
                        let mut ligne = gardees.join(",");
                        ligne.push('\n');
                        let _ = fs::OpenOptions::new().create(true).append(true).open(f)
                            .and_then(|mut f| std::io::Write::write_all(&mut f, ligne.as_bytes()));
                        args.SetHandled(true)?;
                    } else if gardees.is_empty() {
                        args.SetHandled(true)?;
                    }
                    Ok(())
                })),
                &mut jeton,
            );
        }
        /* Le dossier en lecture-ecriture, sans question: seulement pour la page
           du projet (rouvrir videos/ sans clic). Une autre page — un document
           ouvert dans un cadre — ne l'obtient pas. */
        let trace_perm = essai.then(|| donnees.join("permissions.txt"));
        let _ = coeur.add_PermissionRequested(
            &PermissionRequestedEventHandler::create(Box::new(move |_, args| {
                let Some(args) = args else { return Ok(()) };
                let mut genre = COREWEBVIEW2_PERMISSION_KIND::default();
                args.PermissionKind(&mut genre)?;
                if genre != COREWEBVIEW2_PERMISSION_KIND_FILE_READ_WRITE {
                    return Ok(());
                }
                let mut uri = PWSTR::null();
                args.Uri(&mut uri)?;
                let uri = take_pwstr(uri);
                let ok = page_du_projet(&uri, &page_perm);
                if let Some(f) = &trace_perm {
                    let _ = fs::OpenOptions::new().create(true).append(true).open(f)
                        .and_then(|mut f| std::io::Write::write_all(&mut f, format!("{uri} {ok}\n").as_bytes()));
                }
                args.SetState(if ok { COREWEBVIEW2_PERMISSION_STATE_ALLOW } else { COREWEBVIEW2_PERMISSION_STATE_DENY })?;
                Ok(())
            })),
            &mut jeton,
        );
        let (accueil_crash, proxy_crash) = (accueil.clone(), proxy.clone());
        let _ = coeur.add_ProcessFailed(
            &ProcessFailedEventHandler::create(Box::new(move |vue, args| {
                let Some(args) = args else { return Ok(()) };
                let mut genre = COREWEBVIEW2_PROCESS_FAILED_KIND::default();
                args.ProcessFailedKind(&mut genre)?;
                journal::ecrire(&format!("Moteur de la page en panne ({})", genre.0));
                if genre == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED {
                    let _ = proxy_crash.send_event(Evt::MoteurArrete);
                } else if let Some(vue) = vue {
                    // la page repart: le dossier se rouvre tout seul
                    let _ = vue.Navigate(&HSTRING::from(accueil_crash.as_str()));
                }
                Ok(())
            })),
            &mut jeton,
        );
        // une video en plein ecran: la fenetre aussi, comme dans le navigateur
        let proxy_plein = proxy.clone();
        let _ = coeur.add_ContainsFullScreenElementChanged(
            &ContainsFullScreenElementChangedEventHandler::create(Box::new(move |vue, _| {
                if let Some(vue) = vue {
                    let mut plein = windows::core::BOOL::default();
                    vue.ContainsFullScreenElement(&mut plein)?;
                    let _ = proxy_plein.send_event(Evt::PleinEcranPage(plein.as_bool()));
                }
                Ok(())
            })),
            &mut jeton,
        );
    }

    /* -------------------------------------------------------------- vie -- */
    let mut montree = essai;
    let mut premiere_page = true;
    let mut relance: Option<PathBuf> = None;
    let mut fermeture = false;
    let mut plein_f11 = false;
    let mut normale: Option<(f64, f64, f64, f64)> = None;
    let ecrire_fin = ecrire.clone();
    let ecrire_detruit = ecrire.clone();

    let quitter = move |control_flow: &mut ControlFlow| {
        // les dernieres ecritures du compte d'abord
        let (fait, attendre) = mpsc::channel();
        if ecrire_fin.send(Ecriture::Fin(fait)).is_ok() {
            let _ = attendre.recv_timeout(Duration::from_secs(5));
        }
        *control_flow = ControlFlow::Exit;
    };

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;
        let _ = &contexte;
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                if fermeture {
                    return;
                }
                fermeture = true;
                // retenir la fenetre: taille et place, ou agrandie
                if window.fullscreen().is_none() && !essai {
                    let mut f = etat.v.get("fenetre").and_then(Value::as_object).cloned().unwrap_or_default();
                    let agrandie = window.is_maximized();
                    if !agrandie && !window.is_minimized() {
                        let e = window.scale_factor();
                        let pos = window.outer_position().map(|p| p.to_logical::<f64>(e));
                        let taille = window.inner_size().to_logical::<f64>(e);
                        if let Ok(pos) = pos {
                            normale = Some((pos.x, pos.y, taille.width, taille.height));
                        }
                    }
                    if let Some((x, y, l, h)) = normale {
                        f.insert("x".into(), json!(x.round()));
                        f.insert("y".into(), json!(y.round()));
                        f.insert("width".into(), json!(l.round()));
                        f.insert("height".into(), json!(h.round()));
                    }
                    f.insert("maximise".into(), Value::from(agrandie));
                    etat.v.insert("fenetre".into(), Value::Object(f));
                    etat.ecrire();
                }
                // la fenetre part tout de suite; la page finit d'ecrire derriere
                window.set_visible(false);
                let _ = webview.evaluate_script(VIDER_PUIS_FERMER);
                let p = proxy.clone();
                thread::spawn(move || {
                    thread::sleep(Duration::from_millis(3000));
                    let _ = p.send_event(Evt::FermerMaintenant);
                });
            }
            Event::WindowEvent { event: WindowEvent::Moved(_) | WindowEvent::Resized(_), .. } => {
                // la taille « normale », pour la rendre apres une fenetre agrandie
                if montree && !window.is_maximized() && !window.is_minimized() && window.fullscreen().is_none() {
                    let e = window.scale_factor();
                    if let Ok(pos) = window.outer_position() {
                        let pos = pos.to_logical::<f64>(e);
                        let taille = window.inner_size().to_logical::<f64>(e);
                        normale = Some((pos.x, pos.y, taille.width, taille.height));
                    }
                }
            }
            Event::UserEvent(Evt::PageChargee(url)) => {
                if !montree {
                    montree = true;
                    if essai {
                        // deja montree hors de l'ecran; le clavier reste a qui travaille
                    } else {
                        if maximise {
                            window.set_maximized(true);
                        }
                        window.set_visible(true);
                        window.set_focus();
                        let _ = webview.focus();
                    }
                }
                if premiere_page {
                    premiere_page = false;
                    // relancee par une mise a jour: la page le dit
                    let avant = etat.v.get("maj").and_then(|m| m.get("avant")).and_then(Value::as_str).map(str::to_string);
                    if let Some(avant) = avant {
                        if avant != version {
                            dire(&webview, &json!({ "quoi": "maj", "etat": "faite", "version": version, "avant": avant }));
                        }
                        if let Some(m) = etat.v.get_mut("maj").and_then(Value::as_object_mut) {
                            m.shift_remove("avant");
                        }
                        etat.ecrire();
                    }
                    // la verification du jour, un peu apres le demarrage (jamais en essai)
                    let m = app.maj.lock().unwrap();
                    if !essai && m.auto && maj_due(m.verifie_le) {
                        drop(m);
                        chercher_maj(&app, &proxy, Duration::from_secs(8), false);
                    }
                }
                // F5 sur #/une-serie aussi
                let page = url.split('#').next().unwrap_or("").to_ascii_lowercase();
                if page.starts_with("file:") && page.ends_with("/index.html") {
                    rouvrir_dossier(&webview, &proxy, 0);
                }
            }
            Event::UserEvent(Evt::Rouvrir(k)) => rouvrir_dossier(&webview, &proxy, k),
            Event::UserEvent(Evt::Titre(t)) => window.set_title(if t.trim().is_empty() { "Netflox" } else { &t }),
            Event::UserEvent(Evt::PleinEcranPage(plein)) => {
                if plein {
                    window.set_fullscreen(Some(Fullscreen::Borderless(None)));
                } else if !plein_f11 {
                    window.set_fullscreen(None);
                }
            }
            Event::UserEvent(Evt::Message(m)) => {
                let Ok(m) = serde_json::from_str::<Value>(&m) else { return };
                match m.get("t").and_then(Value::as_str) {
                    Some("sauver") => {
                        if let Some(d) = m.get("donnees").and_then(Value::as_object) {
                            if compte.a_un_fichier() {
                                let _ = ecrire.send(Ecriture::Donnees(d.clone()));
                            }
                        }
                    }
                    Some("vide") if fermeture => quitter(control_flow),
                    Some("plein-ecran") => {
                        plein_f11 = window.fullscreen().is_none();
                        window.set_fullscreen(if plein_f11 { Some(Fullscreen::Borderless(None)) } else { None });
                    }
                    Some("quitter-plein-ecran") if plein_f11 => {
                        plein_f11 = false;
                        window.set_fullscreen(None);
                    }
                    Some("outils") => {
                        if webview.is_devtools_open() {
                            webview.close_devtools();
                        } else {
                            webview.open_devtools();
                        }
                    }
                    Some("app") if !fermeture => agir(&m, &app, &proxy, &mut etat),
                    _ => {}
                }
            }
            Event::UserEvent(Evt::AppDit(v)) => dire(&webview, &v),
            Event::UserEvent(Evt::MajVerifiee(quand)) => {
                let mut m = etat.v.get("maj").and_then(Value::as_object).cloned().unwrap_or_default();
                m.insert("verifie_le".into(), Value::from(quand));
                etat.v.insert("maj".into(), Value::Object(m));
                etat.ecrire();
            }
            Event::UserEvent(Evt::Relancer(nouvel)) => {
                // la page finit d'ecrire, la fenetre se ferme, la nouvelle version demarre (LoopDestroyed)
                let mut m = etat.v.get("maj").and_then(Value::as_object).cloned().unwrap_or_default();
                m.insert("avant".into(), Value::from(version.clone()));
                etat.v.insert("maj".into(), Value::Object(m));
                etat.ecrire();
                relance = Some(nouvel);
                unsafe {
                    let _ = PostMessageW(Some(HWND(window.hwnd() as *mut _)), WM_CLOSE, WPARAM(0), LPARAM(0));
                }
            }
            Event::UserEvent(Evt::ImportFait(de, n)) => {
                etat.v.insert("reprise".into(), json!({ "de": de, "cles": n, "le": iso_maintenant() }));
                etat.ecrire();
            }
            Event::UserEvent(Evt::FermerMaintenant) => quitter(control_flow),
            Event::UserEvent(Evt::MoteurArrete) => {
                window.set_visible(false);
                rfd::MessageDialog::new()
                    .set_level(rfd::MessageLevel::Error)
                    .set_title("Netflox")
                    .set_description("Le moteur de la page (WebView2) s'est arrêté. Relance Netflox : ta progression déjà écrite ne bouge pas.")
                    .show();
                quitter(control_flow);
            }
            // arret ou redemarrage de Windows: au moins les ecritures du compte en cours
            Event::LoopDestroyed => {
                let (fait, attendre) = mpsc::channel();
                if ecrire_detruit.send(Ecriture::Fin(fait)).is_ok() {
                    let _ = attendre.recv_timeout(Duration::from_secs(3));
                }
                // apres une mise a jour: la nouvelle version, avec les memes options
                // (sauf la version d'essai: la nouvelle dit la sienne)
                if let Some(exe) = relance.take() {
                    let options: Vec<&String> =
                        argv.iter().skip(1).filter(|a| *a != "--apres-maj" && !a.starts_with("--essai-version=")).collect();
                    match std::process::Command::new(&exe).args(options).arg("--apres-maj").spawn() {
                        Ok(_) => journal::ecrire("Relance apres la mise a jour"),
                        Err(e) => journal::ecrire(&format!("Relance impossible : {e}")),
                    }
                }
            }
            _ => {}
        }
    });
}

/* ------------------------------------------------- ce que la page demande -- */

/// L'evenement « netflox-app » de la page, avec ce detail.
fn dire(webview: &WebView, v: &Value) {
    let _ = webview.evaluate_script(&format!("window.dispatchEvent(new CustomEvent('netflox-app', {{ detail: {v} }}))"));
}

fn secondes_maintenant() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn maj_due(verifie_le: u64) -> bool {
    secondes_maintenant().saturating_sub(verifie_le) >= maj::INTERVALLE
}

/// Demande a GitHub (en fond) s'il y a plus recent; la page recoit la reponse.
/// a_la_demande: la page attend une reponse meme quand il n'y a rien.
fn chercher_maj(app: &Arc<appli::Appli>, proxy: &EventLoopProxy<Evt>, apres: Duration, a_la_demande: bool) {
    {
        let mut m = app.maj.lock().unwrap();
        if m.en_cours.is_some() {
            return;
        }
        m.en_cours = Some("cherche");
        m.erreur = None;
    }
    let (app, proxy) = (app.clone(), proxy.clone());
    thread::spawn(move || {
        thread::sleep(apres);
        let r = maj::chercher(&app.version, &env::temp_dir(), app.essai_maj.as_deref());
        let quand = secondes_maintenant();
        let mut m = app.maj.lock().unwrap();
        m.en_cours = None;
        m.verifie_le = quand;
        let dit = match &r {
            Ok(Some(o)) => {
                journal::ecrire(&format!("Mise a jour disponible : {}", o.version));
                m.offre = Some(o.clone());
                Some(json!({ "quoi": "maj", "etat": "offre", "offre": o.pour_la_page() }))
            }
            Ok(None) => {
                m.offre = None;
                a_la_demande.then(|| json!({ "quoi": "maj", "etat": "a-jour" }))
            }
            Err(e) => {
                journal::ecrire(&format!("Mises a jour : {e}"));
                m.erreur = Some(e.clone());
                a_la_demande.then(|| json!({ "quoi": "maj", "etat": "erreur", "erreur": e }))
            }
        };
        drop(m);
        let _ = proxy.send_event(Evt::MajVerifiee(quand));
        if let Some(v) = dit {
            let _ = proxy.send_event(Evt::AppDit(v));
        }
    });
}

/// La date du jour, AAAAMMJJ (l'entree de Windows la garde ainsi).
fn date_du_jour() -> String {
    iso_maintenant()[..10].replace('-', "")
}

/// Un message { t: 'app', quoi, ... } de la page.
fn agir(m: &Value, app: &Arc<appli::Appli>, proxy: &EventLoopProxy<Evt>, etat: &mut Etat) {
    let quoi = m.get("quoi").and_then(Value::as_str).unwrap_or("");
    let (app2, proxy2) = (app.clone(), proxy.clone());
    let dire_plus_tard = move |v: Value| {
        let _ = proxy2.send_event(Evt::AppDit(v));
    };
    match quoi {
        "maj-chercher" => chercher_maj(app, proxy, Duration::ZERO, true),
        "maj-auto" => {
            let on = m.get("on").and_then(Value::as_bool).unwrap_or(true);
            app.maj.lock().unwrap().auto = on;
            let mut r = etat.v.get("maj").and_then(Value::as_object).cloned().unwrap_or_default();
            r.insert("auto".into(), Value::from(on));
            etat.v.insert("maj".into(), Value::Object(r));
            etat.ecrire();
        }
        "maj-installer" => {
            let offre = {
                let mut e = app.maj.lock().unwrap();
                if e.en_cours.is_some() {
                    return;
                }
                let o = e.offre.clone();
                if o.is_some() {
                    e.en_cours = Some("installe");
                }
                o
            };
            let Some(offre) = offre else {
                return dire_plus_tard(json!({ "quoi": "maj", "etat": "erreur", "erreur": "aucune mise à jour à installer" }));
            };
            let proxy = proxy.clone();
            thread::spawn(move || {
                let r = maj::installer(&offre, &app2.exe);
                app2.maj.lock().unwrap().en_cours = None;
                match r {
                    Ok(exe) => {
                        journal::ecrire(&format!("Mise a jour {} posee", offre.version));
                        let _ = proxy.send_event(Evt::AppDit(json!({ "quoi": "maj", "etat": "relance", "version": offre.version })));
                        let _ = proxy.send_event(Evt::Relancer(exe));
                    }
                    Err(e) => {
                        journal::ecrire(&format!("Mise a jour ratee : {e}"));
                        // l'offre ne vaut plus: « Verifier » relira la release (corrigee, peut-etre)
                        let mut m = app2.maj.lock().unwrap();
                        m.erreur = Some(e.clone());
                        m.offre = None;
                        drop(m);
                        let _ = proxy.send_event(Evt::AppDit(json!({ "quoi": "maj", "etat": "erreur", "erreur": e })));
                    }
                }
            });
        }
        "partage-lancer" => {
            let mode = m.get("mode").and_then(Value::as_str).unwrap_or("").to_string();
            let code = m.get("code").and_then(Value::as_str).map(str::trim).filter(|c| !c.is_empty()).map(str::to_string);
            thread::spawn(move || {
                let r = app2.partage.lancer(&mode, code.as_deref(), std::process::id());
                dire_plus_tard(json!({ "quoi": "partage", "ok": r.is_ok(), "erreur": r.err() }));
            });
        }
        "partage-arreter" => {
            let r = app.partage.arreter();
            dire_plus_tard(json!({ "quoi": "partage", "ok": r.is_ok(), "erreur": r.err(), "arret": true }));
        }
        "installer" => {
            let (version, date) = (app.version.clone(), date_du_jour());
            thread::spawn(move || {
                let r = appli::installer(&app2.exe, &version, &date, app2.essai);
                if let Err(e) = &r {
                    journal::ecrire(&format!("Installation ratee : {e}"));
                }
                dire_plus_tard(json!({ "quoi": "installation", "ok": r.is_ok(), "erreur": r.as_ref().err(),
                                       "exe": r.ok().map(|p| p.display().to_string()) }));
            });
        }
        _ => {}
    }
}

/// « Desinstaller » dans les Parametres de Windows. Les donnees restent.
fn desinstaller(donnees: &Path, argv: &[String], essai: bool) {
    let muet = essai || argv.iter().any(|a| a == "--silencieux");
    let dialogue = |niveau, texte: &str| {
        rfd::MessageDialog::new().set_level(niveau).set_title("Netflox").set_description(texte).show();
    };
    if !verrou(donnees) {
        if !muet {
            dialogue(rfd::MessageLevel::Info, "Netflox est ouvert : ferme-le, puis relance la désinstallation.");
        }
        return;
    }
    if !muet {
        let oui = rfd::MessageDialog::new()
            .set_level(rfd::MessageLevel::Info)
            .set_title("Netflox")
            .set_description(format!(
                "Désinstaller Netflox de ce PC ?

Le raccourci du menu Démarrer et l'app partent. Ta bibliothèque, ta progression                  et tes réglages restent ({}) : une réinstallation les retrouve.",
                donnees.display()
            ))
            .set_buttons(rfd::MessageButtons::YesNo)
            .show();
        if oui != rfd::MessageDialogResult::Yes {
            return;
        }
    }
    journal::ouvrir(donnees);
    let exe = env::current_exe().unwrap_or_default();
    match appli::desinstaller(&exe, essai) {
        Ok(()) if !muet => dialogue(rfd::MessageLevel::Info, "Netflox est désinstallé."),
        Err(e) if !muet => dialogue(rfd::MessageLevel::Error, &format!("La désinstallation n'a pas abouti : {e}")),
        _ => {}
    }
}

/// WebView2 absent ou qui ne demarre pas: on le dit, avec ou le trouver.
fn moteur_absent(erreur: &str) {
    let ouvrir = rfd::MessageDialog::new()
        .set_level(rfd::MessageLevel::Error)
        .set_title("Netflox")
        .set_description(format!(
            "Le moteur WebView2 de Windows n'a pas pu démarrer.\n\n{erreur}\n\nIl s'installe depuis le site de Microsoft \
             (« WebView2 Runtime », version Evergreen). Ouvrir la page de téléchargement ?"
        ))
        .set_buttons(rfd::MessageButtons::YesNo)
        .show();
    if ouvrir == rfd::MessageDialogResult::Yes {
        ouvrir_dehors("https://developer.microsoft.com/microsoft-edge/webview2/");
    }
}

/* Le dossier deja choisi: la page le retrouve, mais Chromium redemande la
   permission a chaque session et attend un clic sur « Rouvrir ». Ce clic,
   l'app le fait — avec le geste utilisateur qu'il faut a la permission, que
   seul le protocole des outils de developpement sait donner. */
fn rouvrir_dossier(webview: &WebView, proxy: &EventLoopProxy<Evt>, k: u32) {
    if k >= 40 {
        return;
    }
    let parametres = json!({ "expression": CLIC_ROUVRIR, "userGesture": true, "returnByValue": true }).to_string();
    let proxy = proxy.clone();
    let fini = CallDevToolsProtocolMethodCompletedHandler::create(Box::new(move |res, reponse: String| {
        let etat = serde_json::from_str::<Value>(&reponse)
            .ok()
            .and_then(|v| v.pointer("/result/value").and_then(Value::as_str).map(str::to_string));
        if res.is_ok() && etat.as_deref() == Some("attente") {
            thread::spawn(move || {
                thread::sleep(Duration::from_millis(150));
                let _ = proxy.send_event(Evt::Rouvrir(k + 1));
            });
        }
        Ok(())
    }));
    unsafe {
        let _ = webview.webview().CallDevToolsProtocolMethod(w!("Runtime.evaluate"), &HSTRING::from(parametres), &fini);
    }
}
