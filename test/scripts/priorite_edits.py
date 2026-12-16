"""Depuis une oeuvre, les edits que les derniers episodes ont debloques passent devant.
    python test/scripts/priorite_edits.py   (vraie bibliotheque via le partage, lecture seule)"""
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
srv = partager.Serveur(("127.0.0.1", 8780), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    pg.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")   # l'aide du fil d'edits: deja vue
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8780/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    cle = pg.evaluate("() => [...S.byKey.keys()].find(k => /mushoku/i.test(k))")
    # vu jusqu'a S1E21, aucun edit encore vu
    pg.evaluate("""(k) => { store.set('edvus', {}); edVusCache = null; const a = S.byKey.get(k);
        const n = a.episodes.find(e => e.rel.endsWith('saison1/mushoku-tensei_21.mp4')).idx;
        marquerVu(a.episodes.filter(e => e.idx <= n), true); }""", cle)
    PLACES = """() => { const pl = filtrerSpoils(edCtx.list).place, vus = window.vusAvant || {};
        return edCtx.list.map(e => { const p = pl.get(e.rel); return { rel: e.rel, j: p.jusque, vu: p.vu, deja: !!vus[e.rel] }; }); }"""
    def tete_ok(l):
        """la tete: debloques pas vus, jusque decroissant; puis plus aucun de ceux-la"""
        k = 0
        while k < len(l) and not l[k]["deja"] and l[k]["j"] <= l[k]["vu"]: k += 1
        tete, reste = l[:k], l[k:]
        decroit = all(tete[i]["j"] >= tete[i + 1]["j"] for i in range(len(tete) - 1))
        rien_derriere = not any(not x["deja"] and x["j"] <= x["vu"] for x in reste)
        return decroit and rien_derriere, k
    pg.evaluate("(k) => { window.vusAvant = Object.assign({}, edVus()); openEdits(k); }", cle)  # le fil marque vu l'edit affiche: on fige l'etat d'avant; pg.wait_for_timeout(600)
    l = pg.evaluate(PLACES)
    bon, k = tete_ok(l)
    s1e21 = pg.evaluate("(k) => S.byKey.get(k).episodes.find(e => e.rel.endsWith('saison1/mushoku-tensei_21.mp4')).idx", cle)
    n21 = sum(1 for x in l if x["j"] == s1e21)
    print("  %d edits dans le fil, %d nouveaux debloques en tete, dont %d de S1E21" % (len(l), k, n21))
    verifie("depuis l'oeuvre: nouveaux debloques devant, du plus avance au moins avance", bon)
    verifie("les edits de S1E21 ouvrent le fil", n21 > 0 and all(x["j"] == s1e21 for x in l[:n21]), [x["j"] for x in l[:n21 + 2]])
    # un edit de S1E21 deja vu ne repasse pas devant
    deja = l[0]["rel"]
    pg.evaluate("(r) => { closeEdits(); edMarquerVu(r); }", deja)
    pg.evaluate("(k) => { window.vusAvant = Object.assign({}, edVus()); openEdits(k); }", cle)  # le fil marque vu l'edit affiche: on fige l'etat d'avant; pg.wait_for_timeout(600)
    l2 = pg.evaluate(PLACES)
    pos = [x["rel"] for x in l2].index(deja)
    verifie("un edit deja vu passe derriere les nouveaux", tete_ok(l2)[0] and pos >= tete_ok(l2)[1], "position %d" % pos)
    # le retri de la queue garde la priorite
    pg.wait_for_timeout(300)
    pg.evaluate("() => edRetrier()")
    verifie("apres le retri de la queue, toujours en ordre", tete_ok(pg.evaluate(PLACES))[0])
    # spoilers visibles: un edit verrouille ne passe jamais devant
    pg.click("#edSpoil"); pg.wait_for_timeout(600)
    l3 = pg.evaluate(PLACES)
    bon3, k3 = tete_ok(l3)
    verifie("spoilers visibles: les verrouilles restent apres les nouveaux", bon3 and all(x["j"] <= x["vu"] for x in l3[:k3]) and any(x["j"] > x["vu"] for x in l3), "%d edits" % len(l3))
    pg.evaluate("() => closeEdits()")
    # le fil de toute la bibliotheque garde l'algorithme seul
    pg.evaluate("() => openEditsTous()"); pg.wait_for_timeout(600)
    verifie("lobby: pas de priorite, l'algorithme de base", pg.evaluate("() => edCtx.priorite") is False)
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
