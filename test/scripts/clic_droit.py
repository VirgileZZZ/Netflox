"""Clic droit sur un episode: vu / non vu / vu jusqu'ici. python test/scripts/clic_droit.py -> test/clic-droit/
Vraie bibliotheque via le partage: lecture seule, la progression reste dans le navigateur de test."""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\clic-droit"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8779), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8779/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    cle = pg.evaluate("() => [...S.byKey.keys()].find(k => /mushoku/i.test(k))")
    pg.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; render(); }", cle)
    pg.wait_for_timeout(1200)
    VU = "(rel) => { const p = getProgress(findEp(rel)); return !!(p && p.done); }"
    eps = pg.evaluate("(k) => S.byKey.get(k).episodes.slice(0, 6).map(e => e.rel)", cle)
    ligne = lambda i: pg.locator('.ep[data-play="%s"]' % eps[i])
    verifie("au depart, rien de vu", not any(pg.evaluate(VU, r) for r in eps))

    ligne(2).click(button="right"); pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(OUT, "1-menu-episode-pas-vu.png"))
    verifie("menu ouvert sur l'episode 3", pg.locator("#ctxMenu:not([hidden]) [data-ctx=vu]").count() == 1)
    pg.click("#ctxMenu [data-ctx=vu]"); pg.wait_for_timeout(400)
    pg.screenshot(path=os.path.join(OUT, "2-episode-3-marque-vu.png"))
    verifie("episode 3 vu, avec la pastille « Vu »", pg.evaluate(VU, eps[2]) and "Vu" in ligne(2).inner_text())
    verifie("le message propose d'annuler", pg.locator("#toast.on .tundo").count() == 1)

    ligne(2).click(button="right"); pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(OUT, "3-menu-episode-vu.png"))
    pg.click("#ctxMenu [data-ctx=pasvu]"); pg.wait_for_timeout(400)
    verifie("puis non vu", not pg.evaluate(VU, eps[2]))

    ligne(5).click(button="right"); pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(OUT, "4-menu-vu-jusqu-ici.png"))
    pg.click("#ctxMenu [data-ctx=jusque]"); pg.wait_for_timeout(400)
    pg.screenshot(path=os.path.join(OUT, "5-six-episodes-vus.png"))
    verifie("vu jusqu'ici: les 6 premiers", all(pg.evaluate(VU, r) for r in eps))
    pg.click("#toast .tundo"); pg.wait_for_timeout(400)
    verifie("annuler: plus rien de vu", not any(pg.evaluate(VU, r) for r in eps))

    pg.keyboard.press("Escape")
    ligne(0).click(button="right"); pg.wait_for_timeout(200)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    verifie("Echap ferme le menu", pg.locator("#ctxMenu[hidden]").count() == 1)

    # l'effet sur les edits: tout vu jusqu'a S3E2 d'un clic droit
    s3e2 = pg.evaluate("(k) => S.byKey.get(k).episodes.find(e => e.rel.endsWith('saison3/mushoku-tensei_2.mp4')).rel", cle)
    pg.evaluate("(r) => { const e = findEp(r); S.seasonKey = e.seasonKey; render(); }", s3e2); pg.wait_for_timeout(800)
    pg.locator('.ep[data-play="%s"]' % s3e2).click(button="right"); pg.wait_for_timeout(200)
    pg.click("#ctxMenu [data-ctx=jusque]"); pg.wait_for_timeout(400)
    n = pg.evaluate("(k) => { openEdits(k); const n = edCtx.list.length; closeEdits(); return n; }", cle)
    attendu = pg.evaluate("""(k) => { const a = S.byKey.get(k), sp = S.host.spoils, rang = new Map(a.episodes.map(e => [e.rel.slice(k.length + 1), e.idx]));
        const vu = a.episodes.find(e => e.rel.endsWith('saison3/mushoku-tensei_2.mp4')).idx;
        return a.edits.filter(e => { const v = sp[e.rel]; return v === 'aucun' || (v && rang.has(v) && rang.get(v) <= vu); }).length; }""", cle)
    verifie("vu jusqu'a S3E2 au clic droit: le fil d'edits suit (%d edits)" % attendu, n == attendu, n)

    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    m.goto("http://127.0.0.1:8779/"); m.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    m.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; render(); }", cle); m.wait_for_timeout(1000)
    l = m.locator('.ep[data-play="%s"]' % eps[1]); l.scroll_into_view_if_needed()
    bb = l.bounding_box()
    m.evaluate("([x, y]) => document.elementFromPoint(x, y).dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: x, clientY: y }))", [bb["x"] + bb["width"] - 30, bb["y"] + bb["height"] / 2])
    m.wait_for_timeout(300)
    m.screenshot(path=os.path.join(OUT, "6-mobile-appui-long.png"))
    verifie("telephone: le menu tient dans l'ecran", m.evaluate("() => { const r = document.getElementById('ctxMenu').getBoundingClientRect(); return !document.getElementById('ctxMenu').hidden && r.right <= innerWidth && r.left >= 0; }"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
