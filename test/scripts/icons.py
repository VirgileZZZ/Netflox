"""Captures des commandes du lecteur: python test/scripts/icons.py <prefixe>
Les images vont dans test/icons/. Sert aussi a comparer avant/apres."""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright

PREFIXE = sys.argv[1] if len(sys.argv) > 1 else "capture"
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\icons"
os.makedirs(OUT, exist_ok=True)
# un partage peut tourner en ce moment: son index ne doit pas disparaitre sous lui
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
port = 8768
srv = partager.Serveur(("127.0.0.1", port), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

OUVRIR = """async () => {
  store.set('sublang', 'fr'); store.set('subpos', null);
  const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key));
  await openPlayer(a.episodes[1]);
}"""

def nom(n): return os.path.join(OUT, PREFIXE + "-" + n + ".png")

def preparer(pg):
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.byKey && [...S.byKey.keys()].some(k => /mushoku/i.test(k))", timeout=60000)
    pg.evaluate(OUVRIR)
    pg.wait_for_timeout(1500)
    pg.evaluate("() => { const V = document.getElementById('vid'); V.currentTime = 32; V.pause(); }")
    pg.wait_for_timeout(1200)

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=2)
    pg.on("pageerror", lambda e: print("pageerror:", e))
    preparer(pg)
    pg.mouse.move(640, 300)
    pg.wait_for_timeout(300)
    pg.screenshot(path=nom("1-lecteur-entier"))
    pg.screenshot(path=nom("2-barre-du-bas"), clip={"x": 0, "y": 600, "width": 1280, "height": 120})
    for i, (sel, n) in enumerate((("#pSubs", "3-survol-sous-titres"), ("#pPlay", "4-survol-lecture"), ("#pFull", "5-survol-plein-ecran"))):
        pg.hover(sel)
        pg.wait_for_timeout(450)
        r = pg.locator(sel).bounding_box()
        x = max(0, min(1280 - 420, r["x"] + r["width"] / 2 - 210))
        pg.screenshot(path=nom(n), clip={"x": x, "y": 560, "width": 420, "height": 160})
    pg.click("#pSubs")
    pg.wait_for_timeout(300)
    pg.screenshot(path=nom("6-menu-sous-titres"), clip={"x": 760, "y": 260, "width": 520, "height": 460})
    pg.click("#pSubs")
    pg.mouse.move(640, 690)
    pg.wait_for_timeout(300)
    pg.screenshot(path=nom("7-haut"), clip={"x": 0, "y": 0, "width": 640, "height": 100})
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    preparer(m)
    m.screenshot(path=nom("8-mobile"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    try: os.remove(os.path.join(PROJET, partager.MANIFESTE))
    except OSError: pass
