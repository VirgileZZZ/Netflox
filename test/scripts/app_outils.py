"""L'app Netflox: ce qu'elle ajoute a la page (js/23-app.js, app/src/appli.rs, app/src/maj.rs).
python test/scripts/app_outils.py [--exe=<chemin>] [--captures=<dossier>]

  - le partage d'un clic: un faux partager.py (le vrai ouvrirait un serveur et
    un tunnel), qui se sert des vraies fonctions d'etat et d'arret du vrai,
    lance sans fenetre. La page suit l'etape, puis montre le lien, le QR code
    et le code; « Arreter » (deux clics) l'arrete; un partage qui s'arrete
    sur une erreur le dit; fermer l'app l'arrete aussi;
  - les mises a jour: une release lue sur le disque (--essai-maj), proposee
    dans un bandeau et dans les Parametres; « Plus tard » la range; une
    empreinte fausse ne change rien; la bonne remplace l'exe (une copie, hors
    de target/), l'app se ferme et la nouvelle demarre (--apres-maj), qui le dit;
  - l'installation: dans un LOCALAPPDATA/APPDATA d'essai et une cle a part
    (HKCU\\Software\\Netflox-essai, hors de la liste des applications), puis
    --desinstaller, qui retire tout.

Aucune fenetre a l'ecran (--essai), aucun dialogue de Windows, rien hors du
dossier temporaire de l'essai (sauf la cle d'essai, retiree a la fin). Les
captures restent dans ce dossier, sauf --captures=<dossier>.
"""
import ctypes, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE_SOURCE = os.path.join(PROJET, "app", "target", "release", "Netflox.exe")
EXE_SOURCE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--exe=")), EXE_SOURCE)
CAPTURES_VERS = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--captures=")), None)
PORT = 9335
CLE_ESSAI = r"HKCU\Software\Netflox-essai"
sys.path.insert(0, os.path.join(PROJET, "outils"))
import partager  # noqa: E402  (processus_vivant, qr)
import qr  # noqa: E402

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""), flush=True)

if not os.path.exists(EXE_SOURCE):
    sys.exit("Pas d'exe: cd app, puis cargo build --release")

# ------------------------------------------------------------ l'essai ---
T = tempfile.mkdtemp(prefix="netflox-outils-")
RACINE, DONNEES, CAPTURES = os.path.join(T, "racine"), os.path.join(T, "donnees"), os.path.join(T, "captures")
os.makedirs(RACINE); os.makedirs(CAPTURES)
for nom in ("index.html", "manifest.webmanifest", "sw.js"):
    shutil.copy(os.path.join(PROJET, nom), RACINE)
for nom in ("js", "css", "icones"):
    shutil.copytree(os.path.join(PROJET, nom), os.path.join(RACINE, nom))
LIB = os.path.join(RACINE, "videos", "serie-test", "saison1")
os.makedirs(LIB)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=320x180:rate=24",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(LIB, "serie-test_1.mp4")], check=True)

# l'exe, copie hors de target/: une mise a jour peut le remplacer
BIN = os.path.join(T, "bin"); os.makedirs(BIN)
EXE = os.path.join(BIN, "Netflox.exe")
shutil.copy(EXE_SOURCE, EXE)
# « la nouvelle version »: le meme exe, avec une marque a la fin (Windows ignore ce qui suit l'image)
MARQUE = b"\0netflox-essai-maj"
NOUVEAU = os.path.join(T, "release", "Netflox.exe"); os.makedirs(os.path.dirname(NOUVEAU))
open(NOUVEAU, "wb").write(open(EXE_SOURCE, "rb").read() + MARQUE)
RELEASE = os.path.join(T, "release.json")
def poser_release(sha):
    json.dump({"tag_name": "v1.2.0", "html_url": "https://github.com/VirgileZZZ/Netflox/releases/tag/v1.2.0",
               "body": "Notes d'essai", "assets": [{"name": "Netflox.exe", "size": os.path.getsize(NOUVEAU),
               "browser_download_url": "file:///" + NOUVEAU.replace("\\", "/"), "digest": "sha256:" + sha}]},
              open(RELEASE, "w", encoding="utf-8"))
def sha256(f): return hashlib.sha256(open(f, "rb").read()).hexdigest()

# le faux partager.py: les vraies fonctions d'etat et d'arret, sans serveur ni tunnel
FAUX = os.path.join(T, "faux_partager.py")
open(FAUX, "w", encoding="utf-8").write('''import os, sys, time
sys.path.insert(0, %r)
import partager as P
P.RACINE = os.getcwd()
mode = P.mode_demande()
P.CODE_PARTAGE["valeur"] = P.code_demande()
P.surveiller_l_app()
P.suivre_etat_partage(mode)
P._etape_pour_l_app("Index", "1 série")
time.sleep(1.5)
if P.CODE_PARTAGE["valeur"] == "rate":
    print("   ! Le port 8000 est pris par un autre logiciel (essai)", flush=True)
    sys.exit(1)
if mode == "internet":
    P.ecrire_etat_partage("https://essai-netflox.trycloudflare.com", "internet", False)
else:
    P.ecrire_etat_partage("http://192.168.1.20:8000", "local", True)
P.etat_partage(comptes="http://127.0.0.1:8000/comptes.html#cle=essai")
debut = time.time()
try:
    while True:
        time.sleep(0.5)
        if mode == "internet" and time.time() - debut > 4 and not P._ETAT.get("actif"):
            P.etat_partage(actif=True)            # Cloudflare l'a active
except KeyboardInterrupt:
    print("arrete par l'app", flush=True)
''' % os.path.join(PROJET, "outils"))

env = dict(os.environ, APPDATA=os.path.join(T, "appdata"), LOCALAPPDATA=os.path.join(T, "localappdata"))
LANCES = []
def lancer(*plus):
    LANCES.append(subprocess.Popen([EXE, "--racine", RACINE, "--donnees", DONNEES, "--essai", "--remote-debugging-port=%d" % PORT,
                                    "--essai-partage=" + FAUX, "--essai-maj=" + RELEASE, *plus],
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
            b.close()
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError("la page ne vient pas")
def pid_fenetre():
    return int(open(os.path.join(DONNEES, "fenetre.hwnd")).read().split()[1])
def fermer_fenetre():
    """Comme un clic sur la croix (WM_CLOSE), puis l'attente de la fin du processus."""
    hwnd, pid = (int(x) for x in open(os.path.join(DONNEES, "fenetre.hwnd")).read().split())
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)
    for _ in range(80):
        if not partager.processus_vivant(pid):
            return True
        time.sleep(0.25)
    return False
def attendre(cond, secondes=10):
    fin = time.time() + secondes
    while time.time() < fin:
        if cond():
            return True
        time.sleep(0.2)
    return False
def capture(pg, nom):
    pg.screenshot(path=os.path.join(CAPTURES, nom))
def charger_bibliotheque(pg):
    pg.wait_for_function("() => typeof S !== 'undefined' && document.getElementById('dirInput')", timeout=15000)
    pg.set_input_files("#dirInput", os.path.join(RACINE, "videos"))
    pg.wait_for_function("() => S.animes && S.animes.length && !document.getElementById('topbar').hidden", timeout=15000)
    pg.wait_for_timeout(400)
ETAT_PARTAGE = os.path.join(RACINE, "journaux", "partage-actif.json")
SORTIE = os.path.join(RACINE, "journaux", "partage-app.log")
def sortie(): return open(SORTIE, encoding="utf-8").read() if os.path.exists(SORTIE) else ""
def reg(cle, valeur):
    r = subprocess.run(["reg", "query", cle, "/v", valeur], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None

def nettoyer():
    for x in LANCES:
        if x.poll() is None:
            subprocess.run(["taskkill", "/PID", str(x.pid), "/T", "/F"], capture_output=True)
    # la relance d'apres la mise a jour n'est pas notre enfant: son pid est dans fenetre.hwnd,
    # et on verifie que c'est bien l'exe de l'essai avant d'y toucher
    try:
        pid = pid_fenetre()
        chemin = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process -Id %d).Path" % pid],
                                capture_output=True, text=True).stdout.strip()
        if chemin and os.path.normcase(chemin).startswith(os.path.normcase(T)):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    except (OSError, ValueError):
        pass
    subprocess.run(["reg", "delete", CLE_ESSAI, "/f"], capture_output=True)

try:
  with sync_playwright() as p:
    print("1. le partage d'un clic")
    poser_release("0" * 64)
    proc = lancer("--essai-version=1.0.0")
    b, pg = page(p)
    erreurs = []
    pg.on("pageerror", lambda e: erreurs.append(str(e)))
    charger_bibliotheque(pg)
    e = pg.evaluate("() => netfloxApp.etat()")
    verifie("l'etat de l'app: version, mises a jour, installation", e["version"] == "1.0.0" and e["maj"]["auto"] is True
            and e["maj"]["verifie_le"] == 0 and e["partage"] is None and e["installation"] == {"possible": True, "installe": False, "ici": False,
            "dossier": os.path.join(env["LOCALAPPDATA"], "Programs", "Netflox")}, e)
    verifie("en essai, pas de verification toute seule", e["maj"]["en_cours"] is None)
    verifie("le bouton « Partager » en haut, dans l'app seulement", pg.evaluate("() => !document.getElementById('btnPartage').hidden"))
    pg.click("#btnPartage")
    verifie("le panneau propose la box et internet", pg.evaluate("() => $$('#partagePanel [data-pt-lancer]').map(b => b.dataset.ptLancer)") == ["local", "internet"])
    pg.fill("#ptCode", "a b")
    pg.click("[data-pt-lancer=local]")
    verifie("un code avec une espace est refuse avant de partir", "lettres" in pg.text_content("#ptErreur") and not os.path.exists(ETAT_PARTAGE))
    pg.fill("#ptCode", "")
    capture(pg, "1-partage-choix.png")
    pg.click("[data-pt-lancer=local]")
    pg.wait_for_selector("#partagePanel .pt-demarre", timeout=8000)
    pg.wait_for_function("() => /Index/.test(($('#partagePanel .pt-demarre small') || {}).textContent || '')", timeout=8000)
    verifie("l'etape en cours se voit", True)
    verifie("le bouton du haut clignote pendant le demarrage", pg.evaluate("() => $('#btnPartage').classList.contains('demarre')"))
    pg.wait_for_selector("#partagePanel .pt-qr", timeout=10000)
    lien = pg.evaluate("""() => ({ url: $('#partagePanel .pt-url').textContent, etat: $('#partagePanel .pt-etat').textContent,
        comptes: ($('#partagePanel .pt-pied a') || {}).href, arreter: !!$('[data-pt-arreter]'), actif: $('#btnPartage').classList.contains('actif'),
        noirs: ($('#partagePanel .pt-qr path').getAttribute('d').match(/h(\\d+)/g) || []).reduce((s, h) => s + +h.slice(1), 0),
        cote: $('#partagePanel .pt-qr').viewBox.baseVal.width })""")
    modules = qr.modules("http://192.168.1.20:8000")
    verifie("le lien, son etat, le lien des comptes, « Arreter »", lien["url"] == "http://192.168.1.20:8000" and lien["etat"] == "En ligne sur ta box"
            and lien["comptes"].startswith("http://127.0.0.1:8000/comptes.html") and lien["arreter"] and lien["actif"], lien)
    verifie("le QR code est celui du lien (memes modules, marge de 4)", lien["noirs"] == sum(sum(1 for m in l if m) for l in modules)
            and lien["cote"] == len(modules) + 8, (lien["noirs"], lien["cote"]))
    pids = re.findall(r"Partage lance depuis l'app : local \(pid (\d+)\)", open(os.path.join(DONNEES, "netflox.log"), encoding="utf-8").read())
    ligne = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Process -Filter 'ProcessId=%s').CommandLine" % pids[-1]],
                           capture_output=True, text=True).stdout if pids else ""
    verifie("le partage tourne en fond, avec l'app pour parent", "--depuis-app" in ligne and "--parent=%d" % proc.pid in ligne, ligne.strip()[-120:])
    capture(pg, "2-partage-box.png")
    pg.click("[data-pt-arreter]")
    verifie("« Arreter » demande confirmation", pg.text_content("[data-pt-arreter]") == "Confirmer l’arrêt")
    pg.click("[data-pt-arreter]")
    verifie("puis s'arrete: le partage se ferme proprement", attendre(lambda: not os.path.exists(ETAT_PARTAGE) and "arrete par l'app" in sortie()), sortie()[-200:])
    pg.wait_for_function("() => !$('#partagePanel .pt-qr') && $$('#partagePanel [data-pt-lancer]').length === 2", timeout=8000)
    verifie("le panneau revient au choix, le point du bouton part", not pg.evaluate("() => $('#btnPartage').classList.contains('actif')"))

    # un partage qui s'arrete sur une erreur
    pg.fill("#ptCode", "rate")
    pg.click("[data-pt-lancer=local]")
    pg.wait_for_selector("#partagePanel .pt-erreur", timeout=12000)
    verifie("une erreur au demarrage est dite, avec ce que le partage a ecrit", "port 8000" in pg.text_content("#partagePanel .pt-erreur"),
            pg.text_content("#partagePanel .pt-erreur"))

    # internet, avec un code
    pg.fill("#ptCode", "4821")
    pg.click("[data-pt-lancer=internet]")
    try:
        pg.wait_for_selector("#partagePanel .pt-qr", timeout=10000)
    except Exception:
        print(pg.evaluate("() => ({ panneau: $('#partagePanel').innerHTML.slice(0, 600), toast: $('#toast').textContent, etat: netfloxApp.etat() })"))
        print(sortie())
        raise
    net = pg.evaluate("() => ({ etat: $('#partagePanel .pt-etat').textContent, note: ($('#partagePanel .pt-note') || {}).textContent || '', cle: ($('#partagePanel .pt-cle') || {}).textContent || '' })")
    verifie("internet: « pas encore actif », le retard de Cloudflare explique, le code", "pas encore actif" in net["etat"]
            and "4 à 8 minutes" in net["note"] and "4821" in net["cle"], net)
    capture(pg, "3-partage-internet-attente.png")
    pg.wait_for_function("() => /vérifié/.test(($('#partagePanel .pt-etat') || {}).textContent || '')", timeout=12000)
    verifie("puis « verifie depuis internet » quand Cloudflare l'active", True)
    capture(pg, "4-partage-internet.png")
    pg.keyboard.press("Escape")
    verifie("Echap ferme le panneau", pg.evaluate("() => $('#partagePanel').hidden"))
    pg.click("#btnReglages")
    verifie("les Parametres montrent le partage ouvert", "essai-netflox" in pg.text_content("#reglagesPanel [data-partage-ouvrir]"))
    verifie("aucune erreur dans la page", not erreurs, erreurs)
    b.close()
    verifie("fermer l'app...", fermer_fenetre())
    verifie("...arrete le partage qu'elle avait lance", attendre(lambda: not os.path.exists(ETAT_PARTAGE) and "arrete par l'app" in sortie(), 10),
            sortie()[-200:])

    print("2. les mises a jour")
    avant = sha256(EXE)
    proc = lancer("--essai-version=1.0.0")
    b, pg = page(p)
    pg.on("pageerror", lambda e: erreurs.append(str(e)))
    charger_bibliotheque(pg)
    pg.click("#btnReglages")
    pg.click("[data-maj-chercher]")
    pg.wait_for_selector("#rows .app-maj", timeout=10000)
    bandeau = pg.text_content("#rows .app-maj")
    verifie("la 1.2.0 proposee dans un bandeau, avec la version actuelle", "1.2.0" in bandeau and "1.0.0" in bandeau, bandeau)
    reg_txt = pg.text_content("#reglagesPanel [data-maj-etat]")
    verifie("et dans les Parametres, avec « Mettre a jour »", "1.2.0" in reg_txt and pg.evaluate("() => !!$('#reglagesPanel [data-maj-installer]')"), reg_txt)
    verifie("la verification est notee (netflox.json)", json.load(open(os.path.join(DONNEES, "netflox.json"), encoding="utf-8")).get("maj", {}).get("verifie_le", 0) > 0)
    capture(pg, "5-reglages-app.png")
    pg.keyboard.press("Escape")
    capture(pg, "6-maj-bandeau.png")
    pg.click("[data-maj-plus-tard]")
    verifie("« Plus tard » range le bandeau, pour cette version", pg.evaluate("() => !$('#rows .app-maj') && store.get('majPlusTard') === '1.2.0'"))
    pg.evaluate("() => { store.set('majPlusTard', ''); render(); }")
    verifie("il revient pour une autre version", pg.evaluate("() => !!$('#rows .app-maj')"))
    # une empreinte fausse: rien ne bouge
    pg.click("#rows [data-maj-installer]")
    pg.wait_for_function("() => /empreinte/.test($('#toast').textContent)", timeout=15000)
    verifie("une empreinte fausse: refusee, l'exe n'a pas bouge", sha256(EXE) == avant and not os.path.exists(EXE + ".nouveau")
            and partager.processus_vivant(proc.pid), pg.text_content("#toast"))
    verifie("l'offre ratee part (bandeau compris), « Verifier » revient", pg.evaluate("() => !$('#rows .app-maj')"))
    # la bonne
    poser_release(sha256(NOUVEAU))
    pg.click("#btnReglages")
    pg.click("[data-maj-chercher]")
    pg.wait_for_function("() => !!$('#reglagesPanel [data-maj-installer]') && !$('#reglagesPanel [data-maj-installer]').disabled", timeout=10000)
    pg.click("#reglagesPanel [data-maj-installer]")
    verifie("la bonne: l'app se ferme...", attendre(lambda: proc.poll() is not None, 20))
    b.close()
    verifie("...l'exe est remplace", open(EXE, "rb").read().endswith(MARQUE))
    b, pg = page(p)
    pg.on("pageerror", lambda e: erreurs.append(str(e)))
    nouveau_pid = pid_fenetre()
    verifie("...et la nouvelle demarre, depuis le meme chemin", nouveau_pid != proc.pid and partager.processus_vivant(nouveau_pid))
    pg.wait_for_function("() => /passée de la 1\\.0\\.0 à la /.test($('#toast').textContent)", timeout=15000)
    verifie("elle dit le changement de version", True, pg.text_content("#toast"))
    verifie("l'ancien exe est retire au lancement", attendre(lambda: not os.path.exists(EXE + ".ancien"), 5))
    journal = open(os.path.join(DONNEES, "netflox.log"), encoding="utf-8").read()
    verifie("le journal raconte la mise a jour", "Mise a jour 1.2.0 posee" in journal and "Relance apres la mise a jour" in journal)
    verifie("la vraie version, sans --essai-version", pg.evaluate("() => netfloxApp.etat().version") != "1.0.0")

    print("3. l'installation")
    charger_bibliotheque(pg)
    pg.click("#btnReglages")
    verifie("« Installer sur ce PC » dans les Parametres", pg.text_content("#reglagesPanel [data-installer] b") == "Installer sur ce PC")
    pg.click("#reglagesPanel [data-installer]")
    pg.wait_for_function("() => /installée/.test($('#toast').textContent)", timeout=20000)
    dossier = os.path.join(env["LOCALAPPDATA"], "Programs", "Netflox")
    lnk = os.path.join(env["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Netflox.lnk")
    installe = os.path.join(dossier, "Netflox.exe")
    verifie("l'exe copie, le raccourci du menu Demarrer", os.path.exists(installe) and sha256(installe) == sha256(EXE) and os.path.exists(lnk))
    cle = CLE_ESSAI + r"\Uninstall\Netflox"
    verifie("l'entree de desinstallation (cle d'essai)", "Netflox" in (reg(cle, "DisplayName") or "") and "--desinstaller" in (reg(cle, "UninstallString") or "")
            and "VirgileZZZ" in (reg(cle, "Publisher") or ""), reg(cle, "UninstallString"))
    aumid = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(New-Object -ComObject Shell.Application).NameSpace('%s').ParseName('Netflox.lnk').ExtendedProperty('System.AppUserModel.ID')"
                            % os.path.dirname(lnk)], capture_output=True, text=True).stdout.strip()
    verifie("le raccourci porte l'identifiant de la fenetre (regroupement)", aumid == "VirgileZZZ.Netflox", aumid)
    pg.wait_for_timeout(300)
    verifie("ensuite: « Remplacer la version installee » (celle-ci n'est pas la copie installee)",
            pg.text_content("#reglagesPanel [data-installer] b") == "Remplacer la version installée")
    capture(pg, "7-reglages-installee.png")
    verifie("aucune erreur dans la page", not erreurs, erreurs)
    b.close()
    verifie("fermeture", fermer_fenetre())
    r = subprocess.run([installe, "--desinstaller", "--essai"], env=env, timeout=30)
    verifie("--desinstaller: raccourci et cle retires tout de suite", not os.path.exists(lnk) and reg(cle, "DisplayName") is None)
    verifie("puis l'exe et son dossier, une fois sorti", attendre(lambda: not os.path.exists(dossier), 15))
    verifie("les donnees de l'app restent", os.path.exists(os.path.join(DONNEES, "netflox.json")))
finally:
    nettoyer()
if CAPTURES_VERS:
    os.makedirs(CAPTURES_VERS, exist_ok=True)
    for f in os.listdir(CAPTURES):
        shutil.copy(os.path.join(CAPTURES, f), CAPTURES_VERS)
time.sleep(0.5)
shutil.rmtree(T, ignore_errors=True)
print("TOUT EST BON" if ok else "DES ECHECS")
sys.exit(0 if ok else 1)
