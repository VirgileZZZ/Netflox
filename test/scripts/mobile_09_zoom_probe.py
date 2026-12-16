import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
b = Banc(8810); err=[]
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    for dn in ("se320",):
      for mode in ("fs200", "zoom150", "zoom200"):
        ctx = br.new_context(**devices(p)[dn]); pg = nouvelle_page(ctx, err, "z")
        charger(pg, b.url)
        css = {"fs200":"html{font-size:200% !important}", "zoom150":"html{zoom:1.5}", "zoom200":"html{zoom:2}"}[mode]
        for vue in ("home", "anime"):
            pg.evaluate("() => { S.view='home'; render(); }")
            pg.add_style_tag(content=css) if vue=="home" and mode else None
            pg.evaluate(f"() => {{ S.view='{vue}'; S.animeKey='mushoku-tensei-1080p-vostfr-multisub'; render(); scrollTo(0,0); }}"); pg.wait_for_timeout(700)
            r = pg.evaluate("""() => { const iw=innerWidth; const out=[]; for (const el of document.querySelectorAll('body *')) { const r=el.getBoundingClientRect(); if (r.width>0 && r.right>iw+2 && !el.closest('.rail,.row,.tnav,[hidden],.hero-bg')) out.push(el.tagName+'.'+String(el.className).slice(0,30)+' '+Math.round(r.right)); } return {iw, sw:document.documentElement.scrollWidth, fs:getComputedStyle(document.querySelector('.tname, .ep b, h1')||document.body).fontSize, out: out.slice(0,8)}; }""")
            print(dn, mode, vue, r)
            pg.screenshot(path=os.path.join(OUT, f"zoomprobe-{dn}-{mode}-{vue}.png"))
        ctx.close()
    br.close()
b.fin()
