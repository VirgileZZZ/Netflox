"""La banniere de l'accueil: la serie en cours avant la recommandation.  python test/scripts/banniere_en_cours.py -> test/banniere/"""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\banniere"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8796), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
HERO = """() => { const h = document.getElementById('hero'), b = h.querySelector('[data-play]');
  return { titre: h.querySelector('h1').textContent, kicker: h.querySelector('.hero-kicker').textContent,
           ep: b && b.dataset.play, bouton: b && b.textContent }; }"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 860})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8796/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    h = pg.evaluate(HERO)
    verifie("rien de commence: la recommandation", h["kicker"] != "On reprend ?", h)
    dn = pg.evaluate("() => [...S.byKey.keys()].find(k => /death-note/.test(k))")
    pg.evaluate("(k) => { const a = S.byKey.get(k); marquerVu(a.episodes.slice(0, 5), true); S.view = 'home'; render(); }", dn)
    h = pg.evaluate(HERO); att = pg.evaluate("(k) => S.byKey.get(k).episodes[5].rel", dn)
    verifie("5 episodes de Death Note finis: Death Note, episode 6", h["titre"] == "Death Note" and h["ep"] == att and h["kicker"] == "On reprend ?", h)
    pg.screenshot(path=os.path.join(OUT, "1-death-note.png"))
    fr = pg.evaluate("() => [...S.byKey.keys()].find(k => /frieren/.test(k))")
    pg.wait_for_timeout(20)
    pg.evaluate("(k) => { const e = S.byKey.get(k).episodes[2]; setProgress(e, 600, 1440); render(); }", fr)
    h = pg.evaluate(HERO); att = pg.evaluate("(k) => S.byKey.get(k).episodes[2].rel", fr)
    verifie("Frieren entame ensuite: Frieren, Reprendre l'episode 3", h["titre"] == "Frieren" and h["ep"] == att and "Reprendre" in h["bouton"], h)
    pg.evaluate("(k) => { marquerVu(S.byKey.get(k).episodes, true); render(); }", fr)
    h = pg.evaluate(HERO)
    verifie("Frieren fini: on revient a Death Note", h["titre"] == "Death Note", h["titre"])
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
