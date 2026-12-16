"""1+2: debordements, cibles tactiles, elements hors ecran, pour chaque appareil et chaque vue."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
err=[]
MUSH="mushoku-tensei-1080p-vostfr-multisub"; GOT="Game-of-Thrones-1080p-vostfr-multisub"
VUES = {
 "home": "() => { closeAll(); S.view='home'; S.query=''; document.getElementById('q').value=''; render(); scrollTo(0,0); }",
 "anime": f"() => {{ closeAll(); S.view='anime'; S.animeKey='{MUSH}'; S.seasonKey=null; render(); scrollTo(0,0); }}",
 "anime-got": f"() => {{ closeAll(); S.view='anime'; S.animeKey='{GOT}'; S.seasonKey=null; render(); scrollTo(0,0); }}",
 "recherche": "() => { closeAll(); const q=document.getElementById('q'); q.value='saga'; q.dispatchEvent(new Event('input',{bubbles:true})); }",
 "docs": f"() => {{ closeAll(); S.query=''; document.getElementById('q').value=''; S.view='docs'; S.docKey='{MUSH}'; render(); scrollTo(0,0); }}",
 "scans": "() => { closeAll(); S.query=''; S.view='docs'; S.docKey='Kingdom'; render(); scrollTo(0,0); }",
 "docs-liste": "() => { closeAll(); S.query=''; S.view='docs'; S.docKey=null; render(); scrollTo(0,0); }",
 "lecteur": f"async () => {{ closeAll(); S.view='anime'; S.animeKey='{MUSH}'; render(); await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}",
 "lecteur-menus": f"async () => {{ closeAll(); S.view='anime'; S.animeKey='{MUSH}'; render(); await openPlayer(S.byKey.get('{MUSH}').episodes[1]); }}",
 "edits": f"() => {{ closeAll(); openEdits('{MUSH}'); }}",
 "edits-tous": "() => { closeAll(); openEditsTous(); }",
 "reglages": "() => { closeAll(); S.view='home'; render(); ouvrirReglages(); }",
 "compte": "() => { closeAll(); S.view='home'; render(); COMPTE.dispo=true; paintCompte(); ouvrirCompte(); }",
 "menu-ctx": f"() => {{ closeAll(); S.view='anime'; S.animeKey='{MUSH}'; render(); const e=S.byKey.get('{MUSH}').episodes[2]; const el=document.querySelector('[data-play]'); const r=el.getBoundingClientRect(); ouvrirCtx(e, r.left+40, r.top+20); }}",
 "lecteur-scan": "async () => { closeAll(); const a=S.byKey.get('Kingdom'); const g=a.scanGroups[0]; await openScan(chapSpec(a,g,g.chapters[0])); }",
 "lecteur-doc": f"async () => {{ closeAll(); const a=S.byKey.get('{MUSH}'); await openDoc(a.docs[0].rel); }}",
}
PREAMBLE = r"""() => { window.closeAll = () => { try{closePlayer()}catch(e){} try{closeEdits()}catch(e){} try{fermerCtx()}catch(e){} try{fermerCompte()}catch(e){} try{ if(!document.getElementById('reader').hidden) closeReader() }catch(e){} try{ if(!document.getElementById('scanview').hidden) closeScan() }catch(e){} document.body.style.overflow=''; }; }"""
MESURE = r"""() => {
 const iw = innerWidth, ih = innerHeight;
 const vis = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
   return r.width>0 && r.height>0 && cs.visibility!=='hidden' && cs.display!=='none' && parseFloat(cs.opacity)>0.05 && !el.closest('[hidden]'); };
 const sel = 'a[href],button,input,select,textarea,[role=button],[role=menuitem],[role=slider],[data-play],[data-anime],[data-docs],[data-scan],[data-doc],.tile';
 const petits = {}, hors = [], liste = [];
 for (const el of document.querySelectorAll(sel)) {
   if (!vis(el)) continue;
   const r = el.getBoundingClientRect();
   const cx = Math.min(Math.max(r.left+r.width/2,0),iw-1), cy = Math.min(Math.max(r.top+r.height/2,0),ih-1);
   const top = document.elementFromPoint(cx, cy);
   if (!top || !(top===el || el.contains(top) || top.contains(el))) continue;   // masque par un calque
   let hscroll=false; for (let q=el.parentElement;q;q=q.parentElement){ const o=getComputedStyle(q).overflowX; if((o==='auto'||o==='scroll') && q.scrollWidth>q.clientWidth+2){hscroll=true;break;} }
   const nom = el.tagName.toLowerCase() + (el.id?'#'+el.id:'') + (el.className && typeof el.className==='string' ? '.'+el.className.trim().split(/\s+/).slice(0,2).join('.') : '');
   const dansEcran = r.bottom>0 && r.top<ih;
   if (dansEcran && !hscroll && (r.right > iw+1 || r.left < -1)) hors.push([nom, Math.round(r.left), Math.round(r.right)]);
   if (dansEcran && (r.width < 40 || r.height < 40) && !(el.type==='range')) {
     const k = nom; const o = petits[k] || (petits[k] = {n:0,w:999,h:999,txt:(el.getAttribute('aria-label')||el.textContent||'').trim().slice(0,25)});
     o.n++; o.w=Math.min(o.w,Math.round(r.width)); o.h=Math.min(o.h,Math.round(r.height));
   }
   if (dansEcran) liste.push([nom, r.left, r.top, r.right, r.bottom]);
 }
 const proches = [];
 const pl = liste.filter(x => (x[3]-x[1]) < 48 || (x[4]-x[2]) < 48);
 for (let i=0;i<pl.length;i++) for (let j=i+1;j<pl.length;j++) {
   const a=pl[i], c=pl[j];
   const dx = Math.max(a[1]-c[3], c[1]-a[3]), dy = Math.max(a[2]-c[4], c[2]-a[4]);
   // voisins sur le meme axe: l'un des ecarts est negatif (alignes), l'autre petit et positif
   const d = Math.max(dx,dy);
   if (d >= 0 && d < 4 && Math.min(dx,dy) < 0) proches.push([a[0],c[0],Math.round(d*10)/10]);
 }
 const coupes = [];
 for (const el of document.querySelectorAll('button,h1,h2,h3,h4,.tname,.ptitle,.psub,.ed-name span,b,span,p,label')) {
   if (!vis(el)) continue; const r = el.getBoundingClientRect(); if (!(r.bottom>0&&r.top<ih)) continue;
   const cs = getComputedStyle(el);
   if (el.scrollWidth > el.clientWidth+2 && el.clientWidth>0 && cs.overflow==='visible' && cs.display!=='inline') coupes.push([el.tagName+'.'+String(el.className).slice(0,30), el.clientWidth, el.scrollWidth, el.textContent.trim().slice(0,30)]);
 }
 return { iw, sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, petits, hors: hors.slice(0,12), proches: proches.slice(0,12), coupes: coupes.slice(0,8) };
}"""
def run(nom, ctxargs, orient='', b=None, br=None, pre=None):
    ctx = br.new_context(**ctxargs)
    pg = nouvelle_page(ctx, err, nom)
    charger(pg, b.url)
    pg.evaluate(PREAMBLE)
    if pre: pg.evaluate(pre)
    for v, js in VUES.items():
        try:
            pg.evaluate(js); pg.wait_for_timeout(1300)
            if v == "lecteur-menus":
                pg.evaluate("() => { document.getElementById('pSubs').hidden=false; document.getElementById('pAudio').hidden=false; document.getElementById('subMenu').hidden=false; }")
                pg.wait_for_timeout(300)
            m = pg.evaluate(MESURE)
            tag = f"{nom}{orient}-{v}"
            tag = (pre_tag + tag) if (pre_tag:=getattr(run,"prefix","")) else tag
            flag = "DEBORD" if m["sw"] > m["iw"] or m["bw"] > m["iw"] else "ok"
            print(f"== {tag} [{flag}] iw={m['iw']} sw={m['sw']} bw={m['bw']}")
            if m["petits"]: print("  petits:", {k:(o['n'],f"{o['w']}x{o['h']}",o['txt']) for k,o in m["petits"].items()})
            if m["hors"]: print("  hors-ecran:", m["hors"])
            if m["proches"]: print("  proches:", m["proches"][:6])
            if m["coupes"]: print("  coupes:", m["coupes"])
            if flag != "ok" or m["hors"] or nom in ("iphone13","se320") or "mini280" in nom:
                pg.screenshot(path=os.path.join(OUT, f"layout-{tag}.png"))
        except Exception as e:
            print("ERREUR", nom, v, str(e)[:200])
    ctx.close()
if __name__ == '__main__':
    b = Banc(8802)
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(channel="chrome", headless=True)
            D = devices(p)
            for nom, a in D.items(): run(nom, a, b=b, br=br)
            for nom in ("iphone13","pixel7","se320"):
                a = dict(D[nom]); vp = a["viewport"]; a["viewport"] = {"width": vp["height"], "height": vp["width"]}
                if "screen" in a: a["screen"] = {"width": a["screen"]["height"], "height": a["screen"]["width"]}
                run(nom, a, "-paysage", b=b, br=br)
            br.close()
    finally:
        b.fin()
    print("ERREURS JS:"); [print(" ", e) for e in dict.fromkeys(err)]
