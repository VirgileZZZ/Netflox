"""Lecteur de scans, page par page: un clic zoome a 200 % d'un coup (un second
rend la page entiere), la molette ne zoome plus — elle tourne la page quand la
page est entiere, une page par tour, et descend dans la page zoomee.
    python test/scripts/scans_zoom.py   (fausse bibliotheque, Chrome sans fenetre)"""
import os, shutil, sys, tempfile, threading
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PROJET, "outils"))
import partager
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""), flush=True)

T = tempfile.mkdtemp(prefix="netflox-scans-")
shutil.copy(os.path.join(PROJET, "index.html"), T)
for d in ("js", "css", "icones"): shutil.copytree(os.path.join(PROJET, d), os.path.join(T, d))
for chap in (1, 2):
    D = os.path.join(T, "videos", "serie-scan", "scan", "Chapter %d" % chap); os.makedirs(D)
    for n in range(1, 6):
        im = Image.new("RGB", (800, 1200), (40 + 30 * n, 30, 90)); dr = ImageDraw.Draw(im)
        dr.rectangle((60, 60, 740, 1140), outline=(255, 255, 255), width=8); dr.text((380, 580), "%d-%d" % (chap, n), fill=(255, 255, 255))
        im.save(os.path.join(D, "%d.jpg" % n), quality=80)
partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8798), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()

ETAT = "() => ({ page: svPage, zoom: svZoom, oy: Math.round(svOy) })"
def image(pg):
    r = pg.evaluate("() => { const r = document.querySelector('#svStage .sv-page img').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }")
    return {"x": r[0], "y": r[1], "w": r[2], "h": r[3]}

try:
  with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for nom, vue in (("PC", {"viewport": {"width": 1280, "height": 800}}),
                     ("telephone", {"viewport": {"width": 390, "height": 760}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2})):
        print("== " + nom)
        ctx = b.new_context(**vue)
        ctx.add_init_script("try { localStorage.setItem('ad2.svMode', JSON.stringify('page')); localStorage.setItem('ad2.svFit', JSON.stringify('width')); } catch(e) {}")
        pg = ctx.new_page(); erreurs = []; pg.on("pageerror", lambda e: erreurs.append(str(e)))
        pg.goto("http://127.0.0.1:8798/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length", timeout=30000)
        pg.evaluate("() => { const a = S.byKey.get('serie-scan'); const g = a.scanGroups[0]; openScan(chapSpec(a, g, g.chapters[0])); }")
        pg.wait_for_function("() => { const i = document.querySelector('#svStage .sv-page img'); return i && i.complete && i.naturalWidth; }", timeout=15000)
        pg.wait_for_timeout(400)
        verifie("le scan s'ouvre, page 1, page entiere", pg.evaluate(ETAT) == {"page": 0, "zoom": 1, "oy": 0}, pg.evaluate(ETAT))

        # 1. un clic sur la page: 200 % d'un coup, la ou on vise. Au doigt, un tap
        #    au centre montre ou cache les boutons (pas de souris pour les faire
        #    revenir), et c'est le double tap qui zoome.
        r = image(pg); cx, cy = r["x"] + r["w"] * 0.5, r["y"] + r["h"] * 0.3
        def zoomer():
            if nom == "PC": pg.mouse.click(cx, cy)
            else: pg.touchscreen.tap(cx, cy); pg.wait_for_timeout(120); pg.touchscreen.tap(cx, cy)
        if nom != "PC":
            cache = pg.evaluate("() => document.getElementById('scanview').classList.contains('hide-ui')")
            pg.touchscreen.tap(cx, cy); pg.wait_for_timeout(500)
            apres = pg.evaluate("() => document.getElementById('scanview').classList.contains('hide-ui')")
            verifie("un tap au centre: les boutons apparaissent ou s'en vont, sans zoom", apres != cache and pg.evaluate(ETAT)["zoom"] == 1,
                    (cache, apres, pg.evaluate(ETAT)))
            pg.wait_for_timeout(400)
        zoomer()
        pg.wait_for_timeout(300)
        e = pg.evaluate(ETAT)
        verifie("un clic (double tap au doigt): 200 % d'un coup", e["zoom"] == 2 and e["page"] == 0, e)
        r2 = image(pg)
        vise = (cx - r2["x"]) / r2["w"], (cy - r2["y"]) / r2["h"]
        verifie("le point vise reste sous le doigt", abs(vise[0] - 0.5) < 0.03 and abs(vise[1] - 0.3) < 0.03, [round(v, 3) for v in vise])
        pg.wait_for_timeout(700)                       # pas un double clic
        zoomer()
        pg.wait_for_timeout(300)
        verifie("encore une fois: la page entiere", pg.evaluate(ETAT)["zoom"] == 1, pg.evaluate(ETAT))

        if nom == "PC":
            # 2. la molette sur la page entiere: elle tourne, sans zoomer
            pg.wait_for_timeout(700)
            pg.mouse.move(cx, cy)
            pg.mouse.wheel(0, 100); pg.wait_for_timeout(450)
            e = pg.evaluate(ETAT)
            verifie("molette vers le bas: page suivante, pas de zoom", e["page"] == 1 and e["zoom"] == 1, e)
            for _ in range(6):                         # un tour rapide, d'un elan
                pg.mouse.wheel(0, 100); pg.wait_for_timeout(40)
            pg.wait_for_timeout(450)
            e = pg.evaluate(ETAT)
            verifie("un tour rapide: une seule page", e["page"] == 2, e)
            pg.mouse.wheel(0, -100); pg.wait_for_timeout(450)
            e = pg.evaluate(ETAT)
            verifie("molette vers le haut: page precedente", e["page"] == 1 and e["zoom"] == 1, e)
            for _ in range(8):                         # un pave tactile: petits pas
                pg.mouse.wheel(0, 8); pg.wait_for_timeout(16)
            pg.wait_for_timeout(450)
            verifie("pave tactile: une page aussi", pg.evaluate(ETAT)["page"] == 2, pg.evaluate(ETAT))

            # 3. zoomee: la molette descend dans la page
            r = image(pg); pg.mouse.click(r["x"] + r["w"] / 2, r["y"] + r["h"] * 0.2); pg.wait_for_timeout(300)
            avant = pg.evaluate(ETAT)
            pg.mouse.wheel(0, 150); pg.wait_for_timeout(300)
            apres = pg.evaluate(ETAT)
            verifie("zoomee: la molette descend dans la page", avant["zoom"] == 2 and apres["zoom"] == 2 and apres["oy"] < avant["oy"] and apres["page"] == avant["page"], [avant, apres])

            # 4. Ctrl + molette zoome toujours (et le pincement du pave tactile)
            pg.keyboard.press("0"); pg.wait_for_timeout(200)
            pg.keyboard.down("Control"); pg.mouse.wheel(0, -100); pg.keyboard.up("Control"); pg.wait_for_timeout(300)
            e = pg.evaluate(ETAT)
            verifie("Ctrl + molette: zoome", e["zoom"] > 1 and e["page"] == 2, e)
            pg.keyboard.press("0"); pg.wait_for_timeout(700)

            # 5. les bords tournent toujours la page
            pg.mouse.click(1280 * 0.95, 400); pg.wait_for_timeout(450)
            verifie("clic sur le bord droit: page suivante", pg.evaluate(ETAT)["page"] == 3, pg.evaluate(ETAT))

            # 6. plus de bouton Hauteur / Largeur: la page tient en hauteur, meme
            # avec un ancien reglage « largeur » encore enregistre
            e = pg.evaluate("""() => { const i = document.querySelector('#svStage .sv-page img').getBoundingClientRect(), s = document.getElementById('svStage');
                return { bouton: !!document.getElementById('svFit'), largeur: SV.classList.contains('fit-width'), tient: i.height <= s.clientHeight + 1 }; }""")
            verifie("plus de bouton Hauteur, la page tient en hauteur", e == {"bouton": False, "largeur": False, "tient": True}, e)
        # 7. le clic droit sur la page: le defilement, puis retour page par page
        if nom == "PC":
            pg.keyboard.press("0"); pg.wait_for_timeout(300)
            r = image(pg); pg.mouse.click(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2); pg.wait_for_timeout(300)   # zoomee avant
            p0 = pg.evaluate("() => svPage")
            r = image(pg); pg.mouse.click(r["x"] + r["w"] / 2, r["y"] + r["h"] / 2, button="right"); pg.wait_for_timeout(700)
            e = pg.evaluate("() => ({ mode: scanMode(), page: svPage, zoom: svZoom, bouton: document.getElementById('svMode').textContent, toast: document.body.innerText.includes('Mode défilement') })")
            verifie("clic droit: le mode defilement, a la meme page, sans le zoom", e["mode"] == "scroll" and e["page"] == p0 and e["zoom"] == 1 and e["bouton"] == "Défilement", e)
            verifie("un message le dit", e["toast"], e)
            # en defilement, le compteur suit la page lue, pas celle chargee en avance plus bas
            pg.evaluate("() => { const s = document.getElementById('svStage'); s.scrollTop = s.querySelector('[data-i=\"1\"]').offsetTop; }")
            pg.wait_for_timeout(600)
            verifie("defilement: le compteur suit la page lue", pg.evaluate("() => [svPage, document.getElementById('svCount').textContent]") == [1, "2 / 5"],
                    pg.evaluate("() => [svPage, document.getElementById('svCount').textContent]"))
            pg.mouse.click(640, 400, button="right"); pg.wait_for_timeout(700)
            e = pg.evaluate("() => ({ mode: scanMode(), page: svPage, zoom: svZoom })")
            verifie("un autre clic droit: page par page, a la page lue", e["mode"] == "page" and e["page"] == 1 and e["zoom"] == 1, e)
        else:
            e = pg.evaluate("""() => { const ev = new PointerEvent('contextmenu', { pointerType: 'touch', bubbles: true, cancelable: true });
                document.querySelector('#svStage .sv-page').dispatchEvent(ev); return { mode: scanMode(), annule: ev.defaultPrevented }; }""")
            verifie("appui long au doigt: rien ne bascule", e == {"mode": "page", "annule": False}, e)
        verifie("aucune erreur dans la page", not erreurs, erreurs[:3])
        ctx.close()
    b.close()
finally:
    srv.shutdown()
    shutil.rmtree(T, ignore_errors=True)
print()
print("TOUT EST BON" if ok else "DES ECHECS")
raise SystemExit(0 if ok else 1)
