"""Le tap au centre de la video ne met pas en pause; un tap sur une commande cachee l'active-t-il?"""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
from mobile_02_helpers import *
b = Banc(8805); err=[]
MUSH="mushoku-tensei-1080p-vostfr-multisub"
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    D = devices(p)
    # bureau: clic souris au centre
    ctx = br.new_context(viewport={"width":1280,"height":720}); pg = nouvelle_page(ctx, err, "bureau"); charger(pg, b.url)
    pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(2500)
    print("bureau: avant", etat_player(pg))
    pg.mouse.click(640, 360); pg.wait_for_timeout(500)
    print("bureau: clic centre", etat_player(pg), "cible:", pg.evaluate("() => { const e=document.elementFromPoint(640,360); return e.className }"))
    pg.mouse.click(300, 200); pg.wait_for_timeout(500)
    print("bureau: clic ailleurs", etat_player(pg))
    ctx.close()
    for dev in ("iphone13", "pixel7"):
        ctx = br.new_context(**D[dev]); pg = nouvelle_page(ctx, err, dev); charger(pg, b.url)
        cdp = ctx.new_cdp_session(pg); W,H = pg.viewport_size["width"], pg.viewport_size["height"]
        pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(2500)
        pg.wait_for_timeout(3500)
        print(dev, "UI cachee:", etat_player(pg))
        # tap sur l'endroit de la croix (fermer) alors que l'UI est cachee
        pos = pg.evaluate("() => { const r=document.getElementById('pClose').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
        tap(pg, cdp, *pos); pg.wait_for_timeout(600)
        print(dev, "tap sur la croix cachee -> lecteur ferme:", pg.evaluate("() => document.getElementById('player').hidden"))
        if pg.evaluate("() => document.getElementById('player').hidden"):
            pg.evaluate(f"async () => {{ await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}"); pg.wait_for_timeout(6500)
        # tap sur Lecture/pause cache
        pos = pg.evaluate("() => { const r=document.getElementById('pPlay').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
        print(dev, "avant tap pPlay cache:", etat_player(pg))
        tap(pg, cdp, *pos); pg.wait_for_timeout(500)
        print(dev, "apres:", etat_player(pg))
        # tap en bas dans la zone plein ecran cache
        pg.wait_for_timeout(3600)
        pos = pg.evaluate("() => { const r=document.getElementById('pNext').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2, document.getElementById('pTitle').textContent]; }")
        print(dev, "avant tap Episode suivant cache:", pos[2])
        tap(pg, cdp, pos[0], pos[1]); pg.wait_for_timeout(2500)
        print(dev, "apres:", pg.evaluate("() => document.getElementById('pSub').textContent"))
        ctx.close()
    br.close()
b.fin()
print("ERR", dict.fromkeys(err))
