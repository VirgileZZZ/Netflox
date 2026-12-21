"""Le lecteur sur un telephone tourne a l'horizontale: python test/scripts/paysage.py <prefixe>
Les images vont dans test/icons/."""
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
port = 8769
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
    for w, h, n in ((844, 390, "1-iphone-paysage"), (915, 412, "2-android-paysage")):
        m = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True)
        m.on("pageerror", lambda e: print("pageerror:", e))
        preparer(m)
        m.screenshot(path=nom(n))
        dep = m.evaluate("() => ({ largeurPage: document.documentElement.scrollWidth, ecran: innerWidth, barre: Math.round(document.querySelector('.pctrl').getBoundingClientRect().height) })")
        print(n, dep)
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    try: os.remove(os.path.join(PROJET, partager.MANIFESTE))
    except OSError: pass
