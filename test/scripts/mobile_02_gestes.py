"""3: gestes tactiles reels (CDP Input.dispatchTouchEvent) dans le lecteur, le fil d'edits, la fiche."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
b = Banc(8803); err=[]
MUSH="mushoku-tensei-1080p-vostfr-multisub"

def tch(cdp, typ, pts):
    cdp.send("Input.dispatchTouchEvent", {"type": typ, "touchPoints": [{"x": x, "y": y, "id": i} for i,(x,y) in enumerate(pts)]})

def swipe(pg, cdp, x1, y1, x2, y2, steps=8, dt=16):
    tch(cdp, "touchStart", [(x1,y1)])
    for i in range(1, steps+1):
        tch(cdp, "touchMove", [(x1+(x2-x1)*i/steps, y1+(y2-y1)*i/steps)])
        pg.wait_for_timeout(dt)
    tch(cdp, "touchEnd", [])

def longpress(pg, cdp, x, y, ms=900):
    tch(cdp, "touchStart", [(x,y)]); pg.wait_for_timeout(ms); tch(cdp, "touchEnd", [])

def tap(pg, cdp, x, y):
    tch(cdp, "touchStart", [(x,y)]); pg.wait_for_timeout(40); tch(cdp, "touchEnd", [])

def log(*a): print(*a, flush=True)

def etat_player(pg):
    return pg.evaluate("""() => { const V=document.getElementById('vid'); return {paused:V.paused, t:Math.round(V.currentTime*10)/10, dur:Math.round(V.duration||0), rs:V.readyState,
      hide:document.getElementById('player').classList.contains('hide-ui'), full:!!document.fullscreenElement, err:!document.getElementById('pErr').hidden}; }""")

def section(nom, fn):
    log("\n###", nom)
    try: fn()
    except Exception as e: log("  EXCEPTION:", str(e)[:300])

with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    D = devices(p)
    for dev in ("iphone13", "pixel7"):
        log("\n================", dev)
        ctx = br.new_context(**D[dev])
        pg = nouvelle_page(ctx, err, dev)
        charger(pg, b.url)
        cdp = ctx.new_cdp_session(pg)
        vp = pg.viewport_size; W, H = vp["width"], vp["height"]
        pg.evaluate(f"() => {{ S.view='anime'; S.animeKey='{MUSH}'; render(); scrollTo(0,0); }}")
        pg.wait_for_timeout(800)

        def appui_long():
            pg.evaluate("() => { window.__ctx=0; document.addEventListener('contextmenu', e=>{window.__ctx++}, true); }")
            r = pg.evaluate("() => { const el=[...document.querySelectorAll('[data-play]')].find(e=>{const r=e.getBoundingClientRect(); return r.top>150 && r.bottom<innerHeight-20}); const r=el.getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2, el.dataset.play]; }")
            longpress(pg, cdp, r[0], r[1], 1000)
            pg.wait_for_timeout(400)
            res = pg.evaluate("() => ({contextmenuEvents: window.__ctx, ctxVisible: !document.getElementById('ctx')?.hidden, ctxId: !!document.getElementById('ctx'), playerOpen: !document.getElementById('player').hidden, sel: String(getSelection()).slice(0,40)})")
            log("  appui long sur episode:", res)
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-appui-long.png"))
        section("appui long episode", appui_long)

        def tap_episode():
            pg.evaluate("() => { try{fermerCtx()}catch(e){} }")
            r = pg.evaluate("() => { const el=[...document.querySelectorAll('[data-play]')].find(e=>{const r=e.getBoundingClientRect(); return r.top>150 && r.bottom<innerHeight-20}); const r=el.getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
            tap(pg, cdp, r[0], r[1]); pg.wait_for_timeout(2500)
            log("  tap episode -> lecteur ouvert:", pg.evaluate("() => !document.getElementById('player').hidden"), etat_player(pg))
        section("tap episode", tap_episode)

        def lecteur_taps():
            pg.evaluate("""() => { window.__ev=[]; const V=document.getElementById('vid');
              ['play','pause'].forEach(n=>V.addEventListener(n,()=>__ev.push(n)));
              document.addEventListener('fullscreenchange',()=>__ev.push('fs:'+!!document.fullscreenElement)); }""")
            log("  etat apres ouverture:", etat_player(pg))
            pg.wait_for_timeout(3500)
            log("  apres 3.5 s (UI doit etre cachee si lecture):", etat_player(pg))
            # tap sur le bouton Avancer pendant que l'UI est cachee
            pos = pg.evaluate("() => { const r=document.getElementById('pFwd').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
            t0 = etat_player(pg)["t"]
            tap(pg, cdp, *pos); pg.wait_for_timeout(500)
            log("  tap la ou est Avancer, UI cachee ->", etat_player(pg), "t avant", t0, "events", pg.evaluate("()=>__ev"))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-lecteur-apres-tap.png"))
            # tap centre
            pg.evaluate("()=>{__ev.length=0}")
            tap(pg, cdp, W/2, H/2); pg.wait_for_timeout(500)
            log("  tap centre video ->", etat_player(pg), pg.evaluate("()=>__ev"))
            # double tap
            pg.evaluate("()=>{__ev.length=0}")
            tap(pg, cdp, W/2, H/3); pg.wait_for_timeout(90); tap(pg, cdp, W/2, H/3); pg.wait_for_timeout(900)
            log("  double tap video ->", etat_player(pg), pg.evaluate("()=>__ev"))
        section("lecteur: taps / double tap", lecteur_taps)

        def scrub_doigt():
            pg.evaluate("() => { const V=document.getElementById('vid'); V.pause(); document.getElementById('player').classList.remove('hide-ui'); }")
            pg.wait_for_timeout(300)
            r = pg.evaluate("() => { const r=document.getElementById('scrub').getBoundingClientRect(); return [r.left, r.top+r.height/2, r.width]; }")
            x0, y, w = r
            before = etat_player(pg)
            swipe(pg, cdp, x0+w*0.1, y, x0+w*0.8, y, steps=12)
            pg.wait_for_timeout(1200)
            after = etat_player(pg)
            log(f"  scrub doigt 10%->80%: t {before['t']} -> {after['t']} / {after['dur']}  (attendu ~{round(after['dur']*0.8)})")
            # scrub en ecartant vers le haut/bas (glissement diagonal)
            swipe(pg, cdp, x0+w*0.5, y, x0+w*0.2, y-120, steps=10)
            pg.wait_for_timeout(800)
            log("  scrub diagonal ->", etat_player(pg), "scrollY", pg.evaluate("()=>scrollY"))
            # tap simple sur la barre
            tap(pg, cdp, x0+w*0.5, y); pg.wait_for_timeout(800)
            log("  tap barre 50% ->", etat_player(pg))
        section("scrub au doigt", scrub_doigt)

        def sous_titres():
            pg.evaluate("""() => { store.set('sublang','fr'); store.set('subpos', null); }""")
            # on force une replique visible dans la zone de sous-titres
            pg.evaluate("""() => { const c=document.getElementById('pCues'); c.hidden=false; c.innerHTML='<span>Une replique de test assez longue pour tenir sur deux lignes sur un petit ecran de telephone</span>'; }""")
            pg.wait_for_timeout(300)
            r0 = pg.evaluate("() => { const r=document.getElementById('pCues').getBoundingClientRect(); return [r.left,r.top,r.width,r.height]; }")
            log("  zone sous-titres avant:", [round(x) for x in r0])
            cx, cy = r0[0]+r0[2]/2, r0[1]+r0[3]/2
            swipe(pg, cdp, cx, cy, cx-40, cy-250, steps=12)
            pg.wait_for_timeout(300)
            r1 = pg.evaluate("() => { const r=document.getElementById('pCues').getBoundingClientRect(); return [r.left,r.top,r.width,r.height]; }")
            log("  apres glisser:", [round(x) for x in r1], "subpos", pg.evaluate("()=>store.get('subpos',null)"), "etat", etat_player(pg))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-sous-titres-deplaces.png"))
            # glisser jusque hors ecran en bas a droite
            swipe(pg, cdp, r1[0]+r1[2]/2, r1[1]+r1[3]/2, W-2, H-2, steps=10)
            r2 = pg.evaluate("() => { const r=document.getElementById('pCues').getBoundingClientRect(); return [r.left,r.top,r.right,r.bottom,innerWidth,innerHeight]; }")
            log("  glisser dans le coin bas droit:", [round(x) for x in r2])
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-sous-titres-coin.png"))
            # double tap sur sous-titres: remet en place
            c = [r2[0]+ (r2[2]-r2[0])/2, r2[1] + (r2[3]-r2[1])/2]
            tap(pg, cdp, *c); pg.wait_for_timeout(80); tap(pg, cdp, *c); pg.wait_for_timeout(500)
            log("  double tap sous-titres -> subpos", pg.evaluate("()=>store.get('subpos',null)"), "etat", etat_player(pg))
        section("sous-titres au doigt", sous_titres)

        def pinch():
            for nom, ouvrir in (("accueil", "() => { closePlayer(); S.view='home'; render(); }"), ):
                pg.evaluate(ouvrir); pg.wait_for_timeout(600)
                cdp.send("Input.synthesizePinchGesture", {"x": W/2, "y": H/2, "scaleFactor": 2.2, "relativeSpeed": 400, "gestureSourceType": "touch"})
                pg.wait_for_timeout(600)
                vv = pg.evaluate("() => ({scale: visualViewport.scale, sw: document.documentElement.scrollWidth, iw: innerWidth})")
                log("  pinch accueil:", vv)
                pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-pinch-accueil.png"))
            # pinch dans le lecteur
            pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(1500)
            cdp.send("Input.synthesizePinchGesture", {"x": W/2, "y": H/2, "scaleFactor": 2.5, "relativeSpeed": 400, "gestureSourceType": "touch"})
            pg.wait_for_timeout(600)
            log("  pinch lecteur:", pg.evaluate("() => ({scale: visualViewport.scale, ox: visualViewport.offsetLeft})"), etat_player(pg))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-pinch-lecteur.png"))
            # dezoomer: ne pas laisser un etat zoome
            cdp.send("Input.synthesizePinchGesture", {"x": W/2, "y": H/2, "scaleFactor": 0.3, "relativeSpeed": 400, "gestureSourceType": "touch"})
            pg.wait_for_timeout(500)
            log("  scale apres dezoom:", pg.evaluate("() => visualViewport.scale"))
            pg.evaluate("() => closePlayer()")
        section("pinch", pinch)

        def fil_edits():
            pg.evaluate(f"() => {{ openEdits('{MUSH}'); }}")
            # swipe pendant le chargement : immediatement
            def idx(): return pg.evaluate("() => ({i: edCtx && edCtx.i, n: edCtx && edCtx.list.length, scroll: Math.round(document.getElementById('edRail').scrollTop), h: document.getElementById('edRail').clientHeight})")
            log("  ouverture:", idx())
            swipe(pg, cdp, W/2, H*0.75, W/2, H*0.25, steps=6, dt=10)
            pg.wait_for_timeout(300); log("  apres swipe immediat:", idx())
            pg.wait_for_timeout(1200)
            for k in range(6):
                swipe(pg, cdp, W/2, H*0.8, W/2, H*0.2, steps=5, dt=8)
                pg.wait_for_timeout(120)
            pg.wait_for_timeout(1500); log("  apres 6 swipes rapides vers le haut:", idx())
            for k in range(8):
                swipe(pg, cdp, W/2, H*0.2, W/2, H*0.8, steps=5, dt=8)
                pg.wait_for_timeout(60)
            pg.wait_for_timeout(1500); log("  apres 8 swipes rapides vers le bas:", idx())
            st = pg.evaluate("""() => { const s=document.querySelectorAll('.ed-slide'); const v=[...document.querySelectorAll('.ed-slide video')]; return {slides:s.length, playing:v.filter(x=>!x.paused).length, loaded:v.filter(x=>x.src||x.currentSrc).length}; }""")
            log("  slides / videos en lecture / videos avec src:", st)
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-fil-apres-swipes.png"))
            # fling natif
            cdp.send("Input.synthesizeScrollGesture", {"x": W/2, "y": H/2, "yDistance": -1500, "speed": 5000, "gestureSourceType": "touch"})
            pg.wait_for_timeout(1500); log("  apres fling natif:", idx())
            cdp.send("Input.synthesizeScrollGesture", {"x": W/2, "y": H/2, "yDistance": 3000, "speed": 9000, "gestureSourceType": "touch"})
            pg.wait_for_timeout(1500); log("  apres fling inverse:", idx(), pg.evaluate("() => document.querySelectorAll('.ed-slide video').length"))
            # taps cotes: precedent/suivant
            i0 = idx()["i"]
            tap(pg, cdp, W*0.9, H*0.5); pg.wait_for_timeout(1200); i1 = idx()["i"]
            tap(pg, cdp, W*0.1, H*0.5); pg.wait_for_timeout(1200); i2 = idx()["i"]
            log(f"  tap bord droit: {i0}->{i1}, tap bord gauche: {i1}->{i2}")
            # scrub barre de progression des edits
            r = pg.evaluate("() => { const r=document.getElementById('edProgBar').getBoundingClientRect(); return [r.left,r.top,r.width,r.height]; }")
            log("  barre de progression edits:", [round(x) for x in r], "(hauteur = zone tactile)")
            swipe(pg, cdp, r[0]+r[2]*0.1, r[1]+r[3]/2, r[0]+r[2]*0.8, r[1]+r[3]/2, steps=10)
            pg.wait_for_timeout(500); log("  apres scrub barre edits:", idx())
        section("fil d'edits: swipes", fil_edits)

        def rotation():
            pg.evaluate("() => closeEdits()")
            pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(1500)
            pg.evaluate("() => { document.getElementById('vid').currentTime = 120; }"); pg.wait_for_timeout(800)
            for k in range(4):
                pg.set_viewport_size({"width": H, "height": W}); pg.wait_for_timeout(350)
                pg.set_viewport_size({"width": W, "height": H}); pg.wait_for_timeout(350)
            pg.set_viewport_size({"width": H, "height": W}); pg.wait_for_timeout(600)
            log("  lecteur apres 4 rotations (finit paysage):", etat_player(pg), pg.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:innerWidth, bodyOv:document.body.style.overflow})"))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-rotation-lecteur-paysage.png"))
            pg.evaluate("() => closePlayer()")
            pg.set_viewport_size({"width": W, "height": H})
            pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
            for k in range(3):
                pg.set_viewport_size({"width": H, "height": W}); pg.wait_for_timeout(500)
                pg.set_viewport_size({"width": W, "height": H}); pg.wait_for_timeout(500)
            pg.set_viewport_size({"width": H, "height": W}); pg.wait_for_timeout(900)
            log("  fil edits en paysage:", pg.evaluate("() => ({i:edCtx.i, scroll:Math.round(document.getElementById('edRail').scrollTop), h:document.getElementById('edRail').clientHeight, slideTop: Math.round(document.querySelectorAll('.ed-slide')[edCtx.i].getBoundingClientRect().top), sw:document.documentElement.scrollWidth, iw:innerWidth})"))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-rotation-edits-paysage.png"))
            pg.set_viewport_size({"width": W, "height": H}); pg.wait_for_timeout(900)
            log("  fil edits retour portrait:", pg.evaluate("() => ({i:edCtx.i, scroll:Math.round(document.getElementById('edRail').scrollTop), h:document.getElementById('edRail').clientHeight, slideTop: Math.round(document.querySelectorAll('.ed-slide')[edCtx.i].getBoundingClientRect().top)})"))
            pg.screenshot(path=os.path.join(OUT, f"geste-{dev}-rotation-edits-retour.png"))
            pg.evaluate("() => closeEdits()")
        section("rotation", rotation)
        ctx.close()
    br.close()
b.fin()
log("\nERREURS JS:"); [log(" ", e) for e in dict.fromkeys(err)]
