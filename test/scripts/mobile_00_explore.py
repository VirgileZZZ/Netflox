import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
b = Banc(8801); err=[]
try:
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        ctx = br.new_context(**devices(p)["iphone13"])
        pg = nouvelle_page(ctx, err, "x")
        charger(pg, b.url)
        print(pg.evaluate("""() => S.animes.filter(a=>a.scanGroups.length||a.docs.length).map(a=>[a.key,a.docs.slice(0,2).map(d=>d.rel),a.scanGroups.map(g=>[g.key,g.chapters.length,g.chapters[0].id||g.chapters[0].key||Object.keys(g.chapters[0)].join()])])""".replace("Object.keys(g.chapters[0)]","Object.keys(g.chapters[0])")))
        print(pg.evaluate("() => [COMPTE.dispo, S.peutNoter, S.shared, typeof findChapter]"))
        print(pg.evaluate("() => S.animes.find(a=>/mushoku/.test(a.key)).episodes.slice(0,2).map(e=>[e.rel,e.idx,e.title])"))
        br.close()
finally:
    b.fin()
print(err)
