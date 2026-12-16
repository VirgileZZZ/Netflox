import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
b = Banc(8811); err=[]
with sync_playwright() as p:
    br = p.chromium.launch(channel="chrome", headless=True)
    ctx = br.new_context(**devices(p)["iphone13"]); pg = nouvelle_page(ctx, err, "in")
    charger(pg, b.url)
    pg.evaluate("() => { COMPTE.dispo=true; paintCompte(); ouvrirCompte(); }"); pg.wait_for_timeout(400)
    print(pg.evaluate("() => [...document.querySelectorAll('input,select,textarea')].filter(e=>e.getBoundingClientRect().width>0).map(e=>[e.tagName, e.id||e.name||e.type, getComputedStyle(e).fontSize])"))
    pg.evaluate("() => fermerCompte()")
    pg.evaluate("() => { S.view='docs'; S.docKey=null; render(); }"); pg.wait_for_timeout(300)
    print(pg.evaluate("() => [...document.querySelectorAll('input,select,textarea')].filter(e=>e.getBoundingClientRect().width>0).map(e=>[e.tagName, e.id||e.name||e.type, getComputedStyle(e).fontSize])"))
    br.close()
b.fin()
