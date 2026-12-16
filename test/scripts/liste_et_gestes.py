"""« Ma liste » par le lien (chacun la sienne, suit le compte) et les nouveaux
raccourcis / gestes du lecteur.
    python test/scripts/liste_et_gestes.py   (vraie bibliotheque, l'index d'origine est remis a la fin)"""
import os, sys, shutil, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\liste-gestes"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

CIBLE = os.path.join(partager.RACINE, partager.MANIFESTE)
COPIE = os.path.join(os.environ.get("TEMP", "."), "index-avant-liste.json")
INDEX_DEJA_LA = os.path.exists(CIBLE)
if INDEX_DEJA_LA: shutil.copy2(CIBLE, COPIE)
try:
    print("0. le serveur garde la liste la plus recente")
    f = partager.fusionner_donnees({"fav.A": {"on": True, "at": 5}, "fav.B": {"on": True, "at": 9}},
                                   {"fav.A": {"on": False, "at": 7}, "fav.B": {"on": False, "at": 3}})
    verifie("retrait plus recent gagne, retrait plus ancien perd", f["fav.A"]["on"] is False and f["fav.B"]["on"] is True, f)

    partager.construire_index()
    srv = partager.Serveur(("127.0.0.1", 8796), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, has_touch=True)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
        pg.goto("http://127.0.0.1:8796/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)

        print("1. ma liste, par le lien")
        cle = pg.evaluate("() => S.animes.find(a => a.episodes.length > 3).key")
        verifie("on est bien par le lien", pg.evaluate("() => S.shared"))
        pg.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; render(); }", cle); pg.wait_for_timeout(400)
        bouton = pg.locator(".fav[data-fav]")
        verifie("un bouton « Ajouter à ma liste » (avant: rien chez l'invite)", bouton.count() == 1 and "ma liste" in bouton.inner_text(), bouton.inner_text() if bouton.count() else "")
        bouton.click(); pg.wait_for_timeout(300)
        verifie("il devient « Dans ma liste »", "Dans ma liste" in pg.locator(".fav[data-fav]").inner_text())
        pg.screenshot(path=os.path.join(OUT, "1-fiche.png"), clip={"x": 0, "y": 0, "width": 1280, "height": 560})
        pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
        pg.evaluate("() => { S.view = 'home'; render(); }"); pg.wait_for_timeout(500)
        titres = pg.evaluate("() => [...document.querySelectorAll('.row h2, .row h3, .rowhead h2')].map(h => h.textContent)")
        verifie("rangee « Ma liste » sur l'accueil apres rechargement", any("Ma liste" in t for t in titres), titres[:6])
        cle_fav = pg.evaluate("() => Object.keys(favMap())")
        verifie("rangee avec la bonne serie", cle_fav == [cle], cle_fav)
        verifie("la cle suit le compte", pg.evaluate("(k) => cleDuCompte('fav.' + k)", cle))
        pg.evaluate("(k) => compteFusionner({ ['fav.' + k]: { on: false, at: Date.now() + 1000 } })", cle)
        verifie("un retrait plus recent venu du compte l'enleve", not pg.evaluate("(k) => isFav(k)", cle))
        pg.evaluate("(k) => compteFusionner({ ['fav.' + k]: { on: true, at: 1 } })", cle)
        verifie("un ajout plus ancien ne le remet pas", not pg.evaluate("(k) => isFav(k)", cle))

        print("2. raccourcis du lecteur")
        rel = pg.evaluate("""() => { for (const a of S.animes) for (const e of a.episodes) if ((e.subs||[]).length && e.play !== 'ts' && /mp4$/i.test(e.rel)) return e.rel;
                                     return S.animes.find(a => a.episodes.length).episodes[0].rel; }""")
        pg.evaluate("(r) => { store.set('rate', 1); store.set('sublang', null); openPlayer(findEp(r)); }", rel)
        pg.wait_for_function("() => document.getElementById('vid').readyState >= 2", timeout=30000)
        pg.evaluate("() => { const v = document.getElementById('vid'); v.muted = true; v.play(); }"); pg.wait_for_timeout(400)
        pg.keyboard.press(">"); pg.wait_for_timeout(100)
        st = pg.evaluate("() => ({ r: V.playbackRate, osd: document.getElementById('pOsd').textContent, on: document.getElementById('pOsd').classList.contains('on'), b: document.getElementById('pRate').textContent })")
        verifie("> : un cran plus vite, affiche au milieu", st["r"] == 1.25 and st["on"] and st["osd"] == "Vitesse 1,25×" and st["b"] == "1,25×", st)
        pg.screenshot(path=os.path.join(OUT, "2-vitesse.png"))
        for _ in range(4): pg.keyboard.press("<")
        verifie("< : jusqu'a 0,75x sans faire le tour", pg.evaluate("() => V.playbackRate") == 0.75 and pg.evaluate("() => store.get('rate')") == 0.75)
        pg.keyboard.press(">")
        n = pg.evaluate("() => V.textTracks.length")
        if n:
            pg.wait_for_timeout(500)
            avant = pg.evaluate("() => stVoulue")
            pg.keyboard.press("c"); pg.wait_for_timeout(150)
            apres = pg.evaluate("() => ({ v: stVoulue, osd: document.getElementById('pOsd').textContent })")
            pg.keyboard.press("c"); pg.wait_for_timeout(150)
            retour = pg.evaluate("() => ({ v: stVoulue, osd: document.getElementById('pOsd').textContent, actif: [...V.textTracks].filter(t => t.mode !== 'disabled').length })")
            verifie("C eteint puis rallume les memes sous-titres", bool(avant) != bool(apres["v"]) and retour["v"] == avant and retour["actif"] == (1 if avant else 0) or (not avant and retour["v"] == "" and apres["v"]), (avant, apres, retour))
        else:
            pg.keyboard.press("c"); pg.wait_for_timeout(100)
            verifie("C sans sous-titres: le dit", "Pas de sous-titres" in pg.evaluate("() => document.getElementById('pOsd').textContent"))
        m0 = pg.evaluate("() => sortie().muted")
        pg.keyboard.press("m")
        verifie("M coupe ce qui sonne", pg.evaluate("() => sortie().muted") != m0)
        pg.keyboard.press("m")
        pg.keyboard.press("?"); pg.wait_for_timeout(200)
        verifie("? ouvre l'aide des raccourcis", pg.locator("#pAide").is_visible())
        pg.screenshot(path=os.path.join(OUT, "3-aide.png"))
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        verifie("Echap ferme l'aide, pas le lecteur", pg.locator("#pAide").is_hidden() and not pg.evaluate("() => P.hidden"))

        print("3. gestes")
        pg.evaluate("() => { V.playbackRate = 1; V.play(); poke(); }"); pg.wait_for_timeout(300)
        bx = pg.evaluate("() => { const r = P.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height * .45 }; }")
        pg.mouse.move(bx["x"], bx["y"]); pg.mouse.down(); pg.wait_for_timeout(700)
        pendant = pg.evaluate("() => ({ r: V.playbackRate, osd: document.getElementById('pOsd').textContent })")
        pg.screenshot(path=os.path.join(OUT, "4-appui-long.png"))
        pg.mouse.up(); pg.wait_for_timeout(500)
        apres = pg.evaluate("() => ({ r: V.playbackRate, pause: V.paused, garde: store.get('rate') })")
        verifie("appui long: 2x pendant", pendant["r"] == 2 and "2×" in pendant["osd"], pendant)
        verifie("lacher: vitesse d'avant, pas de pause, rien de retenu", apres["r"] == 1 and not apres["pause"] and apres["garde"] == 1, apres)
        # un clic normal met toujours en pause
        pg.mouse.click(bx["x"], bx["y"]); pg.wait_for_timeout(300)
        verifie("un clic simple met toujours en pause", pg.evaluate("() => V.paused"))
        pg.evaluate("() => V.play()"); pg.wait_for_timeout(200)

        cdp = ctx.new_cdp_session(pg)
        pg.evaluate("() => { const o = sortie(); o.muted = false; o.volume = .5; paintVol(); }")
        def touche(type, y):
            cdp.send("Input.dispatchTouchEvent", {"type": type, "touchPoints": [] if type == "touchEnd" else [{"x": bx["x"] + 200, "y": y}]})
        touche("touchStart", bx["y"]);
        for k in range(1, 9):
            touche("touchMove", bx["y"] - 15 * k); pg.wait_for_timeout(16)
        vol = pg.evaluate("() => ({ v: sortie().volume, osd: document.getElementById('pOsd').textContent })")
        touche("touchEnd", 0); pg.wait_for_timeout(500)
        verifie("glisser vers le haut au doigt: plus de volume, affiche", vol["v"] > .6 and vol["osd"].startswith("Volume"), vol)
        verifie("le glissement ne met pas en pause", not pg.evaluate("() => V.paused"))
        def tap(x, y, tenir=0):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
            if tenir: pg.wait_for_timeout(tenir)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        pg.evaluate("() => poke()")
        tap(bx["x"], bx["y"], 700); pg.wait_for_timeout(500)
        verifie("au doigt, lacher l'appui long ne met pas en pause", not pg.evaluate("() => V.paused") and pg.evaluate("() => V.playbackRate") == 1)
        pg.evaluate("() => poke()"); t0 = pg.evaluate("() => V.currentTime")
        droite = pg.evaluate("() => P.getBoundingClientRect().right") - 120
        tap(droite, bx["y"]); pg.wait_for_timeout(90); tap(droite, bx["y"]); pg.wait_for_timeout(500)
        verifie("double-tap a droite: toujours +10 s", pg.evaluate("() => V.currentTime") - t0 > 9 and not pg.evaluate("() => V.paused"))
        b.close()
    srv.shutdown()
finally:
    if INDEX_DEJA_LA: shutil.copy2(COPIE, CIBLE)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
