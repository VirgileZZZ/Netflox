"""Par le lien: un ecran de chargement, jamais « Ouvrir mon dossier » le temps que l'index arrive.
    python test/scripts/ecran_chargement.py -> test/chargement/"""
import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\chargement"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
class Lent(partager.Handler):
    def do_GET(self):
        if "bibliotheque-index" in self.path and LENT[0]:
            time.sleep(3)                       # l'index qui traverse le tunnel
        return super().do_GET()
LENT = [True]
srv = partager.Serveur(("127.0.0.1", 8792), Lent); threading.Thread(target=srv.serve_forever, daemon=True).start()
ETAT = "() => ({ charge: getComputedStyle(document.getElementById('chargement')).display !== 'none', accueil: getComputedStyle(document.getElementById('welcome')).display !== 'none' && !document.getElementById('welcome').hidden })"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    print("1. un index lent (le tunnel)")
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8792/", wait_until="domcontentloaded"); pg.wait_for_timeout(1200)
    e = pg.evaluate(ETAT)
    verifie("pendant le chargement: le logo, pas « Ouvrir mon dossier »", e["charge"] and not e["accueil"], e)
    pg.screenshot(path=os.path.join(OUT, "1-chargement.png"))
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000); pg.wait_for_timeout(500)
    e = pg.evaluate(ETAT)
    verifie("ensuite: la bibliotheque, ni logo ni accueil", not e["charge"] and not e["accueil"], e)
    pg.screenshot(path=os.path.join(OUT, "2-bibliotheque.png"))
    ctx.close()
    print("2. aucune bibliotheque: l'accueil revient")
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.route("**/bibliotheque-index.json*", lambda r: r.fulfill(status=404, body=""))
    ctx.route("**/videos/**", lambda r: r.fulfill(status=404, body="")); ctx.route("**/video/**", lambda r: r.fulfill(status=404, body=""))
    pg = ctx.new_page(); pg.goto("http://127.0.0.1:8792/"); pg.wait_for_timeout(4000)
    e = pg.evaluate(ETAT)
    verifie("« Ouvrir mon dossier » s'affiche", e["accueil"] and not e["charge"], e)
    ctx.close()
    print("3. page ouverte en fichier: l'accueil tout de suite")
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page(); pg.goto("file:///" + PROJET.replace("\\", "/") + "/index.html"); pg.wait_for_timeout(800)
    e = pg.evaluate(ETAT)
    verifie("en file://: l'accueil", e["accueil"] and not e["charge"], e)
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
