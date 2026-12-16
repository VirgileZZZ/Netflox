import sys, threading, os, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright

# les captures a cote des autres, pas parmi les scripts
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "repro"); os.makedirs(OUT, exist_ok=True)
# un partage peut tourner en ce moment: son index ne doit pas disparaitre sous lui
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
port = 8765
srv = partager.Serveur(("127.0.0.1", port), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

ETAT = """() => {
  const V = document.getElementById('vid');
  return {
    tracks: [...V.textTracks].map(t => ({lang: t.language, mode: t.mode,
              active: t.activeCues ? [...t.activeCues].map(c => c.text.slice(0,40)) : null})),
    elems: [...V.querySelectorAll('track')].map(t => t.src.split('/').pop()),
    t: V.currentTime, src: (V.currentSrc||'').split('/').pop()
  };
}"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.on("console", lambda m: print("console:", m.text) if m.type == "error" else None)
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.byKey && [...S.byKey.keys()].some(k => /mushoku/i.test(k))", timeout=60000)
    pg.evaluate("() => store.set('sublang', 'fr')")
    eps = pg.evaluate("() => { const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key)); return a.episodes.slice(0,3).map(e => e.rel); }")
    print("eps", eps)
    pg.evaluate("async () => { const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key)); await openPlayer(a.episodes[0]); }")
    pg.wait_for_timeout(1500)
    pg.evaluate("() => { const V = document.getElementById('vid'); V.currentTime = 10; V.pause(); }")
    pg.wait_for_timeout(1500)
    print("EP1", json.dumps(pg.evaluate(ETAT), ensure_ascii=False))
    pg.screenshot(path=os.path.join(OUT, "ep1.png"))
    # changement d'episode, comme le bouton suivant
    pg.evaluate("() => playNext(true)")
    for ms in (100, 400, 1000):
        pg.wait_for_timeout(ms)
        print(f"EP2 +{ms}", json.dumps(pg.evaluate(ETAT)["t"]))
        pg.screenshot(path=os.path.join(OUT, f"ep2_{ms}.png"))
    pg.evaluate("() => { const V = document.getElementById('vid'); V.currentTime = 32; V.pause(); }")
    pg.wait_for_timeout(1500)
    print("EP2 32s", json.dumps([t for t in pg.evaluate(ETAT)["tracks"] if t["mode"]=="showing"], ensure_ascii=False))
    pg.screenshot(path=os.path.join(OUT, "ep2.png"))
    b.close()
srv.shutdown()
# l'index n'etait pas la avant: on ne le laisse pas derriere soi
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
