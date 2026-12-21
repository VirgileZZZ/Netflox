"""Captures de l'interface generale: python test/scripts/accueil.py <prefixe>
La bibliotheque reelle via le serveur de partage (lecture seule), et l'ecran
d'ouverture sur un site a part sans dossier videos/. Images dans test/netflox/."""
import functools, http.server, os, shutil, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright

PREFIXE = sys.argv[1] if len(sys.argv) > 1 else "capture"
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
RACINE = PROJET
OUT = os.path.join(RACINE, "test", "netflox")
os.makedirs(OUT, exist_ok=True)
def nom(n): return os.path.join(OUT, PREFIXE + "-" + n + ".png")

# un partage peut tourner en ce moment: son index ne doit pas disparaitre sous lui
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8774), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

VIDE = os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp"), "netflox-test-accueil")
shutil.rmtree(VIDE, ignore_errors=True); os.makedirs(VIDE)
shutil.copy(os.path.join(RACINE, "index.html"), VIDE)
shutil.copytree(os.path.join(RACINE, "js"), os.path.join(VIDE, "js"))
class SansListe(http.server.SimpleHTTPRequestHandler):
    def list_directory(self, path): self.send_error(404); return None
    def log_message(self, *a): pass
vide = http.server.ThreadingHTTPServer(("127.0.0.1", 8775), functools.partial(SansListe, directory=VIDE))
threading.Thread(target=vide.serve_forever, daemon=True).start()

PRET = "() => typeof S !== 'undefined' && S.animes.length > 5"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8774/")
    pg.wait_for_function(PRET, timeout=60000)
    pg.wait_for_timeout(2500)
    pg.screenshot(path=nom("1-accueil"))
    pg.screenshot(path=nom("2-barre-du-haut"), clip={"x": 0, "y": 0, "width": 1440, "height": 90})
    pg.mouse.wheel(0, 700); pg.wait_for_timeout(900)
    pg.screenshot(path=nom("3-accueil-rangees"))
    pg.evaluate("() => { const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key)); document.querySelector('[data-anime=\"' + a.key + '\"]') ? document.querySelector('[data-anime=\"' + a.key + '\"]').click() : null; }")
    pg.wait_for_timeout(1500)
    pg.screenshot(path=nom("4-fiche-serie"))
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    m.goto("http://127.0.0.1:8774/"); m.wait_for_function(PRET, timeout=60000); m.wait_for_timeout(2500)
    m.screenshot(path=nom("5-mobile"))
    w = b.new_page(viewport={"width": 1440, "height": 900})
    w.goto("http://127.0.0.1:8775/index.html"); w.wait_for_timeout(1500)
    w.screenshot(path=nom("6-ecran-d-ouverture"))
    b.close()
srv.shutdown(); vide.shutdown()
if not INDEX_DEJA_LA:
    try: os.remove(os.path.join(RACINE, partager.MANIFESTE))
    except OSError: pass
