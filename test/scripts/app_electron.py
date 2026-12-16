"""L'app Netflox (app/), sur une bibliotheque d'essai: python test/scripts/app_electron.py -> test/app/
(--exe: l'exe construit, app/dist/win-unpacked/Netflox.exe, au lieu du code d'app/)

Aucune fenetre Windows (pas de selecteur de dossier) et jamais le vrai videos/:
la bibliotheque d'essai est copiee dans le stockage prive de la page (OPFS),
qui a la meme interface qu'un dossier ouvert. La page la prend pour son
dossier, la lit et y ecrit ses bibliotheque.json comme dans le vrai.

Ce qui est verifie:
  - l'app ouvre la page du projet, en file://, avec le drapeau RTX VSR;
  - le dossier memorise est rouvert sans clic au lancement suivant;
  - un episode se lit par son adresse file:// (RTX VSR ne prend pas un blob:),
    avec ses sous-titres;
  - fermer la fenetre en pleine lecture ecrit la position dans la fiche
    (la page finit ses ecritures avant que la fenetre parte; au-dela de 20 s,
    une position est gardee);
  - la reprise depuis Opera, sur un profil Opera fabrique pour l'essai;
  - le compte de l'hote (un faux « Virgile ») est celui de l'app: ce qu'il
    sait arrive dans la page, ce qu'on regarde y repart, ce que le telephone
    y pose en cours de route revient, et le serveur de partage le relit.
"""
import json, os, shutil, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(PROJET, "app")
ELECTRON = os.path.join(APP, "node_modules", "electron", "dist", "electron.exe")
EXE = os.path.join(APP, "dist", "win-unpacked", "Netflox.exe")
COMMANDE = [EXE] if "--exe" in sys.argv else [ELECTRON, APP]
OUT = os.path.join(PROJET, "test", "app"); os.makedirs(OUT, exist_ok=True)
PORT = 9334
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

# ------------------------------------------------ bibliotheque d'essai ---
T = tempfile.mkdtemp(prefix="netflox-app-")
RACINE, DONNEES = os.path.join(T, "racine"), os.path.join(T, "donnees")
os.makedirs(RACINE)
for nom in ("index.html", "annoter-edits.html", "manifest.webmanifest", "sw.js"):
    shutil.copy(os.path.join(PROJET, nom), RACINE)
for nom in ("js", "icones"):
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
COMPTE = os.path.join(RACINE, "comptes", partager._id_compte("Virgile") + ".json")
os.makedirs(os.path.dirname(COMPTE))
maintenant = int(time.time() * 1000)
EP1, EP2, EP3 = ("pg.serie-test/saison1/serie-test_%d.mp4" % n for n in (1, 2, 3))
json.dump({"pseudo": "Virgile", "sel": "00ff", "hash": "empreinte-a-garder", "cree": 1, "maj": 1, "hote": True,
           "sessions": {"jeton-du-telephone": 123},
           "donnees": {EP3: {"t": 25, "d": 30, "done": False, "at": maintenant - 3600000}, "sublang": "fr"}},
          open(COMPTE, "w", encoding="utf-8"), indent=2)
json.dump({"pseudo": "Un pote", "sel": "00", "hash": "x", "donnees": {}, "sessions": {}},
          open(os.path.join(RACINE, "comptes", partager._id_compte("Un pote") + ".json"), "w", encoding="utf-8"))
def compte(): return json.load(open(COMPTE, encoding="utf-8"))

# --------------------------------------------------- un faux Opera -------
# La reprise lit %APPDATA%/Opera Software/...: on le fait pointer sur un
# profil fabrique ici, avec une cle de la page et une cle d'un autre site.
APPDATA = os.path.join(T, "appdata")
FAUX_OPERA = os.path.join(APPDATA, "Opera Software", "Opera Stable", "Default", "Local Storage", "leveldb")
os.makedirs(FAUX_OPERA)
subprocess.run(["node", "-e", """
const { ClassicLevel } = require('classic-level');
(async () => {
  const db = new ClassicLevel(process.argv[1], { keyEncoding: 'buffer', valueEncoding: 'buffer' });
  const k = (s) => Buffer.concat([Buffer.from('_file://\\x00\\x01', 'latin1'), Buffer.from(s, 'latin1')]);
  await db.put(Buffer.from('VERSION'), Buffer.from('1'));
  await db.put(k('ad2.vol'), Buffer.from('\\x010.42', 'latin1'));
  await db.put(k('ad2.titres'), Buffer.concat([Buffer.from([0]), Buffer.from('{"x":"é"}', 'utf16le')]));
  await db.put(k('autre.site'), Buffer.from('\\x01rien', 'latin1'));
  await db.close();
})();
""", FAUX_OPERA], cwd=APP, check=True)

env = dict(os.environ, APPDATA=APPDATA, LOCALAPPDATA=os.path.join(T, "localappdata"))
def lancer():
    return subprocess.Popen(COMMANDE + ["--racine", RACINE, "--donnees", DONNEES, "--remote-debugging-port=%d" % PORT],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def page(p):
    for _ in range(60):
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
def fermer(proc):
    """Comme un clic sur la croix: WM_CLOSE a la fenetre, sans prendre le clavier."""
    subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process -Id %d).CloseMainWindow() | Out-Null" % proc.pid])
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

with sync_playwright() as p:
    # 1. premier lancement: la reprise d'Opera, puis le dossier pose a la main
    proc = lancer()
    b, pg = page(p)
    pg.wait_for_timeout(1200)
    ls = pg.evaluate("() => ({ vol: localStorage.getItem('ad2.vol'), titres: localStorage.getItem('ad2.titres'), autre: localStorage.getItem('autre.site') })")
    verifie("reprise d'Opera: les cles de la page", ls["vol"] == "0.42" and ls["titres"] == '{"x":"é"}', ls)
    verifie("reprise d'Opera: rien d'un autre site", ls["autre"] is None)
    etat = json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8"))
    verifie("reprise notee, une seule fois", (etat.get("importFait") or {}).get("cles") == 2, etat.get("importFait"))
    verifie("l'accueil demande le dossier", pg.evaluate("() => !document.getElementById('welcome').hidden"))
    cp = pg.evaluate("() => ({ appli: COMPTE.appli, pseudo: COMPTE.pseudo, ep3: store.get('" + EP3 + "', null), bouton: !document.getElementById('btnCompte').hidden })")
    verifie("le compte de l'app: Virgile, trouve tout seul", cp["appli"] and cp["pseudo"] == "Virgile", cp)
    verifie("sa progression arrive dans l'app", (cp["ep3"] or {}).get("t") == 25)
    verifie("son bouton est la", cp["bouton"])
    verifie("retenu par son pseudo", json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8")).get("compte") == "Virgile")
    pg.wait_for_timeout(500)
    c = compte()
    verifie("ce que l'app savait (Opera) rejoint le compte", c["donnees"].get("vol") == 0.42, c["donnees"].get("vol"))
    verifie("mot de passe et sessions intacts", c["hash"] == "empreinte-a-garder" and c["sessions"] == {"jeton-du-telephone": 123})
    pg.set_input_files("#dirInput", os.path.join(RACINE, "videos"))
    pg.wait_for_function("() => S.animes && S.animes.length")
    verifie("copie dans le dossier d'essai", pg.evaluate(COPIER_OPFS) == 9)
    b.close()
    verifie("fermeture propre", fermer(proc))

    # 2. lancement suivant: le dossier revient tout seul, en lecture-ecriture
    proc = lancer()
    b, pg = page(p)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.mode === 'fs' && S.animes.length", timeout=15000)
    st = pg.evaluate("() => ({ mode: S.mode, ecrit: S.canWrite, series: S.animes.map(a => [a.key, a.episodes.length, a.edits.length]), accueil: !document.getElementById('welcome').hidden })")
    verifie("dossier rouvert sans clic", st["mode"] == "fs" and not st["accueil"], st)
    verifie("en ecriture", st["ecrit"])
    verifie("serie, episodes, edits", st["series"] == [["serie-test", 3, 2]], st["series"])
    pg.wait_for_timeout(800)
    pg.screenshot(path=os.path.join(OUT, "1-bibliotheque.png"))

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
    verifie("position ecrite dans le compte Virgile", 22 <= ((c["donnees"].get(EP2) or {}).get("t") or 0) <= 30, c["donnees"].get(EP2))
    verifie("le reste du compte garde", (c["donnees"].get(EP3) or {}).get("t") == 25 and c["donnees"].get("sublang") == "fr")
    resume = partager._resume_compte(os.path.basename(COMPTE)[:-5], c)
    verifie("comptes.html le voit (2 en cours)", resume["enCours"] == 2, resume)

    # 5. regarde sur le telephone pendant que l'app est ouverte: ca revient
    c["donnees"][EP1] = {"t": 21, "d": 30, "done": True, "at": int(time.time() * 1000)}
    json.dump(c, open(COMPTE, "w", encoding="utf-8"), indent=2)
    # le retour sur la fenetre, comme Chromium le signale (l'evenement remonte jusqu'a window)
    pg.evaluate("() => document.dispatchEvent(new Event('visibilitychange', { bubbles: true }))")
    verifie("ce que le telephone a vu arrive dans l'app", (pg.evaluate("() => store.get('" + EP1 + "', null)") or {}).get("done") is True)
    b.close()
    fermer(proc)

# 6. le drapeau de super resolution part bien a Chromium
src = open(os.path.join(APP, "main.js"), encoding="utf-8").read()
verifie("drapeau RTX VSR", "appendSwitch('enable-features', 'NvidiaVpSuperResolution')" in src)

shutil.rmtree(T, ignore_errors=True)
print("\n" + ("TOUT EST BON" if ok else "DES ECHECS"))
sys.exit(0 if ok else 1)
