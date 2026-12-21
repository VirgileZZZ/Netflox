"""Reperes de generique sur un lien de partage, copie isolee: python test/scripts/generiques_hote.py

L'hote (la machine du partage) les pose comme chez lui: ils partent dans le
bibliotheque.json de la serie. Un invite n'a que « passer automatiquement »,
voit les reperes de l'hote, et ne peut rien ecrire. Chrome sans fenetre.
"""
import json, os, shutil, subprocess, sys, tempfile, threading, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

T = tempfile.mkdtemp(prefix="netflox-generiques-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
for d in ("js", "css", "icones"):
    shutil.copytree(os.path.join(partager.RACINE, d), os.path.join(T, d))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2, 3):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=20:size=320x240:rate=24",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(S1, "serie-test_%d.mp4" % n)], check=True)
FICHE = os.path.join(T, "videos", "serie-test", "bibliotheque.json")
json.dump({"version": 1, "serie": "serie-test", "categories": ["Action"], "progression": {"x": 1}}, open(FICHE, "w", encoding="utf-8"))
partager.RACINE = T
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8793), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8793/"
fiche = lambda: json.load(open(FICHE, encoding="utf-8"))

def poster(corps, invite=False):
    rq = urllib.request.Request(URL + "__generique", data=json.dumps(corps).encode(), method="POST",
                                headers={"Content-Type": "application/json", **({"Cf-Connecting-Ip": "198.51.100.7"} if invite else {})})
    try:
        with urllib.request.urlopen(rq) as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, json.load(e)

MENU = "() => [...document.querySelectorAll('#introMenu [data-seg]')].map(b => b.dataset.seg)"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])

    print("1. l'hote, sur son lien")
    pg = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(URL)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && S.peutNoter", timeout=30000)
    verifie("reconnu comme l'hote", pg.evaluate("() => S.shared && S.estHote"))
    pg.evaluate("() => openPlayer(S.animes[0].episodes[0])")
    pg.wait_for_function("() => V.readyState >= 1", timeout=15000)
    pg.evaluate("() => { V.pause(); document.getElementById('pIntro').click(); }")
    m = pg.evaluate(MENU)
    verifie("il a tout le menu: marquer, passer", "intro:start" in m and "intro:end" in m and "fin:start" in m and "intro:auto" in m, m)
    pg.evaluate("() => { V.currentTime = 2; }"); pg.wait_for_timeout(200)
    pg.click('#introMenu [data-seg="intro:start"]')
    pg.evaluate("() => { V.currentTime = 9.5; }"); pg.wait_for_timeout(200)
    pg.click('#introMenu [data-seg="intro:end"]')
    pg.wait_for_timeout(600)
    f = fiche()
    verifie("le repere est dans bibliotheque.json", f.get("generiques", {}).get("saison1/serie-test_1.mp4") == {"start": 2, "end": 9.5}, f.get("generiques"))
    verifie("le reste de la fiche est intact", f.get("categories") == ["Action"] and f.get("progression") == {"x": 1})
    pg.click('#introMenu [data-seg="intro:spread"]')
    pg.wait_for_timeout(600)
    g = fiche().get("generiques", {})
    verifie("appliquer a la saison: les 3 episodes", len(g) == 3 and g.get("saison1/serie-test_3.mp4") == {"start": 2, "end": 9.5}, g)
    pg.evaluate("() => { V.currentTime = 15; }"); pg.wait_for_timeout(200)
    pg.click('#introMenu [data-seg="fin:start"]')
    pg.evaluate("() => { V.currentTime = 19; }"); pg.wait_for_timeout(200)
    pg.click('#introMenu [data-seg="fin:end"]')
    pg.wait_for_timeout(600)
    verifie("generique de fin: dans generiques_fin", fiche().get("generiques_fin", {}).get("saison1/serie-test_1.mp4") == {"start": 15, "end": 19}, fiche().get("generiques_fin"))
    pg.click('#introMenu [data-seg="intro:clear"]')
    pg.wait_for_timeout(600)
    g = fiche().get("generiques", {})
    verifie("effacer: retire de la fiche cet episode seulement", "saison1/serie-test_1.mp4" not in g and len(g) == 2, g)

    print("2. un invite, par le tunnel")
    pi = b.new_context(viewport={"width": 1280, "height": 800}, extra_http_headers={"Cf-Connecting-Ip": "198.51.100.7"}).new_page()
    pi.goto(URL)
    pi.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && S.peutNoter", timeout=30000)
    verifie("invite, pas hote", pi.evaluate("() => S.shared && !S.estHote"))
    verifie("il voit les reperes de l'hote", pi.evaluate("() => JSON.stringify(S.host.intro['serie-test/saison1/serie-test_2.mp4'])") == '{"start":2,"end":9.5}')
    pi.evaluate("() => openPlayer(S.animes[0].episodes[1])")
    pi.wait_for_function("() => V.readyState >= 1", timeout=15000)
    pi.evaluate("() => { V.pause(); document.getElementById('pIntro').click(); }")
    m = pi.evaluate(MENU)
    verifie("son menu: seulement passer automatiquement", m == ["intro:auto", "fin:auto"], m)
    pi.click('#introMenu [data-seg="intro:auto"]')
    verifie("et ce choix marche", pi.evaluate("() => store.get('introAuto', false)") is True)
    # parti bien avant: un saut juste avant le generique (ou dedans) veut le voir, il n'est pas saute
    pi.evaluate("() => { V.currentTime = 0.2; V.play(); }")
    pi.wait_for_function("() => V.currentTime > 9", timeout=10000)
    verifie("le generique est passe tout seul", pi.evaluate("() => V.currentTime") >= 9.5, pi.evaluate("() => V.currentTime"))
    b.close()

print("3. le serveur")
c, r = poster({"genre": "intro", "serie": "serie-test", "segs": {"saison1/serie-test_1.mp4": {"start": 1, "end": 5}}}, invite=True)
verifie("un invite ne peut rien ecrire", c == 403 and "saison1/serie-test_1.mp4" not in fiche().get("generiques", {}), (c, r))
for nom, corps in [("lettre de lecteur", {"genre": "intro", "serie": "C:", "segs": {"x.mp4": {"start": 1, "end": 2}}}),
                   ("remontee ..", {"genre": "intro", "serie": "serie-test", "segs": {"../serie-test/saison1/serie-test_1.mp4": {"start": 1, "end": 2}}}),
                   ("episode C:", {"genre": "intro", "serie": "serie-test", "segs": {"C:/Windows/x.mp4": {"start": 1, "end": 2}}}),
                   ("fin avant debut", {"genre": "intro", "serie": "serie-test", "segs": {"saison1/serie-test_1.mp4": {"start": 5, "end": 2}}}),
                   ("pas une video", {"genre": "intro", "serie": "serie-test", "segs": {"bibliotheque.json": {"start": 1, "end": 2}}}),
                   ("genre inconnu", {"genre": "x", "serie": "serie-test", "segs": {"saison1/serie-test_1.mp4": {"start": 1, "end": 2}}})]:
    c, r = poster(corps)
    verifie("refuse: " + nom, c == 400, (c, r))
# (pas os.path.join(..., "C:"): sous Windows, c'est le lecteur C: lui-meme)
contenu = set(os.listdir(os.path.join(T, "videos"))) | set(os.listdir(T))
verifie("rien d'ecrit hors de la serie", set(os.listdir(os.path.join(T, "videos"))) == {"serie-test"} and not any("notes" in x or x == "bibliotheque.json" for x in os.listdir(T)), sorted(contenu))

srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("TOUT EST BON" if ok else "DES ECHECS"))
sys.exit(0 if ok else 1)
