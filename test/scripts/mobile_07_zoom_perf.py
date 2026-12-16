"""6 + zoom texte: police grossie (html font-size) et performance perçue (CPU x4, reseau lent)."""
import os
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
import sys; sys.path.insert(0, PROJET + r"\test\scripts")
from mobile_common import *
from mobile_02_helpers import *
import mobile_01_layout as L

def perf(br, args, nom, cpu, net):
    ctx = br.new_context(**args); err = []
    pg = nouvelle_page(ctx, err, nom)
    cdp = ctx.new_cdp_session(pg)
    if cpu > 1: cdp.send("Emulation.setCPUThrottlingRate", {"rate": cpu})
    if net:
        cdp.send("Network.enable")
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": net[0], "downloadThroughput": net[1]*1024, "uploadThroughput": 50*1024})
    pg.add_init_script("""
      window.__perf = {fcp:null, lcp:null};
      new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.name==='first-contentful-paint') __perf.fcp=e.startTime; }).observe({type:'paint', buffered:true});
      new PerformanceObserver(l => { for (const e of l.getEntries()) __perf.lcp=e.startTime; }).observe({type:'largest-contentful-paint', buffered:true});
    """)
    t0 = time.time()
    pg.goto(b.url, wait_until="commit", timeout=120000)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 5", timeout=180000)
    t_data = time.time() - t0
    pg.wait_for_function("() => document.querySelectorAll('.tile').length > 3", timeout=180000)
    t_tiles = time.time() - t0
    pg.wait_for_function("() => [...document.querySelectorAll('.tile img')].filter(i=>i.complete && i.naturalWidth>0).length >= 3", timeout=180000)
    t_img = time.time() - t0
    pg.wait_for_timeout(1500)
    m = pg.evaluate("() => ({fcp: window.__perf.fcp, lcp: window.__perf.lcp, tiles: document.querySelectorAll('.tile').length, imgs: document.querySelectorAll('img').length, dom: document.getElementsByTagName('*').length, bytes: performance.getEntriesByType('resource').reduce((a,e)=>a+(e.transferSize||0),0), reqs: performance.getEntriesByType('resource').length})")
    # temps pour ouvrir une fiche et le lecteur
    t1 = time.time()
    pg.evaluate("() => { S.view='anime'; S.animeKey='mushoku-tensei-1080p-vostfr-multisub'; render(); }")
    pg.wait_for_function("() => document.querySelectorAll('.ep').length > 3", timeout=60000)
    t_fiche = time.time() - t1
    t1 = time.time()
    pg.evaluate("async () => { openPlayer(S.byKey.get('mushoku-tensei-1080p-vostfr-multisub').episodes[1]); }")
    try:
        pg.wait_for_function("() => { const V=document.getElementById('vid'); return V.readyState>=3 && V.currentTime>0.3; }", timeout=90000)
        t_lect = time.time() - t1
    except Exception: t_lect = None
    # latence d'un tap (long task): temps de reponse du fil principal
    lt = pg.evaluate("""() => new Promise(r => { const t=performance.now(); setTimeout(()=>r(performance.now()-t),0); })""")
    log(f"  {nom}: donnees prêtes {t_data:.1f}s | premières tuiles {t_tiles:.1f}s | 3 images {t_img:.1f}s | fiche {t_fiche:.2f}s | lecteur demarre {('%.1fs'%t_lect) if t_lect else 'NON'} | FCP {m['fcp'] and round(m['fcp'])}ms LCP {m['lcp'] and round(m['lcp'])}ms | tuiles {m['tiles']} img {m['imgs']} DOM {m['dom']} | {m['reqs']} req, {round(m['bytes']/1024)} Ko | latence boucle {lt:.0f}ms")
    for e in dict.fromkeys(e[1]+": "+e[2][:150] for e in err): log("   [JS]", e)
    ctx.close()

if __name__ == "__main__":
    b = Banc(8808)
    L.b = b
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome", headless=True)
        D = devices(p)
        mode = sys.argv[1] if len(sys.argv) > 1 else "tout"
        if mode in ("tout", "perf"):
            log("### PERFORMANCE (iPhone 13)")
            perf(br, D["iphone13"], "base (sans bridage)", 1, None)
            perf(br, D["iphone13"], "CPU x4", 4, None)
            perf(br, D["iphone13"], "CPU x4 + 4G lente (150ms, 1.6 Mo/s)", 4, (150, 1600))
            perf(br, D["iphone13"], "CPU x4 + 3G (400ms, 400 Ko/s)", 4, (400, 400))
            perf(br, D["s9plus"], "S9+ CPU x6 + 3G (400ms, 400 Ko/s)", 6, (400, 400))
        if mode in ("tout", "zoom"):
            for pct in (150, 200):
                for dn in ("iphone13", "se320"):
                    L.run.prefix = f"zoom{pct}-"
                    log(f"\n######## TEXTE A {pct}% | {dn}")
                    L.run(dn, D[dn], b=b, br=br, pre=f"() => {{ document.documentElement.style.fontSize='{pct}%'; }}")
        br.close()
    b.fin()
