"""Le logo partout: barre du haut (ordinateur, telephone), chargement anime,
accueil, comptes, annotation des edits.
    python test/scripts/logo.py   -> test/logo/"""
import os, sys, shutil, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\logo"; os.makedirs(OUT, exist_ok=True)
CIBLE = os.path.join(partager.RACINE, partager.MANIFESTE)
COPIE = os.path.join(os.environ.get("TEMP", "."), "index-avant-logo.json")
DEJA = os.path.exists(CIBLE)
if DEJA: shutil.copy2(CIBLE, COPIE)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
try:
    partager.construire_index()
    srv = partager.Serveur(("127.0.0.1", 8795), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    # un serveur lent sur l'index: le temps de voir l'ecran de chargement
    import time
    class Lent(partager.Handler):
        def send_head(self):
            if partager.MANIFESTE in self.path: time.sleep(3)
            return super().send_head()
    lent = partager.Serveur(("127.0.0.1", 8794), Lent); threading.Thread(target=lent.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        # le chargement: on retient l'index pour voir l'animation
        ctx = b.new_context(viewport={"width": 900, "height": 560}, device_scale_factor=2)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
        pg.goto("http://127.0.0.1:8794/", wait_until="domcontentloaded")
        pg.wait_for_timeout(250); pg.screenshot(path=os.path.join(OUT, "1-chargement-arrivee.png"))
        pg.wait_for_timeout(1300); pg.screenshot(path=os.path.join(OUT, "2-chargement.png"))
        verifie("chargement: la marque animee", pg.locator(".clogo svg").is_visible())
        pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
        ctx.close()
        for nom, vp in (("3-barre-ordi", {"width": 1280, "height": 720}), ("4-barre-tel", {"width": 390, "height": 760})):
            ctx = b.new_context(viewport=vp, device_scale_factor=2, is_mobile=vp["width"] < 500, has_touch=vp["width"] < 500)
            pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
            pg.goto("http://127.0.0.1:8795/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
            pg.wait_for_timeout(800)
            pg.screenshot(path=os.path.join(OUT, nom + ".png"), clip={"x": 0, "y": 0, "width": vp["width"], "height": 130})
            vis = pg.evaluate("() => ({ nom: getComputedStyle(document.querySelector('.brand .wordmark')).display, marque: getComputedStyle(document.querySelector('.brand .mark')).display, img: [...document.querySelectorAll('.brand img')].every(i => i.complete && i.naturalWidth > 0) })")
            if vp["width"] > 500: verifie("ordinateur: le nom, pas la marque", vis["nom"] != "none" and vis["marque"] == "none" and vis["img"], vis)
            else: verifie("telephone: la marque seule", vis["nom"] == "none" and vis["marque"] != "none" and vis["img"], vis)
            ctx.close()
        ctx = b.new_context(viewport={"width": 1100, "height": 760}, device_scale_factor=2)
        pg = ctx.new_page()
        pg.goto("file:///" + PROJET.replace("\\", "/") + "/index.html"); pg.wait_for_timeout(900)
        pg.screenshot(path=os.path.join(OUT, "5-accueil.png"))
        verifie("accueil: le grand nom", pg.locator("#welcome .wordmark img").evaluate("i => i.naturalWidth > 0"))
        for f, n in (("comptes.html", "6-comptes"), ("annoter-edits.html", "7-annoter")):
            pg.goto("http://127.0.0.1:8795/" + f if f == "comptes.html" else "file:///" + PROJET.replace("\\", "/") + "/" + f); pg.wait_for_timeout(600)
            pg.screenshot(path=os.path.join(OUT, n + ".png"), clip={"x": 0, "y": 0, "width": 1100, "height": 120})
        b.close()
    srv.shutdown(); lent.shutdown()
finally:
    if DEJA: shutil.copy2(COPIE, CIBLE)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
