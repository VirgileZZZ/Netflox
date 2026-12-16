"""Outils communs aux tests telephone de Netflox. Ne modifie rien dans le projet."""
import sys, os, threading, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\mobile"
os.makedirs(OUT, exist_ok=True)

class Banc:
    def __init__(self, port):
        self.port = port
        self.index_deja_la = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
        partager.construire_index()
        self.srv = partager.Serveur(("127.0.0.1", port), partager.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{port}/"
    def fin(self):
        self.srv.shutdown()
        if not self.index_deja_la:
            try: os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
            except OSError: pass

INIT = """
try { navigator.sendBeacon = () => true; } catch(e){}
"""

def bloquer(page):
    def h(route):
        r = route.request
        u = r.url
        if r.method != "GET" or "/__noter" in u or "/__compte" in u:
            return route.abort()
        return route.continue_()
    page.route("**/*", h)

def nouvelle_page(ctx, erreurs, tag):
    pg = ctx.new_page()
    bloquer(pg)
    pg.add_init_script(INIT)
    pg.on("pageerror", lambda e: erreurs.append((tag, "pageerror", str(e)[:300])))
    pg.on("console", lambda m: erreurs.append((tag, "console.error", m.text[:300])) if m.type == "error" else None)
    return pg

def charger(pg, url, timeout=90000):
    pg.goto(url)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 5", timeout=timeout)
    pg.wait_for_timeout(800)

def debord(pg):
    return pg.evaluate("() => ({sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, iw: innerWidth})")

def devices(p):
    d = p.devices
    return {
        "iphone13": d["iPhone 13"], "pixel7": d["Pixel 7"], "s9plus": d["Galaxy S9+"],
        "se320": dict(viewport={"width":320,"height":568}, device_scale_factor=2, is_mobile=True, has_touch=True,
                      user_agent=d["iPhone 13"]["user_agent"]),
        "mini280": dict(viewport={"width":280,"height":653}, device_scale_factor=2, is_mobile=True, has_touch=True,
                      user_agent=d["Pixel 7"]["user_agent"]),
        "ipadmini": d["iPad Mini"],
    }
