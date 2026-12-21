"""Debug: cible du tap au centre du lecteur, sous-titres glisses, menu contextuel, zones du fil d'edits."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
from mobile_02_helpers import *
b = Banc(8804); err=[]
MUSH="mushoku-tensei-1080p-vostfr-multisub"
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    D = devices(p)
    for dev in ("iphone13", "pixel7"):
        print("=====", dev)
        ctx = br.new_context(**D[dev]); pg = nouvelle_page(ctx, err, dev); charger(pg, b.url)
        cdp = ctx.new_cdp_session(pg); W,H = pg.viewport_size["width"], pg.viewport_size["height"]
        pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(2500)
        pg.evaluate("""() => { window.__ev=[]; const V=document.getElementById('vid'); ['play','pause'].forEach(n=>V.addEventListener(n,()=>__ev.push(n)));
           document.getElementById('player').addEventListener('click', e=>__ev.push('clic:'+(e.target.id||e.target.className)), true); }""")
        print("elementFromPoint centre:", pg.evaluate(f"() => {{ const e=document.elementFromPoint({W/2},{H/2}); return e.tagName+'#'+e.id+'.'+e.className; }}"))
        print("etat:", etat_player(pg))
        for k in range(3):
            tap(pg, cdp, W/2, H/2); pg.wait_for_timeout(600)
            print("  tap centre", k, etat_player(pg), pg.evaluate("()=>__ev"))
        # vrais sous-titres: aller a un moment avec replique
        pg.evaluate("() => { store.set('sublang','fr'); }")
        pg.evaluate("() => { const V=document.getElementById('vid'); V.currentTime=60; V.play(); }"); pg.wait_for_timeout(2500)
        print("replique:", pg.evaluate("() => document.getElementById('pCues').textContent.slice(0,60)"), "pistes", pg.evaluate("() => [...document.getElementById('vid').textTracks].map(t=>t.language+':'+t.mode)"))
        pg.evaluate("() => { const c=document.getElementById('pCues'); if(!c.textContent) c.innerHTML='<div>Replique de test assez longue pour passer sur deux lignes</div>'; document.getElementById('vid').pause(); }")
        pg.wait_for_timeout(300)
        r0 = pg.evaluate("() => { const c=document.getElementById('pCues'); const r=c.getBoundingClientRect(); return [r.left,r.top,r.width,r.height, getComputedStyle(c).pointerEvents, document.elementFromPoint(r.left+r.width/2, r.top+r.height/2).id||document.elementFromPoint(r.left+r.width/2, r.top+r.height/2).className]; }")
        print("zone:", r0)
        cx, cy = r0[0]+r0[2]/2, r0[1]+r0[3]/2
        swipe(pg, cdp, cx, cy, cx-40, cy-250, steps=12); pg.wait_for_timeout(300)
        r1 = pg.evaluate("() => { const r=document.getElementById('pCues').getBoundingClientRect(); return [r.left,r.top,r.width,r.height]; }")
        print("apres glisser:", [round(x) for x in r1], "subpos", pg.evaluate("()=>store.get('subpos',null)"))
        pg.screenshot(path=os.path.join(OUT, f"debug-{dev}-cues.png"))
        pg.evaluate("() => closePlayer()")
        # menu contextuel : defiler la fiche, appui long
        pg.evaluate(f"() => {{ S.view='anime'; S.animeKey='{MUSH}'; render(); }}"); pg.wait_for_timeout(600)
        pg.evaluate("() => document.querySelector('.ep').scrollIntoView({block:'center'})"); pg.wait_for_timeout(500)
        pos = pg.evaluate("() => { const r=document.querySelector('.ep').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
        pg.evaluate("() => { window.__c=[]; ['contextmenu','click','touchstart','touchend'].forEach(n=>document.addEventListener(n,e=>__c.push(n),true)); }")
        longpress(pg, cdp, pos[0], pos[1], 1000); pg.wait_for_timeout(400)
        print("appui long (CDP):", pg.evaluate("() => __c"), "lecteur ouvert:", pg.evaluate("() => !document.getElementById('player').hidden"))
        pg.evaluate("() => closePlayer()"); pg.wait_for_timeout(300)
        # edits: zones de tap
        pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(2000)
        for nom, fx, fy in (("droite-milieu", .9, .5), ("gauche-milieu", .1, .5), ("droite-haut", .9, .3)):
            e = pg.evaluate(f"() => {{ const e=document.elementFromPoint({W*fx},{H*fy}); return e.tagName+'#'+e.id+'.'+String(e.className).slice(0,30); }}")
            i0 = pg.evaluate("()=>edCtx.i")
            tap(pg, cdp, W*fx, H*fy); pg.wait_for_timeout(1300)
            print("  edits tap", nom, "cible", e, "i", i0, "->", pg.evaluate("()=>edCtx.i"))
        ctx.close()
    br.close()
b.fin()
print("ERR", dict.fromkeys(err))
