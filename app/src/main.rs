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
 *    comptes/<id>.json que le serveur de partage, avec les memes regles.
 *
 * Options, surtout pour les essais:
 *   --racine <dossier>    le dossier qui contient index.html (sinon: trouve tout seul)
 *   --donnees <dossier>   ou l'app range ses donnees (sinon: %APPDATA%/Netflox)
 *   --sans-import         ne rien reprendre d'ailleurs
 *   --compte <pseudo>     un autre compte que celui de l'hote
 *   --essai               fenetre hors de l'ecran, sans prendre la main (tests)
 *   --remote-debugging-port=<port>   pour piloter la page (tests)
 */
#![windows_subsystem = "windows"]

mod compte;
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
use tao::dpi::{LogicalPosition, LogicalSize, PhysicalSize};
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy};
use tao::platform::windows::{IconExtWindows, WindowBuilderExtWindows, WindowExtWindows};
use tao::window::{Fullscreen, Icon, Theme, Window, WindowBuilder};
use webview2_com::Microsoft::Web::WebView2::Win32::{
    ICoreWebView2ContextMenuRequestedEventArgs, ICoreWebView2_11, COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND,
    COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR,
};
use webview2_com::{
    take_pwstr, CallDevToolsProtocolMethodCompletedHandler, ContainsFullScreenElementChangedEventHandler,
    ContextMenuRequestedEventHandler, WebMessageReceivedEventHandler,
};
use windows::core::{w, Interface, HSTRING, PCWSTR, PWSTR};
use windows::Win32::Foundation::{GetLastError, ERROR_ALREADY_EXISTS, HWND};
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::Shell::ShellExecuteW;
use windows::Win32::UI::WindowsAndMessaging::{IsIconic, IsWindow, SetForegroundWindow, ShowWindow, SW_RESTORE, SW_SHOWNORMAL};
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
            fs::write(&tmp, serde_json::to_string_pretty(&self.v).unwrap_or_default())?;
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
    "copyImage", "copyLinkLocation",
];
unsafe fn reduire_menu(args: &ICoreWebView2ContextMenuRequestedEventArgs) -> windows::core::Result<Vec<String>> {
    let items = args.MenuItems()?;
    let mut n = 0u32;
    items.Count(&mut n)?;
    for i in (0..n).rev() {
        let item = items.GetValueAtIndex(i)?;
        let mut nom = PWSTR::null();
        item.Name(&mut nom)?;
        let mut genre = COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND::default();
        item.Kind(&mut genre)?;
        if genre != COREWEBVIEW2_CONTEXT_MENU_ITEM_KIND_SEPARATOR && !MENU_GARDE.contains(&take_pwstr(nom).as_str()) {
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
fn sous_la_racine(url: &str, racine: &Path) -> bool {
    let Some(reste) = url.get(..8).filter(|d| d.eq_ignore_ascii_case("file:///")).map(|_| &url[8..]) else {
        return false;
    };
    let sans = reste.split(['#', '?']).next().unwrap_or("");
    let p = normaliser(Path::new(&decoder_pourcent(sans).replace('/', "\\")));
    let r = racine.to_string_lossy().to_lowercase();
    let r = r.trim_end_matches('\\');
    let p = p.to_string_lossy().to_lowercase();
    p.len() > r.len() + 1 && p.starts_with(r) && p.as_bytes()[r.len()] == b'\\'
}

/// Un lien vers le web (IMDb...) part dans le navigateur.
fn ouvrir_dehors(url: &str) {
    unsafe {
        ShellExecuteW(None, w!("open"), &HSTRING::from(url), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL);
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
  var APP = 'http://netflox.localhost/';
  function demander(chemin) {
    var x = new XMLHttpRequest();
    x.open('GET', APP + chemin, false);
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
  Object.defineProperty(window, 'netfloxApp', { value: Object.freeze({ compte: compte }), enumerable: false });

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
    if (k === 'F11') { e.preventDefault(); envoyer({ t: 'plein-ecran' }); }
    else if (k === 'F5' || (e.ctrlKey && bas === 'r')) {
      e.preventDefault();
      if (!recharge) { recharge = true; vider().then(function () { location.reload(); }); }
    }
    else if (k === 'F12' || (e.ctrlKey && e.shiftKey && bas === 'i')) { e.preventDefault(); envoyer({ t: 'outils' }); }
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
}

enum Ecriture {
    Donnees(Objet),
    Fin(mpsc::Sender<()>),
}

/// Ce que lit la page pendant qu'elle se charge (requetes synchrones).
struct Partage {
    compte: Arc<Compte>,
    reprise: Mutex<Option<reprise::Reprise>>,
    proxy: Mutex<EventLoopProxy<Evt>>,
}

fn reponse(corps: String) -> Response<Cow<'static, [u8]>> {
    Response::builder()
        .header("Content-Type", "application/json; charset=utf-8")
        .header("Access-Control-Allow-Origin", "*")
        .header("Cache-Control", "no-store")
        .body(Cow::Owned(corps.into_bytes()))
        .unwrap()
}

fn servir(p: &Partage, req: &Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
    let chemin = req.uri().path().trim_start_matches('/');
    let requete = req.uri().query().unwrap_or("");
    let param = |nom: &str| {
        requete.split('&').find_map(|kv| kv.strip_prefix(nom).and_then(|r| r.strip_prefix('='))).unwrap_or("")
    };
    match chemin {
        "compte/lire" => reponse(p.compte.lire(param("siChange") == "1")),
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
        let _h = CreateMutexW(None, true, &nom);
        GetLastError() != ERROR_ALREADY_EXISTS
    }
}

fn ramener_l_autre(donnees: &Path, argv: &[String]) {
    if let Some(h) = fs::read_to_string(donnees.join("fenetre.hwnd")).ok().and_then(|s| s.trim().parse::<isize>().ok()) {
        let hwnd = HWND(h as *mut _);
        unsafe {
            if IsWindow(Some(hwnd)).as_bool() {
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
        None => PathBuf::from(env::var_os("APPDATA").unwrap_or_default()).join("Netflox"),
    };
    let _ = fs::create_dir_all(&donnees);
    if !verrou(&donnees) {
        return ramener_l_autre(&donnees, &argv);
    }
    let essai = argv.iter().any(|a| a == "--essai");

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
    let a_importer = reprise::preparer(etat.v.contains_key("reprise"), argv.iter().any(|a| a == "--sans-import"));

    let demande = option("--compte", &argv);
    let (fichier, retenir) = compte::trouver(&racine, demande.as_deref(), etat.texte("compte").as_deref());
    if let Some(pseudo) = retenir {
        etat.v.insert("compte".into(), Value::from(pseudo));
        etat.ecrire();
    }
    let compte = Arc::new(Compte::new(fichier));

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
    let icone = |cote: u32| Icon::from_resource(1, Some(PhysicalSize::new(cote, cote))).ok();
    let mut wb = WindowBuilder::new()
        .with_title("Netflox")
        .with_inner_size(LogicalSize::new(nb("width").unwrap_or(1400.0), nb("height").unwrap_or(860.0)))
        .with_min_inner_size(LogicalSize::new(720.0, 480.0))
        .with_theme(Some(Theme::Dark))
        .with_background_color((8, 8, 12, 255))
        .with_window_icon(icone(32))
        .with_taskbar_icon(icone(256))
        .with_visible(essai);
    if essai {
        // les essais tournent pendant qu'on travaille: hors de l'ecran, sans
        // prendre le clavier ni s'afficher dans la barre des taches
        wb = wb.with_position(LogicalPosition::new(-30000.0, -30000.0)).with_focused(false).with_skip_taskbar(true);
    } else if let (Some(x), Some(y)) = (nb("x"), nb("y")) {
        wb = wb.with_position(LogicalPosition::new(x, y));
    }
    let window: Window = wb.build(&event_loop).expect("fenetre");
    let _ = fs::write(donnees.join("fenetre.hwnd"), window.hwnd().to_string());

    /* ----------------------------------------------------------- la page -- */
    let partage = Arc::new(Partage {
        compte: compte.clone(),
        reprise: Mutex::new(a_importer),
        proxy: Mutex::new(proxy.clone()),
    });
    let mut contexte = WebContext::new(Some(donnees.join("WebView2")));
    // RTX Video Super Resolution: Chromium a le code, il faut le lui demander.
    // Le reste: ce que wry passe d'habitude, et l'episode suivant qui demarre seul.
    let mut arguments = format!(
        "--enable-features=NvidiaVpSuperResolution --disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection{} \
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
    for a in argv.iter().filter(|a| a.starts_with("--remote-debugging-port=")) {
        arguments.push(' ');
        arguments.push_str(a);
    }

    let accueil = url_fichier(&racine.join("index.html"));
    let racine_fen = racine.clone();
    let (p1, p2, p3, p4) = (proxy.clone(), proxy.clone(), proxy.clone(), partage.clone());
    let webview: WebView = WebViewBuilder::new_with_web_context(&mut contexte)
        .with_url(&accueil)
        .with_background_color((8, 8, 12, 255))
        .with_devtools(true)
        .with_initialization_script_for_main_only(AVANT_LA_PAGE, true)
        .with_custom_protocol("netflox".into(), move |_, req| servir(&p4, &req))
        .with_navigation_handler(move |url| {
            if est_web(&url) {
                ouvrir_dehors(&url);
                return false;
            }
            true
        })
        /* Un document de la bibliotheque (un fichier sous le dossier de
           Netflox, ou le blob que la page en a fait) s'ouvre dans sa fenetre.
           Un lien vers le web part dans le navigateur. Le reste: rien. */
        .with_new_window_req_handler(move |url, _| {
            if est_web(&url) {
                ouvrir_dehors(&url);
                NewWindowResponse::Deny
            } else if sous_la_racine(&url, &racine_fen) || url.to_ascii_lowercase().starts_with("blob:file:") {
                NewWindowResponse::Allow
            } else {
                NewWindowResponse::Deny
            }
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
            PermissionKind::FileSystemAccess | PermissionKind::Autoplay => PermissionResponse::Allow,
            autre => {
                eprintln!("Permission refusee : {autre:?}");
                PermissionResponse::Deny
            }
        })
        .with_additional_browser_args(arguments)
        .with_browser_accelerator_keys(false)
        .with_theme(wry::Theme::Dark)
        .build(&window)
        .expect("page");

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
                    // seulement la page du projet
                    if take_pwstr(source).to_ascii_lowercase().starts_with("file:") {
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
    let mut fermeture = false;
    let mut plein_f11 = false;
    let mut normale: Option<(f64, f64, f64, f64)> = None;
    let ecrire_fin = ecrire.clone();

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
                    if !agrandie {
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
                    if maximise {
                        window.set_maximized(true);
                    }
                    window.set_visible(true);
                    window.set_focus();
                    let _ = webview.focus();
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
                            if compte.fichier.is_some() {
                                let _ = ecrire.send(Ecriture::Donnees(d.clone()));
                            }
                        }
                    }
                    Some("vide") if fermeture => quitter(control_flow),
                    Some("plein-ecran") => {
                        plein_f11 = window.fullscreen().is_none();
                        window.set_fullscreen(if plein_f11 { Some(Fullscreen::Borderless(None)) } else { None });
                    }
                    Some("outils") => {
                        if webview.is_devtools_open() {
                            webview.close_devtools();
                        } else {
                            webview.open_devtools();
                        }
                    }
                    _ => {}
                }
            }
            Event::UserEvent(Evt::ImportFait(de, n)) => {
                etat.v.insert("reprise".into(), json!({ "de": de, "cles": n, "le": iso_maintenant() }));
                etat.ecrire();
            }
            Event::UserEvent(Evt::FermerMaintenant) => quitter(control_flow),
            _ => {}
        }
    });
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
