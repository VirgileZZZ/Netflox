"""Apercu au survol de la barre de temps: python test/scripts/apercu.py -> test/apercu/"""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\apercu"; os.makedirs(OUT, exist_ok=True)
# un partage peut tourner en ce moment: son index ne doit pas disparaitre sous lui
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8777), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8777/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    pg.evaluate("async () => { store.set('sublang','fr'); store.set('subpos', null); const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key)); await openPlayer(a.episodes[1]); }")
    pg.wait_for_timeout(2000)
    pg.evaluate("() => { V.currentTime = 2; V.pause(); }"); pg.wait_for_timeout(1200)
    r = pg.locator("#scrub").bounding_box(); y = r["y"] + r["height"] / 2
    CLIP = {"x": 0, "y": 470, "width": 1280, "height": 250}
    ETAT = "() => ({ sousTitres: getComputedStyle(document.getElementById('pCues')).opacity, texte: document.getElementById('pCues').innerText, attente: document.getElementById('sBubble').classList.contains('attente'), heure: document.getElementById('sTime').textContent })"
    pg.mouse.move(640, 300); pg.wait_for_timeout(400)
    e = pg.evaluate(ETAT); verifie("hors de la barre: sous-titres visibles", e["sousTitres"] == "1" and e["texte"], e)
    pg.mouse.move(r["x"] + r["width"] * .6, y); pg.wait_for_timeout(700)
    e = pg.evaluate(ETAT); pg.screenshot(path=os.path.join(OUT, "2-APRES-survol-apercu-devant.png"), clip=CLIP)
    verifie("sur la barre: sous-titres effaces, apercu net", e["sousTitres"] == "0" and not e["attente"], e)
    pg.mouse.move(640, 300); pg.wait_for_timeout(400)
    verifie("on quitte la barre: sous-titres de retour", pg.evaluate(ETAT)["sousTitres"] == "1")
    pg.mouse.move(r["x"] + r["width"] * .15, y)
    e = pg.evaluate(ETAT); pg.screenshot(path=os.path.join(OUT, "3-APRES-retour-ailleurs-image-attenuee.png"), clip=CLIP)
    verifie("retour ailleurs: l'ancienne image est attenuee", e["attente"], e)
    pg.wait_for_timeout(700)
    e = pg.evaluate(ETAT); pg.screenshot(path=os.path.join(OUT, "4-APRES-la-bonne-image-arrive.png"), clip=CLIP)
    verifie("puis la bonne image, nette", not e["attente"], e)
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(PROJET, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
