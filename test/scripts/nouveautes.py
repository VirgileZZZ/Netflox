"""Parametres anti-spoiler, coche vu, bouton retour, PWA, raccourcis, fin de serie, page des comptes.
    python test/scripts/nouveautes.py   -> test/nouveautes/
1-6: vraie bibliotheque en lecture seule (envois au serveur bloques). 7: copie isolee."""
import json, os, shutil, sys, tempfile, threading, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\nouveautes"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8791), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8791/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 860})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    ctx.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(URL); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    cle = pg.evaluate("() => [...S.byKey.keys()].find(k => /death-note/i.test(k))")
    pg.evaluate("""(k) => { const a = S.byKey.get(k); for (const e of a.episodes) store.del('pg.' + e.rel);
                            marquerVu(a.episodes.slice(0, 3), true); S.view = 'anime'; S.animeKey = k; render(); }""", cle)
    pg.wait_for_timeout(800)

    print("1. parametres anti-spoiler (miniatures floutees et titres caches par defaut)")
    ETAT = "() => [...document.querySelectorAll('.ep')].slice(0, 6).map(el => ({ flou: !!el.querySelector('.epth.spoil'), titre: el.querySelector('.epinfo b').textContent }))"
    e0 = pg.evaluate(ETAT)
    verifie("par defaut: episodes 4+ floutes, titre « Episode N »", all(x["flou"] for x in e0[3:]) and not any(x["flou"] for x in e0[:3]) and e0[3]["titre"] == "Épisode 4", e0[3])
    pg.click("#btnReglages"); pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(OUT, "1-parametres.png"), clip={"x": 880, "y": 0, "width": 400, "height": 420})
    verifie("les deux allumes par defaut", pg.evaluate("() => [...document.querySelectorAll('[data-reglage]')].map(c => c.checked)") == [True, True])
    pg.keyboard.press("Escape"); pg.wait_for_timeout(1500)
    e1 = pg.evaluate(ETAT); print("   ", e1)
    verifie("episodes 1-3 (vus): nets, titres visibles", not any(x["flou"] for x in e1[:3]) and e1[0]["titre"] == e0[0]["titre"])
    verifie("episodes 4+ (apres le dernier vu): floutes, titre « Episode N »", all(x["flou"] for x in e1[3:]) and e1[3]["titre"] == "Épisode 4")
    pg.screenshot(path=os.path.join(OUT, "2-anti-spoiler.png"))

    print("2. pas de coche ronde sur les episodes (retiree: la pastille « Vu » suffit)")
    verifie("aucune coche ronde", pg.locator(".epvu").count() == 0)

    print("3. bouton retour")
    pg.evaluate("() => { S.view = 'home'; render(); }"); pg.wait_for_timeout(300)
    pg.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; render(); }", cle); pg.wait_for_timeout(300)
    pg.evaluate("(k) => openPlayer(S.byKey.get(k).episodes[0])", cle); pg.wait_for_timeout(1500)
    pg.go_back(); pg.wait_for_timeout(700)
    verifie("retour: le lecteur se ferme, on reste sur la fiche", pg.locator("#player").is_hidden() and pg.evaluate("() => S.view") == "anime")
    pg.go_back(); pg.wait_for_timeout(700)
    verifie("retour encore: l'accueil, et toujours sur Netflox", pg.evaluate("() => S.view") == "home" and "8791" in pg.url)
    pg.evaluate("(k) => openEdits(k)", cle); pg.wait_for_timeout(800)
    pg.go_back(); pg.wait_for_timeout(600)
    verifie("retour ferme aussi le fil d'edits", pg.locator("#edits").is_hidden())

    print("4. application installable")
    man = json.loads(urllib.request.urlopen(URL + "manifest.webmanifest").read())
    verifie("manifeste servi, icones 192 et 512", man["name"] == "Netflox" and {"192x192", "512x512"} <= {i["sizes"] for i in man["icons"]})
    for ic in ("icones/netflox-192.png", "icones/netflox-512.png", "sw.js"):
        verifie("%s servi" % ic, urllib.request.urlopen(URL + ic).status == 200)
    sw = pg.evaluate("async () => { const r = await Promise.race([navigator.serviceWorker.ready, new Promise(r => setTimeout(() => r(null), 6000))]); return !!(r && r.active); }")
    verifie("service worker actif", sw)

    print("5. raccourcis")
    pg.evaluate("(k) => openPlayer(S.byKey.get(k).episodes[0])", cle); pg.wait_for_timeout(1500)
    pg.evaluate("() => { document.getElementById('subMenu').hidden = false; }")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    verifie("Echap avec un menu ouvert: ferme le menu, pas le lecteur", pg.locator("#player").is_visible() and pg.evaluate("() => MENUS.every(m => document.querySelector(m).hidden)"))
    t0 = pg.evaluate("() => { V.pause(); return V.paused; }")
    pg.keyboard.press("Control+k"); pg.wait_for_timeout(300)
    verifie("Ctrl+K ne fait pas lecture/pause", pg.evaluate("() => V.paused") == t0)

    print("5b. jamais les commandes du navigateur")
    r = pg.evaluate("""async () => { V.controls = true; await new Promise(r => setTimeout(r, 50));
        const ev = new MouseEvent('contextmenu', { bubbles: true, cancelable: true }); V.dispatchEvent(ev);
        return { controls: V.controls, menu: ev.defaultPrevented,
                 css: getComputedStyle(V, '::-webkit-media-controls').display }; }""")
    verifie("« Afficher les commandes » annule, menu du navigateur bloque sur la video", r["controls"] is False and r["menu"] is True, r)

    print("6. fin de la serie")
    pg.evaluate("(k) => { const a = S.byKey.get(k); openPlayer(a.episodes[a.episodes.length - 1]); }", cle); pg.wait_for_timeout(1500)
    pg.evaluate("() => V.dispatchEvent(new Event('ended'))"); pg.wait_for_timeout(800)
    verifie("lecteur ferme, retour sur la fiche, message", pg.locator("#player").is_hidden() and pg.evaluate("() => S.view") == "anime"
             and "Fin de" in pg.locator("#toast").inner_text(), pg.locator("#toast").inner_text())
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))

print("7. page des comptes (copie isolee)")
VRAIE = partager.RACINE
T = tempfile.mkdtemp(prefix="netflox-admin-")
for f in ("index.html", "comptes.html"): shutil.copy(os.path.join(VRAIE, f), T)
shutil.copytree(os.path.join(VRAIE, "js"), os.path.join(T, "js")); shutil.copytree(os.path.join(VRAIE, "css"), os.path.join(T, "css")); shutil.copytree(os.path.join(VRAIE, "icones"), os.path.join(T, "icones"))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2, 3): open(os.path.join(S1, "serie-test_%d.mp4" % n), "wb").write(b"x")
partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8792), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8792/"
def req(chemin, d=None, entetes=None):
    r = urllib.request.Request(URL + chemin, data=json.dumps(d).encode() if d is not None else None, method="POST" if d is not None else "GET",
                               headers=dict({"Content-Type": "application/json"}, **(entetes or {})))
    try:
        rep = urllib.request.urlopen(r); return rep.status, None
    except urllib.error.HTTPError as e:
        return e.code, None
TUN = {"Cf-Connecting-Ip": "198.51.100.40"}
req("__compte/inscription", {"pseudo": "Lea", "mdp": "abcdefgh", "donnees": {"pg.serie-test/saison1/serie-test_1.mp4": {"t": 1400, "d": 1400, "done": True, "at": 1}, "inviteId": "leaidinvite01"}}, TUN)
req("__compte/inscription", {"pseudo": "Tom", "mdp": "abcdefgh", "donnees": {}}, TUN)
req("__noter", {"cible": "e:serie-test/saison1/serie-test_1.mp4", "note": 9, "invite": "leaidinvite01"}, TUN)
verifie("comptes.html refuse par le lien", req("comptes.html", entetes=TUN)[0] == 404)
verifie("/__admin refuse par le lien", req("__admin/liste", {}, TUN)[0] == 403)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 860}); pg.on("pageerror", lambda e: print("pageerror:", e)); pg.on("dialog", lambda d: d.accept())
    pg.goto(URL + "comptes.html"); pg.wait_for_selector(".compte"); pg.wait_for_timeout(400)
    verifie("les 2 comptes listes", pg.locator(".compte").count() == 2)
    pg.click('.compte:has-text("Lea")'); pg.wait_for_selector("#fMdp"); pg.wait_for_timeout(400)
    txt = pg.locator("#detail").inner_text()
    verifie("detail: ce qu'elle a vu et sa note", "Serie Test" in txt and "1 / 3 vus" in txt and "★ 9" in txt, txt[:160].replace("\n", " | "))
    pg.screenshot(path=os.path.join(OUT, "3-page-comptes.png"))
    pg.fill("#fMdp input", "nouveau1"); pg.click("#fMdp button"); pg.wait_for_timeout(600)
    verifie("nouveau mot de passe: l'ancien ne marche plus, le nouveau oui",
            req("__compte/connexion", {"pseudo": "Lea", "mdp": "abcdefgh"}, {"Cf-Connecting-Ip": "198.51.100.41"})[0] == 400 and
            req("__compte/connexion", {"pseudo": "Lea", "mdp": "nouveau1"}, {"Cf-Connecting-Ip": "198.51.100.41"})[0] == 200)
    pg.click('.compte:has-text("Tom")'); pg.wait_for_selector("#bSuppr"); pg.click("#bSuppr"); pg.wait_for_timeout(300)
    verifie("suppression: un premier clic ne fait que demander confirmation", pg.locator(".compte").count() == 2 and "Confirmer" in pg.inner_text("#bSuppr"))
    pg.click("#bGarder"); pg.wait_for_timeout(200)
    verifie("Annuler desarme le bouton", pg.inner_text("#bSuppr") == "Supprimer le compte" and pg.locator(".compte").count() == 2)
    pg.click("#bSuppr"); pg.wait_for_timeout(200); pg.click("#bSuppr"); pg.wait_for_timeout(700)
    verifie("suppression: une copie gardee dans comptes/supprimes", pg.locator(".compte").count() == 1 and len(os.listdir(os.path.join(T, "comptes", "supprimes"))) == 1)
    b.close()
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
