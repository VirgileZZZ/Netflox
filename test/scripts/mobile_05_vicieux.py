"""4+5: cas vicieux. Chaque scenario a son contexte; les erreurs JS sont attribuees au scenario."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
from mobile_02_helpers import *
b = Banc(8806)
MUSH="mushoku-tensei-1080p-vostfr-multisub"
ERR = {}
def run_scn(nom, fn, br, dev, init=None, **ctxextra):
    log("\n###", nom, "|", dev["_nom"])
    args = {k: v for k, v in dev.items() if k != "_nom"}; args.update(ctxextra)
    ctx = br.new_context(**args)
    err = []
    pg = nouvelle_page(ctx, err, nom)
    if init: pg.add_init_script(init)
    try:
        fn(ctx, pg)
    except Exception as e:
        log("  EXCEPTION:", str(e)[:400])
    ERR[(nom, dev["_nom"])] = list(dict.fromkeys(e[1]+": "+e[2] for e in err))
    for e in ERR[(nom, dev["_nom"])]: log("  [JS]", e[:250])
    try: ctx.close()
    except Exception: pass

def hist(pg): return pg.evaluate("() => ({len: history.length, state: history.state && history.state.netflox, url: location.pathname+location.hash})")
def over(pg): return pg.evaluate("() => ({ov: document.body.style.overflow, sw: document.documentElement.scrollWidth, iw: innerWidth, player: !document.getElementById('player').hidden, edits: !document.getElementById('edits').hidden})")

def aller_fiche(pg):
    pg.evaluate(f"() => {{ S.view='anime'; S.animeKey='{MUSH}'; render(); scrollTo(0,0); }}"); pg.wait_for_timeout(500)

def s_ouvrir_fermer(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    h0 = hist(pg); log("  historique initial", h0)
    for k in range(10):
        pg.evaluate(f"() => openPlayer(S.byKey.get('{MUSH}').episodes[{k%3}])"); pg.wait_for_timeout(60)
        pg.evaluate("() => closePlayer()"); pg.wait_for_timeout(60)
    pg.wait_for_timeout(1200)
    log("  apres 10 ouvrir/fermer (JS):", hist(pg), over(pg))
    log("  src residuel:", pg.evaluate("() => ({src: document.getElementById('vid').getAttribute('src'), paused: document.getElementById('vid').paused, aud: !document.getElementById('altAud').paused})"))
    # sans attendre du tout
    pg.evaluate(f"() => {{ for (let k=0;k<10;k++){{ openPlayer(S.byKey.get('{MUSH}').episodes[k%4]); closePlayer(); }} }}"); pg.wait_for_timeout(1500)
    log("  apres 10 ouvrir/fermer synchrones:", hist(pg), over(pg))
    # au doigt: taper un episode et la croix
    cdp = ctx.new_cdp_session(pg)
    W = pg.viewport_size["width"]
    for k in range(10):
        pg.evaluate("() => document.querySelector('.ep').scrollIntoView({block:'center'})"); pg.wait_for_timeout(120)
        pos = pg.evaluate("() => { const r=document.querySelector('.ep').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
        tap(pg, cdp, *pos); pg.wait_for_timeout(250)
        c = pg.evaluate("() => { const r=document.getElementById('pClose').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
        tap(pg, cdp, *c); pg.wait_for_timeout(250)
    pg.wait_for_timeout(1200)
    log("  apres 10 x (tap episode, tap croix):", hist(pg), over(pg))
    # historique: combien de retours faut-il pour sortir ?
    for k in range(4):
        pg.go_back(); pg.wait_for_timeout(500)
        log(f"  retour {k+1}:", hist(pg), "vue", pg.evaluate("() => S.view"), over(pg)["player"])

def s_changer_pendant_chargement(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    cdp = ctx.new_cdp_session(pg)
    cdp.send("Network.enable"); cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 500, "downloadThroughput": 150*1024, "uploadThroughput": 50*1024})
    pg.evaluate(f"() => {{ openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(100)
    pg.evaluate(f"() => {{ openPlayer(S.byKey.get('{MUSH}').episodes[2]); }}"); pg.wait_for_timeout(100)
    pg.evaluate(f"() => {{ openPlayer(S.byKey.get('{MUSH}').episodes[3]); }}")
    pg.wait_for_timeout(1500)
    log("  titre/sous-titre apres 3 ouvertures:", pg.evaluate("() => [document.getElementById('pSub').textContent, S.current.title, document.getElementById('vid').currentSrc.slice(-40)]"), hist(pg))
    cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
    pg.wait_for_timeout(5000)
    log("  apres retour reseau normal:", pg.evaluate("() => [document.getElementById('pSub').textContent, document.getElementById('vid').currentSrc.slice(-40), document.getElementById('vid').paused, document.getElementById('vid').readyState, !document.getElementById('pErr').hidden]"))
    # next rapide: tap Episode suivant 5 fois
    for k in range(5): pg.evaluate("() => document.getElementById('pNext').click()")
    pg.wait_for_timeout(4000)
    log("  apres 5 clics rapides sur Suivant:", pg.evaluate("() => [document.getElementById('pSub').textContent, S.current.idx, document.getElementById('vid').readyState, document.getElementById('vid').paused]"))

def s_retour_edits(ctx, pg):
    charger(pg, b.url)
    h0 = hist(pg)
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
    log("  edits ouverts:", hist(pg), over(pg)["edits"])
    pg.go_back(); pg.wait_for_timeout(800)
    log("  go_back -> edits ferme?", not over(pg)["edits"], hist(pg))
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1000)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(800)
    log("  Echap -> edits ferme?", not over(pg)["edits"], hist(pg))
    pg.go_back(); pg.wait_for_timeout(800)
    log("  go_back apres Echap:", hist(pg), pg.url)
    # croix de fermeture
    pg.goto(b.url); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 5"); pg.wait_for_timeout(600)
    pg.evaluate(f"() => {{ S.view='anime'; S.animeKey='{MUSH}'; render(); }}"); pg.wait_for_timeout(300)
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1000)
    pg.evaluate("() => document.getElementById('edClose').click()"); pg.wait_for_timeout(600)
    log("  croix -> ", over(pg)["edits"], hist(pg))
    pg.go_back(); pg.wait_for_timeout(600); log("  go_back ->", pg.evaluate("() => S.view"), hist(pg))
    pg.go_back(); pg.wait_for_timeout(1000); log("  go_back ->", pg.url)

def s_ctx_defilement(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    cdp = ctx.new_cdp_session(pg); H = pg.viewport_size["height"]; W = pg.viewport_size["width"]
    pg.evaluate("() => document.querySelectorAll('.ep')[3].scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
    pg.evaluate("""() => { const el=document.querySelectorAll('.ep')[3]; const r=el.getBoundingClientRect(); el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:r.left+60,clientY:r.top+20})); }""")
    pg.wait_for_timeout(300)
    log("  menu ouvert:", pg.evaluate("() => !CTX.hidden"))
    swipe(pg, cdp, W/2, H*0.8, W/2, H*0.3, steps=8); pg.wait_for_timeout(600)
    log("  apres defilement:", "menu ferme" if pg.evaluate("() => CTX.hidden") else "MENU TOUJOURS OUVERT", "scrollY", pg.evaluate("() => scrollY"))
    # menu ouvert puis tap hors menu
    pg.evaluate("""() => { const el=document.querySelectorAll('.ep')[3]; el.scrollIntoView({block:'center'}); const r=el.getBoundingClientRect(); el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:r.left+60,clientY:r.top+20})); }""")
    pg.wait_for_timeout(300)
    log("  menu rouvert:", pg.evaluate("() => !CTX.hidden"), hist(pg))
    pg.go_back(); pg.wait_for_timeout(500)
    log("  retour -> menu ferme?", pg.evaluate("() => CTX.hidden"), "vue", pg.evaluate("() => S.view"))
    # le menu en bas de fiche, tout contre le bord
    pg.evaluate("() => window.scrollTo(0, document.body.scrollHeight)"); pg.wait_for_timeout(300)
    pg.evaluate("""() => { const els=[...document.querySelectorAll('.ep')]; const el=els[els.length-1]; const r=el.getBoundingClientRect(); el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:innerWidth-5,clientY:innerHeight-5})); }""")
    pg.wait_for_timeout(300)
    log("  menu au coin bas-droit:", pg.evaluate("() => { const r=CTX.getBoundingClientRect(); return [Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom), innerWidth, innerHeight]; }"))
    pg.screenshot(path=os.path.join(OUT, "vicieux-ctx-coin.png"))

def s_double_tap_lecture(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    cdp = ctx.new_cdp_session(pg)
    pg.evaluate("() => document.querySelectorAll('.ep')[1].scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
    pos = pg.evaluate("() => { const r=document.querySelectorAll('.ep')[1].getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
    h0 = hist(pg)
    tap(pg, cdp, *pos); pg.wait_for_timeout(60); tap(pg, cdp, *pos); pg.wait_for_timeout(2500)
    log("  double tap sur episode:", hist(pg), "history.len avant", h0["len"], over(pg), pg.evaluate("() => [S.current.idx, document.getElementById('vid').paused]"))
    # double tap sur Lecture/pause
    c = pg.evaluate("() => { const r=document.getElementById('pPlay').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
    pg.evaluate("() => poke && poke()")
    for k in range(3):
        tap(pg, cdp, *c); pg.wait_for_timeout(50); tap(pg, cdp, *c); pg.wait_for_timeout(400)
        log(f"  double tap Lecture #{k}:", etat_player(pg))
    # tap vite sur plein ecran
    f = pg.evaluate("() => { const r=document.getElementById('pFull').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
    tap(pg, cdp, *f); pg.wait_for_timeout(50); tap(pg, cdp, *f); pg.wait_for_timeout(800)
    log("  double tap plein ecran:", etat_player(pg))
    pg.evaluate("() => closePlayer()"); pg.wait_for_timeout(500)
    log("  apres fermeture:", etat_player(pg), over(pg), hist(pg))

def s_spoilers(ctx, pg):
    charger(pg, b.url)
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
    for k in range(20):
        pg.evaluate("() => document.getElementById('edSpoil').click()")
        if k % 5 == 0: pg.wait_for_timeout(20)
    pg.wait_for_timeout(1500)
    log("  apres 20 bascules:", pg.evaluate("() => [document.getElementById('edSpoil').getAttribute('aria-pressed'), document.getElementById('edSpoilTxt').textContent, document.getElementById('edCount').textContent, document.querySelectorAll('.ed-slide').length, edCtx.i, edSpoilsVisibles]"))
    cdp = ctx.new_cdp_session(pg)
    r = pg.evaluate("() => { const r=document.getElementById('edSpoil').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
    for k in range(20):
        tap(pg, cdp, *r); pg.wait_for_timeout(30)
    pg.wait_for_timeout(1500)
    log("  apres 20 taps rapides:", pg.evaluate("() => [document.getElementById('edSpoil').getAttribute('aria-pressed'), document.getElementById('edSpoilTxt').textContent, document.getElementById('edCount').textContent, document.querySelectorAll('.ed-slide').length, edCtx.i, document.querySelectorAll('.ed-slide video').length, [...document.querySelectorAll('.ed-slide video')].filter(v=>!v.paused).length]"))

RECH = ["<script>alert(1)</script>", '"><img src=x onerror=alert(1)>', "\\", "(((", ".*", "%", "😀🎌🍥", "ｱﾆﾒ", "مرحبا", "a"*500, "é"*500, "\u0000\u202e test", "'; DROP TABLE--", "   ", "/", "[", "$&"]
def s_recherche(ctx, pg):
    charger(pg, b.url)
    dialogs = []
    pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    q = pg.locator("#q")
    for t in RECH:
        q.fill(t); pg.wait_for_timeout(400)
        m = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, titre: document.querySelector('.pagehead h1, .pagehead h2, h1, h2')?.textContent.slice(0,60), n: document.querySelectorAll('.tile').length, vue: S.view})")
        flag = "DEBORD" if m["sw"] > m["iw"] else "ok"
        log(f"  recherche {t[:20]!r:28} len={len(t):3} -> {flag} tuiles={m['n']} vue={m['vue']} titre={m['titre']!r}")
        if flag != "ok" or len(t) == 500:
            pg.screenshot(path=os.path.join(OUT, f"vicieux-recherche-{len(t)}-{abs(hash(t))%1000}.png"))
    log("  dialogues JS declenches (XSS):", dialogs)
    # recherche rapide lettre par lettre au doigt
    q.fill(""); q.press_sequentially("mushoku tensei", delay=10); pg.wait_for_timeout(500)
    log("  frappe rapide ->", pg.evaluate("() => [S.query, document.querySelectorAll('.tile').length]"))

def s_resize(ctx, pg):
    charger(pg, b.url)
    import itertools
    sizes = [(390,664),(844,390),(320,568),(280,653),(768,1024),(1024,768),(375,667),(667,375),(412,839),(360,640),(200,300),(1280,720)]
    for scn, js in (("accueil","() => {S.view='home';render()}"), ("fiche", f"() => {{S.view='anime';S.animeKey='{MUSH}';render()}}"), ("lecteur", f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"), ("edits", f"() => {{ closePlayer(); openEdits('{MUSH}'); }}"), ("ctx", f"() => {{ closeEdits(); S.view='anime'; S.animeKey='{MUSH}'; render(); const e=S.byKey.get('{MUSH}').episodes[2]; ouvrirCtx(e, 100, 300); }}")):
        pg.evaluate(js); pg.wait_for_timeout(1000)
        for i in range(36):
            w, h = sizes[i % len(sizes)]
            pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(25)
        pg.wait_for_timeout(700)
        m = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: innerWidth, ih: innerHeight})")
        log(f"  resize en boucle sur {scn}: {m}", "DEBORD" if m["sw"] > m["iw"] else "ok", "| ctx ouvert:", pg.evaluate("() => !CTX.hidden"))
    pg.screenshot(path=os.path.join(OUT, "vicieux-resize-fin.png"))

STORAGE_PLEIN = """
Storage.prototype.setItem = function(){ throw new DOMException('The quota has been exceeded.', 'QuotaExceededError'); };
"""
STORAGE_MORT = """
Object.defineProperty(window, 'localStorage', { get(){ throw new DOMException('denied', 'SecurityError'); } });
Object.defineProperty(window, 'sessionStorage', { get(){ throw new DOMException('denied', 'SecurityError'); } });
"""
STORAGE_LIT_MAL = """
Storage.prototype.getItem = function(){ throw new DOMException('denied', 'SecurityError'); };
Storage.prototype.setItem = function(){ throw new DOMException('denied', 'SecurityError'); };
Storage.prototype.removeItem = function(){ throw new DOMException('denied', 'SecurityError'); };
"""
def s_storage(ctx, pg):
    charger(pg, b.url)
    log("  accueil affiche:", pg.evaluate("() => [S.animes.length, document.querySelectorAll('.tile').length, S.view]"))
    aller_fiche(pg)
    pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(2500)
    pg.evaluate("() => { document.getElementById('vid').currentTime = 50; }"); pg.wait_for_timeout(1200)
    log("  lecteur:", etat_player(pg))
    pg.evaluate("() => closePlayer()"); pg.wait_for_timeout(500)
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
    pg.evaluate("() => document.getElementById('edSpoil').click(); document.getElementById('edJaime').click()"); pg.wait_for_timeout(500)
    pg.evaluate("() => closeEdits()")
    pg.evaluate("() => { COMPTE.dispo=true; paintCompte(); ouvrirCompte(); }"); pg.wait_for_timeout(400)
    pg.evaluate("() => fermerCompte()")
    log("  fin, vue:", pg.evaluate("() => S.view"), over(pg))

def s_hors_ligne(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(3000)
    log("  en lecture:", etat_player(pg))
    ctx.set_offline(True); pg.wait_for_timeout(500)
    pg.evaluate("() => { document.getElementById('vid').currentTime = 700; }"); pg.wait_for_timeout(5000)
    log("  hors ligne apres saut a 700s:", etat_player(pg), "message:", pg.evaluate("() => document.getElementById('pErrBox').textContent.slice(0,120)"))
    pg.screenshot(path=os.path.join(OUT, "vicieux-hors-ligne-lecteur.png"))
    ctx.set_offline(False); pg.wait_for_timeout(500)
    pg.evaluate("() => { const V=document.getElementById('vid'); V.currentTime = 705; V.play(); }"); pg.wait_for_timeout(4000)
    log("  retour en ligne:", etat_player(pg))
    pg.evaluate("() => closePlayer()")
    # fil d'edits hors ligne
    ctx.set_offline(True)
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(2500)
    log("  edits hors ligne:", pg.evaluate("() => ({open: !document.getElementById('edits').hidden, err: document.querySelectorAll('.ed-slide .ed-err, .ed-erreur, .ed-slide.err').length, playing: [...document.querySelectorAll('.ed-slide video')].filter(v=>!v.paused).length})"))
    pg.screenshot(path=os.path.join(OUT, "vicieux-hors-ligne-edits.png"))
    for k in range(4):
        pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(200)
    ctx.set_offline(False); pg.wait_for_timeout(2500)
    log("  edits retour en ligne:", pg.evaluate("() => [edCtx.i, [...document.querySelectorAll('.ed-slide video')].filter(v=>!v.paused).length]"))
    pg.evaluate("() => closeEdits()")
    # navigation hors ligne: recharger la page
    ctx.set_offline(True)
    try: pg.reload(timeout=8000)
    except Exception as e: log("  reload hors ligne:", str(e)[:100])
    ctx.set_offline(False)

def s_visibilite(ctx, pg):
    charger(pg, b.url); aller_fiche(pg)
    pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(3000)
    pg.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,get:()=>true}); Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>'hidden'}); document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('pagehide')); window.dispatchEvent(new Event('blur')); }""")
    pg.wait_for_timeout(1500)
    log("  onglet cache, lecteur:", etat_player(pg), "(la lecture continue en fond? = comportement navigateur)")
    pg.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,get:()=>false}); Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>'visible'}); document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus')); }""")
    pg.wait_for_timeout(800)
    log("  retour visible:", etat_player(pg))
    pg.evaluate("() => closePlayer()")
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(2000)
    pg.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,get:()=>true}); document.dispatchEvent(new Event('visibilitychange')); }""")
    pg.wait_for_timeout(1000)
    log("  edits onglet cache: videos en lecture =", pg.evaluate("() => [...document.querySelectorAll('.ed-slide video')].filter(v=>!v.paused).length"))
    pg.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,get:()=>false}); document.dispatchEvent(new Event('visibilitychange')); }""")
    pg.wait_for_timeout(1000)
    log("  edits visible a nouveau: videos en lecture =", pg.evaluate("() => [...document.querySelectorAll('.ed-slide video')].filter(v=>!v.paused).length"))
    # fermeture brutale de la page pendant la lecture: pagehide, progression sauvee?
    pg.evaluate("() => closeEdits()")

def s_schema(ctx, pg):
    charger(pg, b.url)
    for scheme in ("dark", "light"):
        pg.emulate_media(color_scheme=scheme, reduced_motion="no-preference"); pg.wait_for_timeout(500)
        pg.evaluate("() => { S.view='home'; render(); scrollTo(0,0); }"); pg.wait_for_timeout(400)
        c = pg.evaluate("() => ({bg: getComputedStyle(document.body).backgroundColor, fg: getComputedStyle(document.body).color, scheme: getComputedStyle(document.documentElement).colorScheme})")
        log(f"  {scheme}:", c)
        pg.screenshot(path=os.path.join(OUT, f"vicieux-schema-{scheme}.png"))
        pg.evaluate("() => { COMPTE.dispo=true; paintCompte(); ouvrirCompte(); }"); pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(OUT, f"vicieux-schema-{scheme}-compte.png")); pg.evaluate("() => fermerCompte()")
    pg.emulate_media(reduced_motion="reduce"); pg.wait_for_timeout(300)
    anim = pg.evaluate("""() => { let n=0, long=[]; for (const el of document.querySelectorAll('*')) { const cs=getComputedStyle(el); const d=parseFloat(cs.animationDuration)||0, t=parseFloat(cs.transitionDuration)||0; if (d>0.05||t>0.05) { n++; if(long.length<8) long.push(el.tagName+'.'+String(el.className).slice(0,25)+' a='+cs.animationDuration+' t='+cs.transitionDuration); } } return {n, long}; }""")
    log("  reduced-motion: elements encore animes >50ms:", anim)
    pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(1500)
    log("  reduced-motion lecteur ok:", etat_player(pg))
    pg.evaluate("() => closePlayer()")
    # edits: defilement lisse force par JS ?
    pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
    log("  reduced-motion edits scroll-behavior:", pg.evaluate("() => getComputedStyle(document.getElementById('edRail')).scrollBehavior"))
    pg.evaluate("() => closeEdits()")

SCN = [("ouvrir-fermer", s_ouvrir_fermer, None), ("changer-pendant-chargement", s_changer_pendant_chargement, None),
       ("retour-edits", s_retour_edits, None), ("ctx-defilement", s_ctx_defilement, None), ("double-tap", s_double_tap_lecture, None),
       ("spoilers", s_spoilers, None), ("recherche", s_recherche, None), ("resize", s_resize, None),
       ("storage-plein", s_storage, STORAGE_PLEIN), ("storage-mort", s_storage, STORAGE_MORT), ("storage-lit-mal", s_storage, STORAGE_LIT_MAL),
       ("hors-ligne", s_hors_ligne, None), ("visibilite", s_visibilite, None), ("schema-couleur", s_schema, None)]

if __name__ == "__main__":
    only = sys.argv[1:]
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        D = devices(p)
        for dn in ("iphone13", "pixel7", "mini280"):
            dev = dict(D[dn]); dev["_nom"] = dn
            for nom, fn, init in SCN:
                if only and nom not in only: continue
                if dn == "mini280" and nom not in ("recherche", "resize", "ouvrir-fermer", "ctx-defilement"): continue
                if dn == "pixel7" and nom in ("storage-plein", "storage-mort", "storage-lit-mal", "schema-couleur", "visibilite", "hors-ligne", "recherche", "resize"): continue
                run_scn(nom, fn, br, dev, init)
        br.close()
    b.fin()
    log("\n====== RECAP ERREURS JS ======")
    for k, v in ERR.items():
        if v: log(k, v)
