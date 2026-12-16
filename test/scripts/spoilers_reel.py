"""Edits sans spoiler sur la vraie bibliotheque, via le partage (lecture seule):
    python test/scripts/spoilers_reel.py"""
import sys, threading, os, json, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

print("1. le partage relit les fiches a chaque demande de l'index (sur une copie)")
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "videos", "s"))
fiche = os.path.join(tmp, "videos", "s", "bibliotheque.json")
json.dump({"categories": ["A"]}, open(fiche, "w"))
vraie = partager.RACINE; partager.RACINE = tmp
partager.construire_index()
json.dump({"categories": ["A"], "spoil_edits": {"edits/x.mov": "aucun"}}, open(fiche, "w"))
partager.rafraichir_fiches()
d = json.load(open(os.path.join(tmp, partager.MANIFESTE), encoding="utf-8"))
verifie("annotation ajoutee apres le lancement: presente dans l'index", d["fiches"]["s"].get("spoil_edits") == {"edits/x.mov": "aucun"}, d["fiches"])
partager.RACINE = vraie; shutil.rmtree(tmp)

print("2. la vraie bibliotheque")
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8778), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8778/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    CALCUL = """(vuRel) => {           // ce que le fil devrait garder, calcule a part
      const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key));
      const spoils = S.host.spoils, rang = new Map(a.episodes.map(e => [e.rel.slice(a.key.length + 1), e.idx]));
      const vu = vuRel ? rang.get(vuRel) : -1;
      return { cle: a.key, annotes: a.edits.filter(e => spoils[e.rel]).length, total: a.edits.length,
               attendu: a.edits.filter(e => { const v = spoils[e.rel]; return v === 'aucun' || (v && rang.has(v) && rang.get(v) <= vu); }).map(e => e.rel).sort() };
    }"""
    FIL = "(k) => { closeEdits(); openEdits(k); return { liste: edCtx.list.map(e => e.rel).sort(), bouton: document.getElementById('edSpoilTxt').textContent }; }"
    c = pg.evaluate(CALCUL, None)
    print("  Mushoku:", c["annotes"], "edits annotes sur", c["total"])
    verifie("le partage transmet les annotations", c["annotes"] > 100)
    r = pg.evaluate(FIL, c["cle"])
    verifie("rien vu: les « aucun spoil » seulement (%d)" % len(c["attendu"]), r["liste"] == c["attendu"] and len(r["liste"]) > 0, r["bouton"])
    vu = "saison3/mushoku-tensei_2.mp4"            # pas le dernier: une serie finie montre tout
    pg.evaluate("""(arg) => { const a = S.byKey.get(arg.cle);
        for (const e of a.episodes) if (e.idx <= a.episodes.find(x => x.rel === arg.cle + '/' + arg.vu).idx)
          store.set('pg.' + e.rel, { t: 1400, d: 1400, done: true, at: Date.now() }); }""", {"cle": c["cle"], "vu": vu})
    c = pg.evaluate(CALCUL, vu)
    r = pg.evaluate(FIL, c["cle"])
    verifie("vu jusqu a S3E2: les edits annotes jusque-la arrivent (%d)" % len(c["attendu"]), r["liste"] == c["attendu"], r["bouton"])
    pg.evaluate("() => closeEdits()")

    print("3. passer a la suite compte l'episode comme vu")
    pg.evaluate("async () => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); for (const e of a.episodes) store.del('pg.' + e.rel); await openPlayer(a.episodes[0]); }")
    pg.wait_for_timeout(2500)
    pg.evaluate("() => { V.pause(); V.currentTime = V.duration * .85; }"); pg.wait_for_timeout(600)
    pg.keyboard.press("n"); pg.wait_for_timeout(1500)
    verifie("N a 85 %: episode 1 vu", pg.evaluate("() => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); const p = getProgress(a.episodes[0]); return !!(p && p.done); }"))
    pg.evaluate("() => { V.pause(); V.currentTime = V.duration * .5; }"); pg.wait_for_timeout(600)
    pg.keyboard.press("n"); pg.wait_for_timeout(1500)
    verifie("N a 50 %: episode 2 pas vu, mais sa position est gardee", pg.evaluate("() => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); const p = getProgress(a.episodes[1]); return !!(p && !p.done && p.t > 60); }"))
    pg.evaluate("() => { V.pause(); V.currentTime = V.duration * .5; }"); pg.wait_for_timeout(600)
    pg.evaluate("() => closePlayer()")
    verifie("fermer a 50 %: pas vu", pg.evaluate("() => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); const p = getProgress(a.episodes[2]); return !!(p && !p.done); }"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
