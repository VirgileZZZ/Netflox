"""Le cadrage des affiches (affiche_x) arrive jusqu'aux cartes.  python test/scripts/cadrage_affiches.py -> test/cadrage/"""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\cadrage"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8798), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 900})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8798/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    pos = pg.evaluate("""() => { S.view = 'list'; S.listKind = 'series'; render(); return 0; }""")
    pg.evaluate("() => { document.querySelector('[data-nav=series], [data-view=series]') && document.querySelector('[data-nav=series], [data-view=series]').click(); }")
    pg.wait_for_timeout(1500)
    r = pg.evaluate("""() => { const o = {}; for (const i of document.querySelectorAll('img[data-art]')) o[i.dataset.art] = getComputedStyle(i).objectPosition; return o; }""")
    verifie("Death Note cadre a gauche", r.get("death-note-720p-vostfr", "").startswith("4%"), r.get("death-note-720p-vostfr"))
    verifie("Koro-sensei a droite", r.get("assassination-classroom-720p-vostfr", "").startswith("96%"), r.get("assassination-classroom-720p-vostfr"))
    verifie("sans reglage: au milieu", r.get("chainsaw-man-720p-vostfr", "").startswith("50%"), r.get("chainsaw-man-720p-vostfr"))
    pg.evaluate("() => { const i = [...document.querySelectorAll('img[data-art=\"death-note-720p-vostfr\"]')].find(i => i.offsetParent); i.scrollIntoView({block: 'center'}); }")
    pg.wait_for_timeout(3000)
    pg.screenshot(path=os.path.join(OUT, "cartes.png"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
