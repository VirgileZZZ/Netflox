"""Films (sans saison) via le partage: etiquettes du dossier, sous-titres et VF a cote.
    python test/scripts/films.py -> test/films/"""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\films"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8781), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8781/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    for motif, nom in (("hobbit", "1-le-hobbit"), ("rings", "2-seigneur-des-anneaux")):
        r = pg.evaluate("""(m) => { const a = [...S.byKey.values()].find(a => new RegExp(m, 'i').test(a.key));
            return { titre: a.title, q: a.quality, lang: a.lang, subs: a.subs,
                     eps: a.episodes.map(e => ({ n: e.name, st: e.subs.map(c => c.lang), vf: e.auds.map(c => c.lang) })) }; }""", motif)
        print(" ", r["titre"], r["q"], r["lang"], r["subs"]); [print("    ", e) for e in r["eps"]]
        verifie(r["titre"] + ": 1080p et VOSTFR", r["q"] == "1080p" and r["lang"] == "VOSTFR")
        verifie(r["titre"] + ": sous-titres et VF rattaches a chaque film", all(e["st"] and e["vf"] for e in r["eps"]))
        pg.evaluate("(m) => { S.view = 'anime'; S.animeKey = [...S.byKey.keys()].find(k => new RegExp(m, 'i').test(k)); render(); scrollTo(0, 0); }", motif)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=os.path.join(OUT, nom + ".png"))
    verifie("Le Hobbit: etiquette MULTISUB", pg.evaluate("() => [...S.byKey.values()].find(a => /hobbit/i.test(a.key)).subs") == "MULTISUB")
    pg.evaluate("async () => { const a = [...S.byKey.values()].find(a => /hobbit/i.test(a.key)); await openPlayer(a.episodes[0]); }")
    pg.wait_for_timeout(2500)
    verifie("lecteur: boutons langue et sous-titres presents", pg.evaluate("() => !document.getElementById('pAudio').hidden && !document.getElementById('pSubs').hidden"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
