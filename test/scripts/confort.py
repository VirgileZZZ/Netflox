"""Recherche tolerante, gestes au doigt, session media, affiches legeres puis vraies,
index tenu a jour, sauvegardes au lancement.   python test/scripts/confort.py
1-4: vraie bibliotheque en lecture seule (envois bloques). 5-7: copie isolee."""
import io, json, os, shutil, sys, tempfile, threading, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
INDEX_DEJA_LA = os.path.exists(os.path.join(partager.RACINE, partager.MANIFESTE))
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8794), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8794/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 860})
    ctx.route("**/__noter", lambda r: r.abort()); ctx.route("**/__compte/**", lambda r: r.abort())
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(URL); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)

    print("1. recherche tolerante")
    def cherche(q):
        return pg.evaluate("(q) => { const r = searchLibrary(q); return { s: r.series.map(a => a.title), c: r.cats.map(c => c.label) }; }", q)
    for q, attendu, ou in (("shingeki", "Shingeki", 0), ("shingki", "Shingeki", 0), ("SHINGEKI", "Shingeki", 0),
                           ("attaque des titans", "Shingeki", 2), ("deth note", "Death Note", 0), ("hobit", "Hobbit", 0),
                           ("rick morty", "Rick", 0), ("frieren", "Frieren", 0)):
        r = cherche(q)
        verifie("« %s » -> %s%s" % (q, attendu, " (dans les 3 premiers)" if ou else " en premier"),
                any(attendu in t for t in r["s"][:max(1, ou + 1)]), r["s"][:4])
    verifie("« isekaï » (accent) -> la categorie Isekai", "Isekai" in cherche("isekaï")["c"])
    verifie("« zzqxw » -> rien", cherche("zzqxw") == {"s": [], "c": []})

    print("2. affiches: legeres d'abord, puis les vraies pour celles qu'on voit")
    pg.wait_for_timeout(600)
    srcs = pg.evaluate("() => [...document.querySelectorAll('img[data-art]')].filter(i => i.getAttribute('src')).slice(0, 6).map(i => i.getAttribute('src'))")
    verifie("au chargement: copies reduites (mini=)", srcs and all("mini=" in s for s in srcs), srcs[:2])
    VUES = """() => [...document.querySelectorAll('img[data-art]')].filter(i => { const r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth && i.getAttribute('src'); }).map(i => i.getAttribute('src'))"""
    for _ in range(40):                               # deux a la fois, certaines font 5 Mo: on laisse le temps
        pg.wait_for_timeout(500)
        if all("mini=" not in s for s in pg.evaluate(VUES)): break
    vues = pg.evaluate("""() => [...document.querySelectorAll('img[data-art]')].filter(i => { const r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth && i.getAttribute('src'); }).map(i => i.getAttribute('src'))""")
    verifie("ensuite: les affiches visibles passent a la vraie", vues and all("mini=" not in s for s in vues), "%d/%d vraies" % (sum("mini=" not in s for s in vues), len(vues)))
    loin = pg.evaluate("""() => [...document.querySelectorAll('img[data-art]')].filter(i => i.getBoundingClientRect().top > innerHeight + 1500 && i.getAttribute('src')).map(i => i.getAttribute('src'))""")
    verifie("celles loin en bas restent legeres", all("mini=" in s for s in loin), "%d loin" % len(loin))

    print("3. gestes au doigt")
    t = b.new_context(viewport={"width": 412, "height": 860}, is_mobile=True, has_touch=True)
    t.route("**/__noter", lambda r: r.abort()); t.route("**/__compte/**", lambda r: r.abort())
    m = t.new_page(); m.on("pageerror", lambda e: print("pageerror:", e))
    m.goto(URL); m.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
    m.evaluate("async () => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); await openPlayer(a.episodes[0]); }")
    m.wait_for_timeout(2500)
    m.evaluate("() => { V.pause(); V.currentTime = 300; poke(); }"); m.wait_for_timeout(400)
    r = m.locator("#player").bounding_box()
    gauche, droite, centre = (r["x"] + r["width"] * .15, r["y"] + r["height"] * .4), (r["x"] + r["width"] * .85, r["y"] + r["height"] * .4), (r["x"] + r["width"] * .5, r["y"] + r["height"] * .4)
    def temps(): return round(m.evaluate("() => V.currentTime"))
    m.touchscreen.tap(*droite); m.wait_for_timeout(120); m.touchscreen.tap(*droite); m.wait_for_timeout(500)
    verifie("double-tap a droite: +10 s", temps() == 310, temps())
    m.touchscreen.tap(*gauche); m.wait_for_timeout(120); m.touchscreen.tap(*gauche); m.wait_for_timeout(150)
    m.touchscreen.tap(*gauche); m.wait_for_timeout(150); m.touchscreen.tap(*gauche); m.wait_for_timeout(500)
    verifie("double-tap a gauche puis 2 taps de plus: -30 s", temps() == 280, temps())
    m.wait_for_timeout(800)
    avant = m.evaluate("() => V.paused")
    m.evaluate("() => poke()"); m.touchscreen.tap(*centre); m.wait_for_timeout(700)
    verifie("tap simple au centre: lecture / pause", m.evaluate("() => V.paused") != avant)
    md = m.evaluate("() => navigator.mediaSession && navigator.mediaSession.metadata ? { t: navigator.mediaSession.metadata.title, a: navigator.mediaSession.metadata.artist } : null")
    verifie("ecran verrouille / notifications: titre et serie", md and md["a"] == "Death Note" and md["t"], md)

    print("4. lecteur a la souris inchange")
    pg.evaluate("async () => { const a = [...S.byKey.values()].find(a => /death-note/i.test(a.key)); await openPlayer(a.episodes[0]); }")
    pg.wait_for_timeout(2000); pg.evaluate("() => { V.pause(); }")
    pg.mouse.click(640, 400); pg.wait_for_timeout(400)
    verifie("clic au centre: lecture", pg.evaluate("() => !V.paused"))
    b.close()
srv.shutdown()
if not INDEX_DEJA_LA:
    os.remove(os.path.join(partager.RACINE, partager.MANIFESTE))

print("5-7. serveur, sur une copie isolee")
VRAIE = partager.RACINE
T = tempfile.mkdtemp(prefix="netflox-confort-")
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2): open(os.path.join(S1, "serie-test_%d.mp4" % n), "wb").write(b"x")
json.dump({"version": 1, "categories": ["A"]}, open(os.path.join(T, "videos", "serie-test", "bibliotheque.json"), "w"))
from PIL import Image
Image.new("RGB", (2400, 3600), (120, 60, 200)).save(os.path.join(T, "videos", "serie-test", "serie-test.jpg"), quality=97)
taille_orig = os.path.getsize(os.path.join(T, "videos", "serie-test", "serie-test.jpg"))
partager.RACINE = T; partager.construire_index()
partager.REINDEX_DELAI = 2
# un episode en plus fait passer notes_imdb, qui travaille sur SA racine (la
# vraie bibliotheque) et non sur celle du partage: ici on note seulement
# l'appel, sinon le test telechargeait les tables IMDb dans le vrai cache.
notes_demandees = []
partager.noter_nouveaux_episodes = lambda: notes_demandees.append(1)
threading.Thread(target=partager.reindexer_en_continu, daemon=True).start()
srv = partager.Serveur(("127.0.0.1", 8795), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = "http://127.0.0.1:8795/"
open(os.path.join(S1, "serie-test_3.mp4"), "wb").write(b"x")
time.sleep(5)
fichiers = [f[0] for f in json.loads(urllib.request.urlopen(U + partager.MANIFESTE).read())["files"]]
verifie("5. episode ajoute pendant le partage: dans l'index sans relancer", "serie-test/saison1/serie-test_3.mp4" in fichiers)
verifie("   et ses notes IMDb demandees tout de suite", bool(notes_demandees))
rep = urllib.request.urlopen(U + "videos/serie-test/serie-test.jpg?mini=400")
corps = rep.read()
im = Image.open(io.BytesIO(corps))
verifie("6. affiche ?mini=400: JPEG de 400 px, bien plus legere", im.width == 400 and len(corps) < taille_orig / 3, "%d o -> %d o" % (taille_orig, len(corps)))
verifie("   l'original n'est pas touche", os.path.getsize(os.path.join(T, "videos", "serie-test", "serie-test.jpg")) == taille_orig)
verifie("   copie gardee en cache, rechargee d'un jour", len(os.listdir(os.path.join(T, "cache-affiches"))) == 1 and "max-age" in rep.headers.get("Cache-Control", ""))
GARDEES = partager.SAUVEGARDES_GARDEES
for _ in range(GARDEES + 2):                 # les noms vont a la milliseconde: pas besoin d'attendre une seconde
    partager.sauvegarder_au_lancement(); time.sleep(0.01)
dossiers = os.listdir(os.path.join(T, "sauvegardes-auto"))
derniere = os.path.join(T, "sauvegardes-auto", sorted(dossiers)[-1])
verifie("7. sauvegardes au lancement: les %d dernieres gardees" % GARDEES, len(dossiers) == GARDEES, len(dossiers))
verifie("   avec les fiches des series", os.path.isfile(os.path.join(derniere, "videos", "serie-test", "bibliotheque.json")))
srv.shutdown(); partager.RACINE = VRAIE; shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
