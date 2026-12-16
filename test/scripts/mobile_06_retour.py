"""Le bouton retour du telephone (history) dans des parcours a vitesse humaine."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
from mobile_02_helpers import *
b = Banc(8807); err=[]
MUSH="mushoku-tensei-1080p-vostfr-multisub"

def etat(pg):
    return pg.evaluate("() => ({state: history.state && history.state.netflox, view: S.view, player: !document.getElementById('player').hidden, edits: !document.getElementById('edits').hidden, scan: !document.getElementById('scanview').hidden, doc: !document.getElementById('reader').hidden, url: location.href.slice(-12)})")

def compter_retours(pg, max_=30):
    n = 0
    log("   etat de depart:", etat(pg))
    while n < max_:
        before = pg.evaluate("() => location.href")
        pg.go_back(); pg.wait_for_timeout(350); n += 1
        e = None
        try: e = etat(pg)
        except Exception: e = "page quittee"
        if e == "page quittee" or pg.url.startswith("about:") or pg.url.rstrip("/") != b.url.rstrip("/"):
            log(f"   -> sorti de Netflox apres {n} retour(s)"); return n
        if n <= 4 or n % 5 == 0: log(f"   retour {n}:", e)
    log("   toujours dans Netflox apres", max_, "retours"); return n

with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    D = devices(p)
    for dev in ("pixel7",):
        for mode in ("croix", "systeme", "echap"):
            log(f"\n### parcours {mode} ({dev})")
            ctx = br.new_context(**D[dev]); pg = nouvelle_page(ctx, err, mode); charger(pg, b.url)
            cdp = ctx.new_cdp_session(pg); W = pg.viewport_size["width"]
            # accueil -> fiche (tap sur une tuile) -> episode -> ...
            pg.evaluate(f"() => {{ S.view='anime'; S.animeKey='{MUSH}'; render(); scrollTo(0,0); }}"); pg.wait_for_timeout(500)
            for cycle in range(3):
                pg.evaluate("() => document.querySelectorAll('.ep')[1].scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
                pos = pg.evaluate("() => { const r=document.querySelectorAll('.ep')[1].getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
                tap(pg, cdp, *pos); pg.wait_for_timeout(2500)
                if mode == "croix":
                    c = pg.evaluate("() => { const r=document.getElementById('pClose').getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2]; }")
                    pg.evaluate("() => poke()"); pg.wait_for_timeout(100)
                    tap(pg, cdp, *c)
                elif mode == "systeme": pg.go_back()
                else: pg.keyboard.press("Escape")
                pg.wait_for_timeout(900)
                log(f"  cycle {cycle+1} (ouvrir puis fermer par {mode}):", etat(pg))
            # edits
            pg.evaluate(f"() => openEdits('{MUSH}')"); pg.wait_for_timeout(1500)
            if mode == "croix": pg.evaluate("() => document.getElementById('edClose').click()")
            elif mode == "systeme": pg.go_back()
            else: pg.keyboard.press("Escape")
            pg.wait_for_timeout(900)
            log("  edits ouverts puis fermes:", etat(pg))
            # scans
            pg.evaluate("() => { const a=S.byKey.get('Kingdom'); const g=a.scanGroups[0]; openScan(chapSpec(a,g,g.chapters[0])); }"); pg.wait_for_timeout(1500)
            if mode == "croix": pg.evaluate("() => document.getElementById('svClose').click()")
            elif mode == "systeme": pg.go_back()
            else: pg.keyboard.press("Escape")
            pg.wait_for_timeout(900)
            log("  scans ouverts puis fermes:", etat(pg))
            # doc
            pg.evaluate(f"() => openDoc(S.byKey.get('{MUSH}').docs[0].rel)"); pg.wait_for_timeout(1500)
            if mode == "croix": pg.evaluate("() => document.getElementById('rClose').click()")
            elif mode == "systeme": pg.go_back()
            else: pg.keyboard.press("Escape")
            pg.wait_for_timeout(900)
            log("  document ouvert puis ferme:", etat(pg))
            log("  combien de retours pour quitter Netflox ?")
            compter_retours(pg)
            ctx.close()
    br.close()
b.fin()
log("ERR", dict.fromkeys(e[1]+e[2][:150] for e in err))
