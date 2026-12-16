"""« Vu » a 90 % et reprise a la position: python test/scripts/vu_90.py (vraie bibliotheque, lecture seule)"""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8786), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8786/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    EP = "() => [...S.byKey.values()].find(a => /death-note/i.test(a.key)).episodes[0]"
    def ouvrir():
        pg.evaluate("async () => { await openPlayer((%s)()); }" % EP); pg.wait_for_timeout(2500)
    def aller(frac):
        pg.evaluate("(f) => { V.pause(); V.currentTime = V.duration * f; }", frac); pg.wait_for_timeout(500)
        pg.evaluate("() => { saveNow(); }")
    etat = lambda: pg.evaluate("() => { const p = getProgress((%s)()); return { done: p.done, pct: Math.round(p.t / p.d * 100) }; }" % EP)
    def fermer_rouvrir():
        pg.evaluate("() => { V.pause(); saveNow(); flushProgress(); cleanupSource(); P.hidden = true; }")
        ouvrir(); return round(pg.evaluate("() => V.currentTime / V.duration * 100"))
    pg.evaluate("(%s) => store.del('pg.' + (%s)().rel)" % ("x", EP))
    ouvrir()
    aller(.85); e = etat(); verifie("85 %: pas encore vu", not e["done"] and e["pct"] == 85, e)
    aller(.91); e = etat(); verifie("91 %: vu, position gardee a 91 %", e["done"] and e["pct"] == 91, e)
    r = fermer_rouvrir(); verifie("rouvert: reprend a 91 %", r == 91, "%d %%" % r)
    aller(.30); e = etat(); verifie("revenir a 30 %: reste vu", e["done"] and e["pct"] == 30, e)
    pg.evaluate("() => { V.pause(); V.currentTime = V.duration - 5; saveNow(); }"); pg.wait_for_timeout(300)
    r = fermer_rouvrir(); verifie("vu jusqu'au bout: rouvert, repart du debut", r == 0, "%d %%" % r)
    pg.wait_for_timeout(500); pg.evaluate("() => saveNow()")
    verifie("revu depuis le debut: toujours vu", etat()["done"])
    pg.evaluate("() => closePlayer()")
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
