"""L'episode d'un edit dans le fil, la page d'un episode, et ses edits au clic droit.
    python test/scripts/edits_episode.py   (vraie bibliotheque, lecture seule) -> test/edits-episode/"""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\edits-episode"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8797), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 860})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    ctx.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8797/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    cle = pg.evaluate("() => [...S.byKey.keys()].find(k => /mushoku/i.test(k))")
    pg.evaluate("""(k) => { const a = S.byKey.get(k), n = a.episodes.find(e => e.rel.endsWith('saison1/mushoku-tensei_21.mp4')).idx;
                            marquerVu(a.episodes.filter(e => e.idx <= n), true); openEdits(k); }""", cle)
    pg.wait_for_timeout(1200)

    print("1. l'episode sous l'oeuvre, dans le fil")
    e = pg.evaluate("() => { const e = edCtx.list[edCtx.i], ep = episodeDeLEdit(e); return { ep: ep && ep.rel, txt: document.getElementById('edEp').textContent, vis: !document.getElementById('edEp').hidden }; }")
    verifie("l'episode de l'edit s'affiche", e["ep"] and e["vis"] and e["txt"].startswith("Saison"), e["txt"])
    pg.screenshot(path=os.path.join(OUT, "1-fil-episode.png"), clip={"x": 0, "y": 0, "width": 700, "height": 110})
    rel = e["ep"]
    pg.click("#edEp"); pg.wait_for_timeout(900)

    print("2. la page de l'episode")
    st = pg.evaluate("() => ({ vue: S.view, fil: document.getElementById('edits').hidden, h1: document.querySelector('.epage h1') && document.querySelector('.epage h1').textContent })")
    verifie("le fil se ferme, la page de l'episode s'ouvre", st["vue"] == "episode" and st["fil"] and st["h1"], st)
    n = pg.evaluate("(r) => editsDeLEpisode(findEp(r)).length", rel)
    verifie("bouton « %d edits de l'episode » et la liste" % n, pg.locator(".epage [data-edits-ep]").count() == 1 and pg.locator(".ep-edit").count() == n)
    pg.wait_for_timeout(1200)
    pg.screenshot(path=os.path.join(OUT, "2-page-episode.png"))
    pg.click(".epage [data-edits-ep]"); pg.wait_for_timeout(900)
    l = pg.evaluate("() => edCtx.list.map(e => episodeDeLEdit(e) && episodeDeLEdit(e).rel)")
    verifie("le fil des edits de l'episode: seulement les siens", len(l) == n and all(x == rel for x in l), "%d edits" % len(l))
    verifie("pas de bouton spoilers dans le fil d'un episode", pg.locator("#edSpoil").is_hidden())
    pg.screenshot(path=os.path.join(OUT, "2b-fil-episode.png"), clip={"x": 0, "y": 0, "width": 1280, "height": 110})
    pg.evaluate("() => closeEdits()")
    pg.evaluate("(k) => openEdits(k)", cle); pg.wait_for_timeout(600)
    verifie("le fil d'une oeuvre garde son bouton", pg.locator("#edSpoil").is_visible())
    pg.evaluate("() => closeEdits()")
    pg.evaluate("(r) => { S.view = 'episode'; S.epRel = r; render(); }", rel); pg.wait_for_timeout(500)
    cible = pg.evaluate("() => document.querySelectorAll('.ep-edit')[document.querySelectorAll('.ep-edit').length - 1].dataset.depuis")
    pg.locator(".ep-edit").last.click(); pg.wait_for_timeout(900)
    verifie("toucher un edit de la liste: le fil commence sur lui", pg.evaluate("() => edCtx.list[edCtx.i].rel") == cible)
    pg.evaluate("() => closeEdits()")

    print("3. clic droit sur un episode")
    pg.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; S.seasonKey = 'saison1'; render(); }", cle); pg.wait_for_timeout(600)
    pg.locator('.ep[data-play="%s"]' % rel).click(button="right"); pg.wait_for_timeout(300)
    verifie("episode avec edits: « Voir les edits de l'episode »", pg.locator("#ctxMenu [data-ctx=edits]").count() == 1, pg.locator("#ctxMenu [data-ctx=edits] small").inner_text() if pg.locator("#ctxMenu [data-ctx=edits]").count() else "")
    pg.screenshot(path=os.path.join(OUT, "3-clic-droit.png"))
    pg.click("#ctxMenu [data-ctx=edits]"); pg.wait_for_timeout(800)
    verifie("il ouvre le fil de ces edits", not pg.locator("#edits").is_hidden() and len(pg.evaluate("() => edCtx.list")) == n)
    pg.evaluate("() => closeEdits()")
    sans = pg.evaluate("(k) => { const a = S.byKey.get(k); const e = a.episodes.find(e => e.seasonKey === 'saison1' && !editsDeLEpisode(e).length); return e && e.rel; }", cle)
    pg.locator('.ep[data-play="%s"]' % sans).click(button="right"); pg.wait_for_timeout(300)
    verifie("episode sans edit: pas d'option", pg.locator("#ctxMenu:not([hidden])").count() == 1 and pg.locator("#ctxMenu [data-ctx=edits]").count() == 0)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)

    print("4. un episode pas encore vu: ses edits le spoilent")
    pv = pg.evaluate("(k) => { const e = S.byKey.get(k).episodes.find(e => !episodeDebloque(e) && editsDeLEpisode(e).length); return e ? { rel: e.rel, saison: e.seasonKey, n: editsDeLEpisode(e).length } : null; }", cle)
    if not pv:
        print("     (aucun episode non vu avec des edits dans cette bibliotheque: cas saute)")
    else:
        pg.evaluate("(a) => { S.view = 'anime'; S.animeKey = a[0]; S.seasonKey = a[1]; render(); }", [cle, pv["saison"]]); pg.wait_for_timeout(600)
        pg.locator('.ep[data-play="%s"]' % pv["rel"]).click(button="right"); pg.wait_for_timeout(300)
        verifie("clic droit: pas d'option edits", pg.locator("#ctxMenu:not([hidden])").count() == 1 and pg.locator("#ctxMenu [data-ctx=edits]").count() == 0)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
        pg.evaluate("(r) => openEditsEpisode(r)", pv["rel"]); pg.wait_for_timeout(400)
        t = pg.evaluate("() => ({ txt: document.getElementById('toast').textContent, fil: !document.getElementById('edits').hidden })")
        verifie("par l'adresse ou un lien: un avertissement, le fil reste ferme", "Pas encore vu" in t["txt"] and not t["fil"], t)
        pg.click("#toast .tundo"); pg.wait_for_timeout(900)
        verifie("« Voir quand meme » ouvre ses edits", not pg.locator("#edits").is_hidden() and len(pg.evaluate("() => edCtx.list")) == pv["n"])
        pg.evaluate("() => closeEdits()")
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
