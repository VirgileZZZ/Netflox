"""Recommandations personnalisees a la une: python test/scripts/reco.py (vraie bibliotheque, lecture seule)"""
import sys, threading, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\reco"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8789), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8789/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    pg.wait_for_timeout(1500)
    ETAT = """() => { const r = recommandations();
        const u = choixDuJour(r.liste);
        return { kicker: document.querySelector('.hero-kicker').textContent, une: document.querySelector('#hero h1').textContent,
                 phrase: u ? phraseReco(u) : '', choix: u ? u.a.title : '',
                 top: r.liste.slice(0, 6).map(x => x.a.title + ' [' + catsOf(x.a.key).join(', ') + ']'),
                 pourtoi: [...document.querySelectorAll('.row')].some(r => r.querySelector('h2').textContent === 'Pour toi') }; }"""
    print("1. sans historique")
    e = pg.evaluate(ETAT); print("   ", e["kicker"], "->", e["une"]); [print("     ", t) for t in e["top"][:3]]
    verifie("les mieux notees, et une rangee « Pour toi »", e["kicker"] == "Les mieux notées de Netflox" and e["pourtoi"])
    pg.screenshot(path=os.path.join(OUT, "1-sans-historique.png"))
    print("2. j'ai regarde la saison 1 de Mushoku Tensei et je l'ai adoree")
    pg.evaluate("""() => { const a = [...S.byKey.values()].find(a => /mushoku/i.test(a.key));
        marquerVu(a.episodes.filter(e => e.seasonKey === 'saison1'), true); S.host.notes[a.key] = 10; S.view = 'home'; render(); }""")
    pg.wait_for_timeout(800)
    e = pg.evaluate(ETAT); print("   ", e["kicker"], "->", e["une"]); [print("     ", t) for t in e["top"]]
    gouts = pg.evaluate("() => Object.entries(goutsCategories()).sort((x, y) => y[1] - x[1]).slice(0, 4)")
    print("    gouts:", gouts)
    # une serie en cours passe a la une avant la recommandation (banniere_en_cours.py):
    # la recommandation du jour, elle, se lit sur ce qu'elle aurait affiche
    verifie("la une: la saison 2 de Mushoku, a reprendre", e["kicker"] == "On reprend ?" and "Mushoku" in e["une"], e["kicker"] + " -> " + e["une"])
    verifie("la recommandation dit pourquoi", e["phrase"].startswith("Parce que tu aimes"), e["phrase"])
    verifie("Mushoku n'est pas recommande (deja bien entame)", "Mushoku" not in e["choix"] and not any("Mushoku" in t for t in e["top"]), e["choix"])
    verifie("les 3 premieres partagent ses categories", all(any(c in t for c in ("Isekai", "Fantasy", "Aventure", "Comédie")) for t in e["top"][:3]))
    pg.screenshot(path=os.path.join(OUT, "2-apres-mushoku.png"))
    print("3. puis Death Note, que j'ai detestee")
    pg.evaluate("""() => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key));
        marquerVu(a.episodes.slice(0, 12), true); S.host.notes[a.key] = 2; render(); }""")
    g = pg.evaluate("(k) => goutsCategories()", None)
    cats_dn = pg.evaluate("() => catsOf([...S.byKey.keys()].find(k => /death-note/i.test(k)))")
    print("    categories de Death Note:", cats_dn, "->", {k: round(g.get(k, 0), 2) for k in cats_dn})
    verifie("ses categories propres baissent", any(g.get(k, 0) < 0 for k in cats_dn))
    print("4. la une ne change pas d'un rendu a l'autre")
    une = [pg.evaluate("() => { render(); return document.querySelector('#hero h1').textContent; }") for _ in range(4)]
    verifie("meme serie sur 4 rendus", len(set(une)) == 1, une[0])
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
