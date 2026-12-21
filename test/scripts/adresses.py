"""L'adresse suit ce qui est ouvert (#/mushoku-tensei...), sur le lien et en file://.
    python test/scripts/adresses.py   (copie isolee)"""
import os, shutil, subprocess, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

T = tempfile.mkdtemp(prefix="netflox-adresses-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
for d in ("js", "css", "icones"):
    shutil.copytree(os.path.join(partager.RACINE, d), os.path.join(T, d))
def clip(chemin):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:size=160x90:rate=5:duration=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", chemin], check=True)
V = os.path.join(T, "videos")
for n in (1, 2):
    clip(os.path.join(V, "mushoku-tensei-1080p-vostfr", "saison1", "mushoku-tensei_%d.mp4" % n))
clip(os.path.join(V, "mushoku-tensei-1080p-vostfr", "saison2", "mushoku-tensei_1.mp4"))
clip(os.path.join(V, "mushoku-tensei-1080p-vostfr", "edits", "edit1.mp4"))
clip(os.path.join(V, "made-in-abyss-1080p-vostfr", "saison1", "made-in-abyss_1.mp4"))
partager.RACINE = T
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8795), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

H = "() => location.hash"
ETAT = "() => ({ h: location.hash, vue: S.view, cle: S.animeKey, lecteur: !document.getElementById('player').hidden, fil: !document.getElementById('edits').hidden, ep: S.current && S.current.rel })"
PRET = "() => typeof S !== 'undefined' && S.animes.length"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    base = "http://127.0.0.1:8795/"

    print("lien de partage: on clique, l'adresse suit")
    pg.goto(base); pg.wait_for_function(PRET, timeout=30000); pg.wait_for_timeout(500)
    verifie("accueil: pas de #", pg.evaluate(H) == "", pg.evaluate(H))
    pg.locator("[data-anime='mushoku-tensei-1080p-vostfr']:visible").first.click(); pg.wait_for_timeout(400)
    verifie("fiche: #/mushoku-tensei", pg.evaluate(H) == "#/mushoku-tensei", pg.evaluate(H))
    pg.evaluate("() => openPlayer(S.byKey.get('mushoku-tensei-1080p-vostfr').episodes[1])"); pg.wait_for_timeout(500)
    verifie("lecteur: #/mushoku-tensei/saison1/2", pg.evaluate(H) == "#/mushoku-tensei/saison1/2", pg.evaluate(H))
    pg.go_back(); pg.wait_for_timeout(500)
    e = pg.evaluate(ETAT)
    verifie("retour: lecteur ferme, de nouveau #/mushoku-tensei", not e["lecteur"] and e["h"] == "#/mushoku-tensei" and e["vue"] == "anime", e)
    pg.go_back(); pg.wait_for_timeout(500)
    e = pg.evaluate(ETAT)
    verifie("retour: l'accueil, sans #", e["vue"] == "home" and e["h"] == "", e)
    pg.click("[data-edits-tous]"); pg.wait_for_timeout(500)
    verifie("le fil d'edits: #/edits", pg.evaluate(H) == "#/edits", pg.evaluate(H))
    pg.go_back(); pg.wait_for_timeout(500)
    e = pg.evaluate(ETAT)
    verifie("retour: fil ferme, accueil", not e["fil"] and e["h"] == "", e)
    pg.click("[data-go='all']"); pg.wait_for_timeout(300)
    verifie("onglet Series: #/series", pg.evaluate(H) == "#/series", pg.evaluate(H))
    pg.locator("[data-anime='made-in-abyss-1080p-vostfr']:visible").first.click(); pg.wait_for_timeout(300)
    verifie("d'une page a une fiche: #/made-in-abyss", pg.evaluate(H) == "#/made-in-abyss", pg.evaluate(H))
    pg.fill("#q", "abyss"); pg.wait_for_timeout(300)
    verifie("recherche: #/recherche/abyss", pg.evaluate(H) == "#/recherche/abyss", pg.evaluate(H))
    n = pg.evaluate("() => history.length")
    pg.go_back(); pg.wait_for_timeout(500)
    verifie("un seul retour pour sortir (rien ne s'empile)", pg.evaluate(ETAT)["vue"] == "home" and pg.evaluate(H) == "", (n, pg.evaluate(ETAT)))

    print("adresse ouverte directement")
    for h, attendu in (("#/mushoku-tensei/saison1/2", lambda e: e["lecteur"] and e["ep"].endswith("saison1/mushoku-tensei_2.mp4")),
                       ("#/mushoku-tensei/saison2/1", lambda e: e["lecteur"] and e["ep"].endswith("saison2/mushoku-tensei_1.mp4")),
                       ("#/edits/mushoku-tensei", lambda e: e["fil"]),
                       ("#/made-in-abyss", lambda e: e["vue"] == "anime" and e["cle"] == "made-in-abyss-1080p-vostfr" and not e["lecteur"]),
                       ("#/series", lambda e: e["vue"] == "all"),
                       ("#/mushoku-tensei/saison1/1/infos", lambda e: e["vue"] == "episode")):
        pg2 = ctx.new_page(); pg2.on("pageerror", lambda e: print("pageerror:", e))
        pg2.goto(base + h); pg2.wait_for_function(PRET, timeout=30000); pg2.wait_for_timeout(800)
        e = pg2.evaluate(ETAT)
        verifie(h + " s'ouvre et garde son adresse", attendu(e) and e["h"] == h, e)
        if h == "#/mushoku-tensei/saison1/2":
            pg2.go_back(); pg2.wait_for_timeout(500); e = pg2.evaluate(ETAT)
            verifie("  retour: la fiche de la serie", not e["lecteur"] and e["h"] == "#/mushoku-tensei", e)
            pg2.go_back(); pg2.wait_for_timeout(500); e = pg2.evaluate(ETAT)
            verifie("  retour: l'accueil, toujours sur le site", e["vue"] == "home" and pg2.url.startswith(base), pg2.url)
            pg2.reload(); pg2.wait_for_function(PRET, timeout=30000); pg2.wait_for_timeout(500)
            verifie("  F5 a l'accueil: reste a l'accueil", pg2.evaluate(ETAT)["vue"] == "home")
        pg2.close()
    pg3 = ctx.new_page()
    pg3.goto(base + "#/existe-pas"); pg3.wait_for_function(PRET, timeout=30000); pg3.wait_for_timeout(500)
    verifie("serie inconnue: l'accueil, # efface", pg3.evaluate(ETAT)["vue"] == "home" and pg3.evaluate(H) == "", pg3.evaluate(H))
    pg3.evaluate("() => { location.hash = '#/made-in-abyss'; }"); pg3.wait_for_timeout(500)
    e = pg3.evaluate(ETAT)
    verifie("adresse tapee a la main: la fiche s'ouvre", e["vue"] == "anime" and e["cle"] == "made-in-abyss-1080p-vostfr", e)
    pg3.click("[data-go='home']"); pg3.wait_for_timeout(400)
    verifie("puis le logo: l'accueil, sans #", pg3.evaluate(H) == "" and pg3.evaluate(ETAT)["vue"] == "home", pg3.evaluate(H))
    pg3.close()

    print("index.html ouvert directement (file://), sans serveur")
    pf = ctx.new_page(); pf.on("pageerror", lambda e: print("pageerror:", e))
    url = "file:///" + os.path.join(T, "index.html").replace("\\", "/")
    pf.goto(url + "#/mushoku-tensei/saison1/2"); pf.wait_for_timeout(800)
    pf.set_input_files("#dirInput", V); pf.wait_for_function(PRET, timeout=30000); pf.wait_for_timeout(800)
    e = pf.evaluate(ETAT)
    verifie("le dossier choisi, l'episode demande s'ouvre", e["lecteur"] and e["ep"] and e["ep"].endswith("saison1/mushoku-tensei_2.mp4") and e["h"] == "#/mushoku-tensei/saison1/2", e)
    pf.go_back(); pf.wait_for_timeout(500)
    verifie("retour: #/mushoku-tensei", pf.evaluate(H) == "#/mushoku-tensei" and not pf.evaluate(ETAT)["lecteur"], pf.evaluate(ETAT))

    pf.go_back(); pf.wait_for_timeout(400)
    pf.click("[data-edits-tous]"); pf.wait_for_timeout(500)
    verifie("fil d'edits en file://: #/edits", pf.evaluate(H) == "#/edits", pf.evaluate(H))
    b.close()

srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("TOUT EST BON" if ok else "DES ECHECS"))
sys.exit(0 if ok else 1)
