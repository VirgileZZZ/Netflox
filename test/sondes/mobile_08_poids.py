import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
b = Banc(8809); err=[]
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    ctx = br.new_context(**devices(p)["iphone13"]); pg = nouvelle_page(ctx, err, "poids")
    charger(pg, b.url); pg.wait_for_timeout(2500)
    r = pg.evaluate("() => performance.getEntriesByType('resource').map(e=>[e.name.replace(location.origin,'').slice(0,90), Math.round((e.transferSize||0)/1024), Math.round(e.duration)]).sort((a,b)=>b[1]-a[1]).slice(0,14)")
    for x in r: print(x)
    print(pg.evaluate("() => [...document.querySelectorAll('img')].slice(0,5).map(i=>[i.currentSrc.slice(-50), i.naturalWidth, i.clientWidth, i.loading])"))
    print("imgs lazy:", pg.evaluate("() => document.querySelectorAll('img[loading=lazy]').length + '/' + document.querySelectorAll('img').length"))
    br.close()
b.fin()
