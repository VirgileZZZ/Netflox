"""Bouton Spoilers sans rebattre le fil, et son qui ne se coupe plus en defilant.
    python test/scripts/fil_stable.py   (vraie bibliotheque, lecture seule)"""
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
srv = partager.Serveur(("127.0.0.1", 8787), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    pg.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")   # l'aide du fil d'edits: deja vue
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8787/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    cle = pg.evaluate("() => [...S.byKey.keys()].find(k => /mushoku/i.test(k))")
    pg.evaluate("""(k) => { const a = S.byKey.get(k), n = a.episodes.find(e => e.rel.endsWith('saison1/mushoku-tensei_21.mp4')).idx;
                            marquerVu(a.episodes.filter(e => e.idx <= n), true); openEdits(k); }""", cle)
    pg.wait_for_timeout(800)
    pg.evaluate("() => edGo(5, false)"); pg.wait_for_timeout(600)
    L = "() => ({ i: edCtx.i, rels: edCtx.list.map(e => e.rel), cur: edCtx.list[edCtx.i].rel, n: edCtx.list.length, haut: Math.round(document.getElementById('edRail').scrollTop / innerHeight) })"
    a = pg.evaluate(L)
    print("1. bouton Spoilers (fil de %d edits, sur le 6e)" % a["n"])
    pg.click("#edSpoil"); pg.wait_for_timeout(800); b1 = pg.evaluate(L)
    verifie("allume: meme edit, meme place", b1["i"] == 5 and b1["cur"] == a["cur"] and b1["haut"] == 5, (b1["i"], b1["haut"]))
    verifie("allume: ce qui est deja passe n'a pas bouge", b1["rels"][:6] == a["rels"][:6])
    verifie("allume: les edits devoiles arrivent dans la suite", b1["n"] > a["n"], "%d -> %d" % (a["n"], b1["n"]))
    pg.click("#edSpoil"); pg.wait_for_timeout(800); c = pg.evaluate(L)
    verifie("eteint: retour au meme edit, meme place", c["i"] == 5 and c["cur"] == a["cur"], c["i"])
    verifie("eteint: plus aucun spoiler, rien de remelange devant", c["n"] == a["n"] and c["rels"][:6] == a["rels"][:6])
    # eteindre alors qu'on est sur un spoiler: on passe au suivant permis
    pg.click("#edSpoil"); pg.wait_for_timeout(600)
    j = pg.evaluate("""() => { const pl = filtrerSpoils(edCtx.list).place;
        return edCtx.list.findIndex((e, k) => k > edCtx.i && pl.get(e.rel) && pl.get(e.rel).jusque > pl.get(e.rel).vu); }""")
    pg.evaluate("(j) => edGo(j, false)", j); pg.wait_for_timeout(500)
    attendu = pg.evaluate("""() => { const pl = filtrerSpoils(edCtx.list).place;
        const permis = (e) => { const p = pl.get(e.rel); return !p || p.jusque <= p.vu; };
        // le suivant permis; s'il n'y en a plus apres, le dernier permis du fil
        const e = edCtx.list.slice(edCtx.i + 1).find(permis) || edCtx.list.filter(permis).pop(); return e && e.rel; }""")
    avant_clic = pg.evaluate("() => [edCtx.i, edCtx.list[edCtx.i].rel]")
    pg.click("#edSpoil"); pg.wait_for_timeout(800)
    apres = pg.evaluate("() => [edCtx.i, edCtx.list[edCtx.i].rel]")
    print("    j=%s avant=%s attendu=%s apres=%s" % (j, avant_clic, attendu, apres))
    verifie("eteint sur un spoiler: on passe au suivant permis (ou au dernier)", apres[1] == attendu)

    print("2. le son en defilant")
    pg.evaluate("() => { store.set('edMute', false); }")
    def refus(nom):
        pg.evaluate("""(nom) => { const vrai = HTMLMediaElement.prototype.play; let fois = 0;
            HTMLMediaElement.prototype.play = function(){ if (fois++ === 0){ HTMLMediaElement.prototype.play = vrai;
                return Promise.reject(new DOMException('refus', nom)); } return vrai.call(this); };
            edPlay(edCtx.i); }""", nom)
        pg.wait_for_timeout(400)
        return pg.evaluate("() => ({ retenu: edMuted(), force: edMuetForce, video: edVideo(edCtx.i).muted })")
    r = refus("AbortError")
    verifie("defilement rapide (play interrompu): le son reste", r == {"retenu": False, "force": False, "video": False}, r)
    r = refus("NotAllowedError")
    verifie("son interdit par le navigateur: muet, mais pas retenu", r["video"] and r["force"] and not r["retenu"], r)
    pg.mouse.click(640, 400); pg.wait_for_timeout(300)
    r = pg.evaluate("() => ({ retenu: edMuted(), force: edMuetForce, video: edVideo(edCtx.i).muted })")
    verifie("premier geste: le son revient", r == {"retenu": False, "force": False, "video": False}, r)
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
