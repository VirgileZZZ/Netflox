"""L'app Netflox (app/, en Rust), sur une bibliotheque d'essai: python test/scripts/app_netflox.py -> test/app/
(--debug: app/target/debug/Netflox.exe au lieu de la version optimisee, app/target/release/)

Aucune fenetre a l'ecran (--essai: hors de l'ecran, sans prendre le clavier),
pas de selecteur de dossier, et jamais le vrai videos/: la bibliotheque
d'essai est copiee dans le stockage prive de la page (OPFS), qui a la meme
interface qu'un dossier ouvert. La page la prend pour son dossier, la lit et
y ecrit ses bibliotheque.json comme dans le vrai. (WebView2 n'ouvre ce
stockage aux pages file:// qu'avec --allow-file-access-from-files, que l'app
ne passe qu'en --essai: la page n'en a pas besoin, elle n'en a pas.)

Un vrai dossier du disque se donne par la fenetre de Windows, qu'un essai ne
peut pas ouvrir; ce qu'il faut pour le rouvrir sans clic est verifie piece a
piece: le clic de l'app porte un geste utilisateur, et l'app accorde la
permission que la page demande alors.

Ce qui est verifie:
  - l'app ouvre la page du projet, en file://, avec le drapeau RTX VSR;
  - le clic sur « Rouvrir » est fait par l'app, avec un vrai geste utilisateur;
  - le dossier memorise est rouvert sans clic au lancement suivant;
  - un episode se lit par son adresse file:// (RTX VSR ne prend pas un blob:),
    avec ses sous-titres;
  - fermer la fenetre en pleine lecture ecrit la position dans la fiche;
  - la reprise: l'ancienne app (Electron) passe avant Opera, sur des profils
    fabriques par un vrai Chrome;
  - le compte de l'hote (un faux « hote-test ») est celui de l'app: ce qu'il
    sait arrive dans la page, ce qu'on regarde y repart, ce que le telephone
    y pose en cours de route revient, et le serveur de partage le relit;
  - la fusion du compte en Rust donne la meme chose que partager.py.
"""
import ctypes, json, os, shutil, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(PROJET, "app")
EXE = os.path.join(APP, "target", "debug" if "--debug" in sys.argv else "release", "Netflox.exe")
# --exe=<chemin>: un autre exe (celui que cargo n'a pas pu poser, l'app etant ouverte)
EXE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--exe=")), EXE)
OUT = os.path.join(PROJET, "test", "app"); os.makedirs(OUT, exist_ok=True)
PORT = 9334
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""), flush=True)

if not os.path.exists(EXE):
    sys.exit("Pas d'exe: cd app, puis cargo build --release")

# ------------------------------------------------ bibliotheque d'essai ---
T = tempfile.mkdtemp(prefix="netflox-app-")
RACINE, DONNEES = os.path.join(T, "racine"), os.path.join(T, "donnees")
os.makedirs(RACINE)
for nom in ("index.html", "annoter-edits.html", "manifest.webmanifest", "sw.js"):
    shutil.copy(os.path.join(PROJET, nom), RACINE)
for nom in ("js", "css", "icones"):
    shutil.copytree(os.path.join(PROJET, nom), os.path.join(RACINE, nom))
# a cote de index.html, comme F:/SERIES/videos: la page y lit les videos par leur adresse
LIB = os.path.join(RACINE, "videos", "serie-test")
os.makedirs(os.path.join(LIB, "saison1", "sous-titres")); os.makedirs(os.path.join(LIB, "edits"))
def ff(*a): subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *a], check=True)
for n in (1, 2, 3):
    ff("-f", "lavfi", "-i", "testsrc=duration=30:size=640x360:rate=24", "-f", "lavfi", "-i", "sine=frequency=%d:duration=30" % (300 * n),
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", os.path.join(LIB, "saison1", "serie-test_%d.mp4" % n))
    open(os.path.join(LIB, "saison1", "sous-titres", "serie-test_%d.fr.vtt" % n), "w", encoding="utf-8").write(
        "WEBVTT\n\n00:00:01.000 --> 00:00:09.000\nBonjour episode %d\n" % n)
for n in (1, 2):
    ff("-f", "lavfi", "-i", "testsrc2=duration=5:size=360x640:rate=24", "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(LIB, "edits", "edit-%d.mp4" % n))
ff("-f", "lavfi", "-i", "color=c=purple:size=300x450", "-frames:v", "1", os.path.join(LIB, "serie-test.jpg"))

# ------------------------------------------- un faux compte de l'hote ---
# Comme partager.py le range: comptes/<sha256(pseudo)>.json, avec un mot de
# passe et des sessions que l'app ne doit jamais toucher.
sys.path.insert(0, os.path.join(PROJET, "outils"))
import partager
COMPTE = os.path.join(RACINE, "comptes", partager._id_compte("hote-test") + ".json")
os.makedirs(os.path.dirname(COMPTE))
maintenant = int(time.time() * 1000)
EP1, EP2, EP3 = ("pg.serie-test/saison1/serie-test_%d.mp4" % n for n in (1, 2, 3))
json.dump({"pseudo": "hote-test", "sel": "00ff", "hash": "empreinte-a-garder", "cree": 1, "maj": 1, "hote": True,
           "sessions": {"jeton-du-telephone": 123},
           "donnees": {EP3: {"t": 25, "d": 30, "done": False, "at": maintenant - 3600000}, "sublang": "fr"}},
          open(COMPTE, "w", encoding="utf-8"), indent=2)
json.dump({"pseudo": "Un pote", "sel": "00", "hash": "x", "donnees": {}, "sessions": {}},
          open(os.path.join(RACINE, "comptes", partager._id_compte("Un pote") + ".json"), "w", encoding="utf-8"))
def compte(): return json.load(open(COMPTE, encoding="utf-8"))

# ------------------------------- une fausse ancienne app, un faux Opera ---
# La reprise lit %APPDATA%/Netflox (l'ancienne app) et %APPDATA%/Opera
# Software/...: on les fait pointer sur des profils fabriques ici, par un
# vrai Chrome — le format est celui qu'ecrit Chromium, pas une imitation.
APPDATA = os.path.join(T, "appdata")
VIDE = os.path.join(T, "vide.html"); open(VIDE, "w").write("<!doctype html><title>x</title>")
def profil(cles, dest):
    udd = tempfile.mkdtemp(prefix="netflox-profil-", dir=T)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(udd, channel="chrome", headless=True)
        pg = ctx.new_page(); pg.goto("file:///" + VIDE.replace("\\", "/"))
        pg.evaluate("(c) => { for (const [k, v] of Object.entries(c)) localStorage.setItem(k, v); }", cles)
        pg.wait_for_timeout(1500)
        ctx.close()
    shutil.copytree(os.path.join(udd, "Default", "Local Storage", "leveldb"), dest)
profil({"ad2.vol": "0.42", "ad2.titres": '{"x":"é"}', "ad2.autre": "1", "autre.site": "rien"},
       os.path.join(APPDATA, "Opera Software", "Opera Stable", "Default", "Local Storage", "leveldb"))
profil({"ad2.vol": "0.77", "ad2.titres": '{"x":"ü ✓"}', "autre.site": "rien"},
       os.path.join(APPDATA, "Netflox", "Local Storage", "leveldb"))

env = dict(os.environ, APPDATA=APPDATA, LOCALAPPDATA=os.path.join(T, "localappdata"))
LANCES = []
def lancer():
    LANCES.append(subprocess.Popen([EXE, "--racine", RACINE, "--donnees", DONNEES, "--essai", "--remote-debugging-port=%d" % PORT],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    return LANCES[-1]
def page(p):
    for _ in range(160):
        try:
            b = p.chromium.connect_over_cdp("http://127.0.0.1:%d" % PORT)
            for c in b.contexts:
                for x in c.pages:
                    if x.url.endswith("index.html"):
                        return b, x
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError("la page ne vient pas")
def fenetre():
    """Le HWND de l'app (fenetre.hwnd: « hwnd pid »)."""
    return int(open(os.path.join(DONNEES, "fenetre.hwnd")).read().split()[0])
def rectangle():
    import ctypes.wintypes as wt
    r = wt.RECT(); ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(fenetre()), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom
def fermer(proc):
    """Comme un clic sur la croix: WM_CLOSE a la fenetre de l'app, sans prendre le clavier."""
    hwnd = fenetre()
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)
    try: proc.wait(15)
    except subprocess.TimeoutExpired: proc.kill(); return False
    return True

COPIER_OPFS = """async () => {
  const racine = await navigator.storage.getDirectory();
  const videos = await racine.getDirectoryHandle('videos', { create: true });
  for (const f of S.pendingFiles){
    let d = videos;
    for (const nom of f.path.slice(0, -1)) d = await d.getDirectoryHandle(nom, { create: true });
    const w = await (await d.getFileHandle(f.path[f.path.length - 1], { create: true })).createWritable();
    await w.write(f.ref.file); await w.close();
  }
  await idb.set('dir', videos);
  return S.pendingFiles.length;
}"""
LIRE_FICHE = """async () => {
  const v = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
  const d = await v.getDirectoryHandle('serie-test');
  try { return JSON.parse(await (await (await d.getFileHandle('bibliotheque.json')).getFile()).text()); } catch(e){ return null; }
}"""
# Un faux « Rouvrir »: il note si son clic porte un geste utilisateur, ce
# qu'il faut a requestPermission pour rendre le vrai dossier.
FAUX_ROUVRIR = """() => {
  if (document.getElementById('btnResume')) return false;
  const b = document.createElement('button'); b.id = 'btnResume'; b.hidden = true;
  b.addEventListener('click', () => { window.__geste = navigator.userActivation.isActive; b.remove(); });
  document.body.appendChild(b); return true;
}"""

def nettoyer():
    for x in LANCES:
        if x.poll() is None:
            subprocess.run(["taskkill", "/PID", str(x.pid), "/T", "/F"], capture_output=True)

try:
  with sync_playwright() as p:
      # 1. premier lancement: la reprise, le compte, le clic de l'app, puis le dossier pose a la main
      proc = lancer()
      b, pg = page(p)
      verifie("la page du projet, en file://", pg.url.startswith("file:///") and pg.url.endswith("/index.html"), pg.url)
      rc = rectangle()
      verifie("la fenetre d'essai est hors de l'ecran", rc[0] < -10000 and rc[1] < -10000, rc)
      verifie("fenetre.hwnd donne aussi le processus", open(os.path.join(DONNEES, "fenetre.hwnd")).read().split()[1] == str(proc.pid))
      pg.evaluate(FAUX_ROUVRIR)
      try:
          pg.wait_for_function("() => window.__geste !== undefined", timeout=8000)
          geste = pg.evaluate("() => window.__geste")
      except Exception as e:
          geste = "pas de clic (%s)" % e.__class__.__name__
      verifie("l'app clique « Rouvrir », avec un geste utilisateur", geste is True, geste)
      ls = pg.evaluate("() => ({ vol: localStorage.getItem('ad2.vol'), titres: localStorage.getItem('ad2.titres'), autre: localStorage.getItem('autre.site'), opera: localStorage.getItem('ad2.autre') })")
      verifie("reprise de l'ancienne app, avant Opera", ls["vol"] == "0.77" and ls["titres"] == '{"x":"ü ✓"}' and ls["opera"] is None, ls)
      verifie("reprise: rien d'un autre site", ls["autre"] is None)
      etat = json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8"))
      verifie("reprise notee, une seule fois", (etat.get("reprise") or {}).get("cles") == 2 and (etat.get("reprise") or {}).get("de") == "Netflox (Electron)", etat.get("reprise"))
      verifie("l'accueil demande le dossier", pg.evaluate("() => !document.getElementById('welcome').hidden"))
      cp = pg.evaluate("() => ({ appli: COMPTE.appli, pseudo: COMPTE.pseudo, ep3: store.get('" + EP3 + "', null), bouton: !document.getElementById('btnCompte').hidden })")
      verifie("le compte de l'app: hote-test, trouve tout seul", cp["appli"] and cp["pseudo"] == "hote-test", cp)
      verifie("sa progression arrive dans l'app", (cp["ep3"] or {}).get("t") == 25)
      verifie("son bouton est la", cp["bouton"])
      verifie("retenu par son pseudo", json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8")).get("compte") == "hote-test")
      pg.wait_for_timeout(800)
      c = compte()
      verifie("ce que l'app savait (reprise) rejoint le compte", c["donnees"].get("vol") == 0.77, c["donnees"].get("vol"))
      verifie("mot de passe et sessions intacts", c["hash"] == "empreinte-a-garder" and c["sessions"] == {"jeton-du-telephone": 123})
      pg.set_input_files("#dirInput", os.path.join(RACINE, "videos"))
      pg.wait_for_function("() => S.animes && S.animes.length")
      verifie("copie dans le dossier d'essai", pg.evaluate(COPIER_OPFS) == 9)
      b.close()
      verifie("fermeture propre", fermer(proc))
      journal = open(os.path.join(DONNEES, "netflox.log"), encoding="utf-8").read() if os.path.exists(os.path.join(DONNEES, "netflox.log")) else ""
      verifie("netflox.log: version, WebView2, compte", "demarre (WebView2" in journal and "compte" in journal and "Reprise : 2 cles" in journal, journal[-300:])

      # 2. lancement suivant: le dossier revient tout seul, en lecture-ecriture
      proc = lancer()
      b, pg = page(p)
      pg.wait_for_function("() => typeof S !== 'undefined' && S.mode === 'fs' && S.animes.length", timeout=15000)
      st = pg.evaluate("() => ({ mode: S.mode, ecrit: S.canWrite, series: S.animes.map(a => [a.key, a.episodes.length, a.edits.length]), accueil: !document.getElementById('welcome').hidden })")
      verifie("dossier rouvert sans clic", st["mode"] == "fs" and not st["accueil"], st)
      verifie("en ecriture", st["ecrit"])
      verifie("serie, episodes, edits", st["series"] == [["serie-test", 3, 2]], st["series"])
      verifie("reprise pas refaite", pg.evaluate("() => localStorage.getItem('ad2.vol')") is not None and
              json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8"))["reprise"]["cles"] == 2)
      pg.wait_for_timeout(800)
      pg.screenshot(path=os.path.join(OUT, "1-bibliotheque.png"))

      # 2b. le clic droit: le menu de WebView2 reduit a l'edition (en essai,
      # l'app note ce qu'il garde dans menu.txt sans jamais le montrer), et
      # les clics droits de la page (un episode) passent avant lui
      MENU = os.path.join(DONNEES, "menu.txt")
      def clic_droit(x, y):
          avant = open(MENU, encoding="utf-8").read().splitlines() if os.path.exists(MENU) else []
          pg.mouse.click(x, y, button="right"); pg.wait_for_timeout(600)
          apres = open(MENU, encoding="utf-8").read().splitlines() if os.path.exists(MENU) else []
          return apres[len(avant):]
      pg.evaluate("""() => { const i = document.createElement('input'); i.id = 'essaiMenu'; i.value = 'bonjour';
          i.style.cssText = 'position:fixed;left:20px;top:20px;width:200px;height:30px;z-index:99999';
          document.body.appendChild(i); i.focus(); i.select(); }""")
      menu = clic_droit(60, 35)
      noms = menu[0].split(",") if menu else []
      verifie("clic droit sur du texte: couper, copier, coller", {"cut", "copy", "paste"} <= set(noms), menu)
      verifie("sans les entrees de navigateur", not set(noms) & {"back", "forward", "reload", "print", "saveAs", "inspectElement", "createQrCode"}, noms)
      pg.evaluate("() => { document.getElementById('essaiMenu').remove(); S.view = 'anime'; S.animeKey = 'serie-test'; render(); scrollTo(0, 0); }")
      pg.wait_for_timeout(400)
      menu = clic_droit(5, pg.viewport_size["height"] - 5 if pg.viewport_size else 600)
      verifie("clic droit dans le vide: pas de menu", menu == [""], menu)
      r = pg.evaluate("() => { const e = document.querySelector('.ep[data-play]'); e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
      menu = clic_droit(*r)
      ctx = pg.evaluate("() => !CTX.hidden && CTX.textContent.includes('Marquer')")
      verifie("clic droit sur un episode: le menu de la page, pas celui de WebView2", ctx and menu == [], [ctx, menu])
      pg.keyboard.press("Escape"); pg.evaluate("() => { S.view = 'home'; render(); }")

      # 3. un episode: il se lit, avec ses sous-titres
      pg.evaluate("() => openPlayer(S.animes[0].episodes[1])")
      pg.wait_for_function("() => V.currentTime > 1", timeout=15000)
      lect = pg.evaluate("() => ({ pistes: V.textTracks.length, erreur: V.error && V.error.code, src: V.currentSrc.slice(0, 5) })")
      verifie("l'episode se lit", lect["erreur"] is None, lect)
      verifie("ses sous-titres arrivent", lect["pistes"] >= 1, lect)
      verifie("lue par son adresse file:// (ce qu'il faut a RTX VSR)", lect["src"] == "file:", lect)
      pg.evaluate("() => { V.currentTime = 22; }")
      pg.wait_for_function("() => V.currentTime > 23.5", timeout=15000)
      pg.screenshot(path=os.path.join(OUT, "2-lecteur.png"))
      verifie("rien d'ecrit avant la fermeture", not (((pg.evaluate(LIRE_FICHE) or {}).get("progression") or {}).get("videos") or {}).get("saison1/serie-test_2.mp4"))
      b.close()

      # 4. fermer en pleine lecture: la position doit etre dans la fiche
      verifie("fermeture en pleine lecture", fermer(proc))
      proc = lancer()
      b, pg = page(p)
      pg.wait_for_function("() => typeof S !== 'undefined' && S.mode === 'fs'", timeout=15000)
      fiche = pg.evaluate(LIRE_FICHE) or {}
      pos = ((fiche.get("progression") or {}).get("videos") or {}).get("saison1/serie-test_2.mp4") or {}
      verifie("position ecrite dans bibliotheque.json", 22 <= (pos.get("t") or 0) <= 30, pos)
      c = compte()
      verifie("position ecrite dans le compte hote-test", 22 <= ((c["donnees"].get(EP2) or {}).get("t") or 0) <= 30, c["donnees"].get(EP2))
      verifie("le reste du compte garde", (c["donnees"].get(EP3) or {}).get("t") == 25 and c["donnees"].get("sublang") == "fr")
      resume = partager._resume_compte(os.path.basename(COMPTE)[:-5], c)
      verifie("comptes.html le voit (2 en cours)", resume["enCours"] == 2, resume)

      # 5. regarde sur le telephone pendant que l'app est ouverte: ca revient
      c["donnees"][EP1] = {"t": 21, "d": 30, "done": True, "at": int(time.time() * 1000)}
      json.dump(c, open(COMPTE, "w", encoding="utf-8"), indent=2)
      # le retour sur la fenetre, comme Chromium le signale (l'evenement remonte jusqu'a window)
      pg.evaluate("() => document.dispatchEvent(new Event('visibilitychange', { bubbles: true }))")
      verifie("ce que le telephone a vu arrive dans l'app", (pg.evaluate("() => store.get('" + EP1 + "', null)") or {}).get("done") is True)

      # 6. le drapeau de super resolution part bien a Chromium: dans la ligne de
      # commande du moteur (msedgewebview2) lance pour le dossier de donnees d'essai
      lignes = subprocess.run(["powershell", "-NoProfile", "-Command",
          "Get-CimInstance Win32_Process -Filter \"Name = 'msedgewebview2.exe'\" | ForEach-Object { $_.CommandLine }"],
          capture_output=True, text=True).stdout.splitlines()
      moteur = [l for l in lignes if DONNEES.lower() in l.lower() and "--type=" not in l]
      drapeau = bool(moteur) and any("--enable-features=" in a and "NvidiaVpSuperResolution" in a for a in moteur[0].split())
      verifie("drapeau RTX VSR", drapeau, "" if drapeau else (moteur[0][:400] if moteur else "moteur introuvable"))

      # 6b. les garde-fous (revue securite 01.14 a 01.19)
      code = pg.evaluate("() => fetch('http://netflox.localhost/compte/lire?siChange=0').then(r => r.status, () => 'refus')")
      verifie("le pont vers l'app refuse qui n'a pas le jeton", code in (403, 'refus'), code)
      verifie("la page, elle, lit toujours son compte", (pg.evaluate("() => window.netfloxApp.compte.lire(false)") or {}).get("pseudo") == "hote-test")
      ouvert = pg.evaluate("() => { const w = window.open('videos/serie-test/piege.html', '_blank'); return w === null || w === undefined; }")
      verifie("une page web de la bibliotheque ne s'ouvre jamais a part", ouvert)
      avant = pg.url
      pg.evaluate("() => { location.href = 'file:///C:/Windows/win.ini'; }"); pg.wait_for_timeout(800)
      verifie("la fenetre ne va pas vers un autre fichier du disque", pg.url == avant, pg.url)
      lignes = subprocess.run(["powershell", "-NoProfile", "-Command",
          "Get-CimInstance Win32_Process -Filter \"Name = 'msedgewebview2.exe'\" | ForEach-Object { $_.CommandLine }"],
          capture_output=True, text=True).stdout.splitlines()
      moteur = [l for l in lignes if DONNEES.lower() in l.lower() and "--type=" not in l]
      verifie("SmartScreen reste allume", bool(moteur) and "msSmartScreenProtection" not in moteur[0], moteur[0][:300] if moteur else "")

      # 6c. le compte renomme depuis comptes.html pendant que l'app tourne:
      # elle retrouve le compte de l'hote au lieu de le dire illisible
      c = compte()
      NOUVEAU = os.path.join(RACINE, "comptes", partager._id_compte("hote-renomme") + ".json")
      c["pseudo"] = "hote-renomme"
      json.dump(c, open(NOUVEAU, "w", encoding="utf-8"), indent=2)
      os.remove(COMPTE)
      pg.evaluate("() => { store.set('" + EP3 + "', { t: 27, d: 30, at: Date.now() }); compteSauver(); }")
      pg.wait_for_timeout(1500)
      neuf = json.load(open(NOUVEAU, encoding="utf-8"))
      verifie("compte renomme: l'app ecrit dans le nouveau fichier", (neuf["donnees"].get(EP3) or {}).get("t") == 27, neuf["donnees"].get(EP3))
      verifie("et seulement ce qui a change (un envoi leger)", neuf["donnees"].get("sublang") == "fr" and neuf.get("hash") == "empreinte-a-garder")
      verifie("ecrit compact (plus mis en forme)", "\n" not in open(NOUVEAU, encoding="utf-8").read().strip())
      b.close()
      fermer(proc)
      # au lancement suivant, le pseudo retenu n'existe plus: celui de l'hote le remplace
      proc = lancer()
      b, pg = page(p)
      pg.wait_for_function("() => typeof S !== 'undefined' && S.mode === 'fs'", timeout=15000)
      pg.wait_for_timeout(500)
      verifie("au lancement suivant, le nouveau pseudo est retenu",
              json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8")).get("compte") == "hote-renomme")
      b.close()
      fermer(proc)
finally:
    nettoyer()

# 7. la fusion du compte en Rust: la meme que partager.py
likee = {"n": 2, "t": 9, "j": 1000, "at": 1000}
vieille = {"n": 3, "t": 14, "at": 1500}
cas = [
    ({"edstats": {"X": likee}, "vol": 0.5, "pg.a/b.mp4": {"t": 1, "at": 5}}, {"edstats": {"X": vieille}, "pg.a/b.mp4": {"t": 2, "at": 4}}),
    ({"oubli.a": 10, "pg.a/b.mp4": {"t": 1, "at": 5}, "edvus": {"x": 1}}, {"oubli.a": 3, "sc.a|1": {"at": 20}, "edvus": {"y": 2}, "vol": None}),
    ({"edstats": {"X": {"n": 1, "j": 0, "jt": 2000}}}, {"edstats": {"X": dict(likee, jt=50)}, "rd.z/1": {"at": 0}}),
    # edvus: un 2 (vu quand il etait permis) ne redescend pas a 1
    ({"edvus": {"a": 2, "b": 1}}, {"edvus": {"a": 1, "c": 2}}),
    # le journal de « Ton annee » et les coups de coeur: le plus recent gagne
    ({"bilan.2026-12.pc": {"s": {"a": 60}, "at": 900}, "fav.a": {"on": 1, "at": 50}},
     {"bilan.2026-12.pc": {"s": {"a": 30}, "at": 800}, "fav.a": {"on": 0, "at": 70}, "bilan.2026-11.tel": {"s": {}, "at": 1}}),
]
for i, (serveur, recu) in enumerate(cas):
    entree, sortie = os.path.join(T, "fusion-%d.json" % i), os.path.join(T, "fusion-%d.out.json" % i)
    json.dump([serveur, recu], open(entree, "w", encoding="utf-8"))
    subprocess.run([EXE, "--essai-fusion", entree, sortie], check=True, timeout=20)
    rust = json.load(open(sortie, encoding="utf-8"))
    py = partager.fusionner_donnees(serveur, recu)
    verifie("fusion du compte %d: Rust = partager.py" % (i + 1), json.dumps(rust, sort_keys=True) == json.dumps(py, sort_keys=True),
            "" if rust == py else {"rust": rust, "py": py})

shutil.rmtree(T, ignore_errors=True)
print("\n" + ("TOUT EST BON" if ok else "DES ECHECS"))
sys.exit(0 if ok else 1)
