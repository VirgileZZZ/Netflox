import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mobile_common import *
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

