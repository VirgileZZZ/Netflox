"""L'index compacte (pages de scans en suites), son empreinte et le cache des images.
    python test/scripts/index_compact.py   (vraie bibliotheque; l'index d'origine est remis a la fin)"""
import os, sys, json, gzip, shutil, threading, http.client, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

CIBLE = os.path.join(partager.RACINE, partager.MANIFESTE)
COPIE = os.path.join(os.environ.get("TEMP", "."), "index-avant-compact.json")
INDEX_DEJA_LA = os.path.exists(CIBLE)
if INDEX_DEJA_LA:
    shutil.copy2(CIBLE, COPIE)
try:
    # l'ancien format, ligne a ligne, comme reference
    partager.compacter_pages_vrai = partager.compacter_pages
    partager.compacter_pages = lambda f: (f, [])
    partager.construire_index()
    ancien = json.load(open(CIBLE, encoding="utf-8"))
    brut_ancien = open(CIBLE, "rb").read()
    partager.compacter_pages = partager.compacter_pages_vrai

    print("1. l'index compacte")
    t = time.time(); partager.construire_index(); t = time.time() - t
    neuf = json.load(open(CIBLE, encoding="utf-8"))
    brut = open(CIBLE, "rb").read()
    deplie = {r[0] for r in neuf["files"]} | {s[0] + "/" + str(i) + "." + s[1] for s in neuf["suites"] for i in range(1, s[2] + 1)}
    verifie("memes fichiers une fois deplie", deplie == {r[0] for r in ancien["files"]}, "%d fichiers, %d suites" % (len(deplie), len(neuf["suites"])))
    gz_a, gz_n = len(gzip.compress(brut_ancien, 6)), len(gzip.compress(brut, 6))
    verifie("bien plus petit par le tunnel", gz_n * 5 < gz_a, "%.0f Ko -> %.0f Ko (gzip), construit en %.2fs" % (gz_a / 1024, gz_n / 1024, t))
    m = os.stat(CIBLE).st_mtime_ns
    partager.construire_index()
    verifie("rien de change: le fichier n'est pas reecrit", os.stat(CIBLE).st_mtime_ns == m)

    srv = partager.Serveur(("127.0.0.1", 8798), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("2. l'empreinte de l'index et le cache")
    c = http.client.HTTPConnection("127.0.0.1", 8798)
    def get(chemin, **h):
        c.request("GET", chemin, headers=h); r = c.getresponse(); corps = r.read(); return r, corps
    r, corps = get("/" + partager.MANIFESTE, **{"Accept-Encoding": "gzip"})
    etag = r.getheader("ETag")
    verifie("200 avec empreinte", r.status == 200 and etag, etag)
    verifie("index jamais garde sans demander", r.getheader("Cache-Control") == "no-cache")
    r, corps = get("/" + partager.MANIFESTE, **{"Accept-Encoding": "gzip", "If-None-Match": etag})
    verifie("deja recu: 304 sans corps", r.status == 304 and corps == b"", r.status)
    page = next(s for s in neuf["suites"] if "/scan/" in s[0].lower() + "/")
    url = "/" + neuf["base"] + "/".join(map(lambda x: __import__("urllib.parse").parse.quote(x), (page[0] + "/1." + page[1]).split("/")))
    r, _ = get(url)
    verifie("page de scan gardee une semaine", r.status == 200 and r.getheader("Cache-Control") == "max-age=604800", r.getheader("Cache-Control"))
    r, _ = get("/index.html")
    verifie("la reponse suivante sur la meme connexion n'en herite pas", r.getheader("Cache-Control") == "no-cache", r.getheader("Cache-Control"))
    affiche = next(r[0] for r in neuf["files"] if r[0].count("/") == 1 and r[0].rsplit(".", 1)[-1].lower() in ("jpg", "png", "webp"))
    r, _ = get("/" + neuf["base"] + "/".join(map(lambda x: __import__("urllib.parse").parse.quote(x), affiche.split("/"))))
    verifie("affiche gardee un jour", r.getheader("Cache-Control") == "max-age=86400", r.getheader("Cache-Control"))
    r, _ = get("/" + neuf["base"] + "x/scan/c/999.jpg")
    verifie("image absente: pas gardee", r.status == 404 and r.getheader("Cache-Control") == "no-cache", r.getheader("Cache-Control"))

    print("3. la page")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context()
        pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
        # le navigateur montre la copie gardee comme un 200: on ecoute le serveur
        statuts = []
        envoi = partager.Handler.send_response
        def note(self, code, msg=None):
            if partager.MANIFESTE in self.path: statuts.append(code)
            return envoi(self, code, msg)
        partager.Handler.send_response = note
        pg.goto("http://127.0.0.1:8798/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
        vus = pg.evaluate("""(rows) => {
            const util = rows.filter(r => fichierUtile(r.split('/').filter(Boolean))).length;
            return loadManifest().then(m => ({ n: m.files.length, util,
               pages: S.animes.reduce((n,a) => n + a.scanGroups.reduce((k,g) => k + g.pageCount, 0), 0) }));
        }""", [r[0] for r in ancien["files"]])
        verifie("la page lit autant de fichiers qu'avant", vus["n"] == vus["util"], vus)
        pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length > 5", timeout=60000)
        pages2 = pg.evaluate("() => S.animes.reduce((n,a) => n + a.scanGroups.reduce((k,g) => k + g.pageCount, 0), 0)")
        verifie("au rechargement, l'index revient du cache (304)", 304 in statuts and pages2 == vus["pages"], statuts)
        b.close()
    srv.shutdown()
finally:
    if INDEX_DEJA_LA:
        shutil.copy2(COPIE, CIBLE)
    elif os.path.exists(CIBLE):
        os.remove(CIBLE)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
