import sys, threading, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright

# les captures a cote des autres, pas parmi les scripts
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "drag"); os.makedirs(OUT, exist_ok=True)
# un partage peut tourner en ce moment: son index ne doit pas disparaitre sous lui
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
port = 8766
srv = partager.Serveur(("127.0.0.1", port), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

ETAT = """() => {
  const V = document.getElementById('vid'), C = document.getElementById('pCues');
  const r = C.getBoundingClientRect();
  return { modes: [...V.textTracks].filter(t => t.mode !== 'disabled').map(t => t.language + ':' + t.mode),
           texte: C.innerText, box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
           pos: store.get('subpos', null), bg: getComputedStyle(C).backgroundColor, t: V.currentTime };
}"""
def etat(pg, nom):
    print(nom, json.dumps(pg.evaluate(ETAT), ensure_ascii=False))
    pg.screenshot(path=os.path.join(OUT, nom + ".png"))

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.on("console", lambda m: print("console:", m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(f"http://127.0.0.1:{port}/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.byKey && [...S.byKey.keys()].some(k => /mushoku/i.test(k))", timeout=60000)
    pg.evaluate("() => { store.set('sublang', 'fr'); store.set('subpos', null); }")
    pg.evaluate("async () => { const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key)); await openPlayer(a.episodes[0]); }")
    pg.wait_for_timeout(1500)
    pg.evaluate("() => { const V = document.getElementById('vid'); V.currentTime = 10; V.pause(); }")
    pg.wait_for_timeout(1200)
    etat(pg, "d1_bas")
    # glisser vers le haut-gauche
    box = pg.evaluate("() => { const r = document.getElementById('pCues').getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; }")
    pg.mouse.move(*box); pg.mouse.down()
    for k in range(1, 11):
        pg.mouse.move(box[0] - 25 * k, box[1] - 45 * k)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    paused = pg.evaluate("() => document.getElementById('vid').paused")
    print("toujours en pause apres le glisser:", paused)
    etat(pg, "d2_deplace")
    pg.evaluate("() => playNext(true)")
    pg.wait_for_timeout(1500)
    pg.evaluate("() => { const V = document.getElementById('vid'); V.currentTime = 32; V.pause(); }")
    pg.wait_for_timeout(1200)
    etat(pg, "d3_ep2")
    box = pg.evaluate("() => { const r = document.getElementById('pCues').getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; }")
    pg.mouse.dblclick(*box)
    pg.wait_for_timeout(300)
    full = pg.evaluate("() => !!document.fullscreenElement")
    print("plein ecran declenche par le double-clic:", full)
    etat(pg, "d4_reset")
    # menu: Aucun puis Francais
    pg.evaluate("() => { buildSubMenu(); document.querySelector('[data-sub=\"-1\"]').click(); }")
    pg.wait_for_timeout(200); etat(pg, "d5_aucun")
    pg.evaluate("() => { buildSubMenu(); const i=[...document.getElementById('vid').textTracks].findIndex(t=>t.language==='fr'); document.querySelector('[data-sub=\"'+i+'\"]').click(); }")
    pg.wait_for_timeout(300); etat(pg, "d6_fr")
    b.close()
srv.shutdown()
