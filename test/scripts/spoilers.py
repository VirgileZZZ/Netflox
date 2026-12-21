"""Edits sans spoiler, de bout en bout, sans toucher a la vraie bibliotheque.

Une fausse bibliotheque est montee dans le stockage prive du navigateur (OPFS):
une serie de 4 episodes avec 3 edits, et une oeuvre qui n'a que des edits.
On annote dans l'ecran « Annoter les edits » de la bibliotheque, on relit le
bibliotheque.json ecrit, puis la bibliotheque relit ce dossier et on regarde ce
que le fil garde. (annoter-edits.html n'est plus qu'un renvoi vers cet ecran:
on verifie aussi qu'il y mene.)

    python test/scripts/spoilers.py        -> captures dans test/spoilers/
"""
import functools, http.server, json, os, shutil, sys, threading

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
RACINE = PROJET
OUT = os.path.join(RACINE, "test", "spoilers")
SITE = os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp"), "netflox-test-spoilers")
os.makedirs(OUT, exist_ok=True)

# un site a part: la page et son code, plus trois edits copies. Pas de dossier
# videos/ a cote, sinon la bibliotheque le chargerait d'elle-meme.
shutil.rmtree(SITE, ignore_errors=True)
os.makedirs(os.path.join(SITE, "fixtures"))
for nom in ("index.html", "annoter-edits.html", "manifest.webmanifest", "sw.js"):
    shutil.copy(os.path.join(RACINE, nom), SITE)
shutil.copytree(os.path.join(RACINE, "js"), os.path.join(SITE, "js")); shutil.copytree(os.path.join(RACINE, "css"), os.path.join(SITE, "css"))
edits_dn = os.path.join(RACINE, "videos", "death-note-720p-vostfr", "edits")
petits = sorted((os.path.getsize(os.path.join(edits_dn, n)), n) for n in os.listdir(edits_dn) if n.endswith(".mov"))[:4]
for i, (_, n) in enumerate(petits, 1):
    shutil.copy(os.path.join(edits_dn, n), os.path.join(SITE, "fixtures", "edit%d.mov" % i))

class SansListe(http.server.SimpleHTTPRequestHandler):
    def list_directory(self, path):          # pas d'index de dossier: rien a explorer
        self.send_error(404); return None
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8771), functools.partial(SansListe, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:8771/"

MONTER = """async () => {
  const racine = await navigator.storage.getDirectory();
  for await (const [n] of racine.entries()) await racine.removeEntry(n, { recursive:true });
  const videos = await racine.getDirectoryHandle('videos', { create:true });
  const ecrire = async (dir, nom, data) => {
    const w = await (await dir.getFileHandle(nom, { create:true })).createWritable();
    await w.write(data); await w.close();
  };
  const charger = async (u) => {             // le petit serveur de test coupe parfois une connexion
    for (let k = 0; ; k++){ try { return await (await fetch(u, { cache:'no-store' })).blob(); }
                            catch(e){ if (k > 4) throw e; await new Promise(r => setTimeout(r, 200)); } }
  };
  const serie = await videos.getDirectoryHandle('serie-test', { create:true });
  const s1 = await serie.getDirectoryHandle('saison1', { create:true });
  for (let n = 1; n <= 4; n++) await ecrire(s1, 'serie-test_' + n + '.mp4', 'pas une vraie video');
  const ed = await serie.getDirectoryHandle('edits', { create:true });
  for (const n of [1, 2, 3]){
    await ecrire(ed, 'edit' + n + '.mov', await charger('/fixtures/edit' + n + '.mov'));
    await new Promise(r => setTimeout(r, 30));      // des dates distinctes: l'ordre du fil en depend
  }
  const solo = await (await videos.getDirectoryHandle('que-des-edits', { create:true })).getDirectoryHandle('edits', { create:true });
  await ecrire(solo, 'edit4.mov', await charger('/fixtures/edit4.mov'));
}"""
LIRE_FICHE = """async (serie) => {
  const v = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
  try { return JSON.parse(await (await (await (await v.getDirectoryHandle(serie)).getFileHandle('bibliotheque.json')).getFile()).text()); }
  catch(e){ return null; }
}"""
PICKER = "window.showDirectoryPicker = async () => (await navigator.storage.getDirectory()).getDirectoryHandle('videos');"

ok = True
def verifie(nom, cond, detail=""):
    global ok
    ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail else ""))

from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1440, "height": 860})
    ctx.add_init_script(PICKER)
    pg = ctx.new_page()
    pg.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")   # l'aide du fil d'edits: deja vue
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.on("requestfailed", lambda r: print("requestfailed:", r.url, r.failure))

    OUVRIR_DOSSIER = """async () => { S.dirHandle = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
                                       S.mode = 'fs'; S.rootName = 'videos'; await scan(); }"""
    print("1. annoter, dans la bibliotheque")
    pg.goto(BASE + "annoter-edits.html")
    pg.wait_for_function("() => typeof S !== 'undefined'")
    verifie("annoter-edits.html renvoie vers l'ecran de la bibliotheque",
            pg.evaluate("() => location.pathname.endsWith('index.html') && location.hash.startsWith('#/annoter')"), pg.url)
    pg.evaluate(MONTER)
    pg.evaluate("() => localStorage.clear()")
    pg.goto(BASE + "index.html"); pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate("() => localStorage.setItem('ad2.edAide', 'true')")
    pg.evaluate(OUVRIR_DOSSIER)
    pg.evaluate("() => ouvrirAnnoter('serie-test')")
    pg.wait_for_selector("#annoter:not([hidden])")
    pg.wait_for_timeout(900)
    pg.screenshot(path=os.path.join(OUT, "2-atelier-avant.png"))
    ordre = pg.evaluate("() => ANN.serie.edits.map(e => e.name)")
    print("  ordre des edits:", ordre)
    verifie("l'oeuvre sans episode est grisee", pg.locator('[data-ann-serie="que-des-edits"][disabled]').count() == 1)
    pg.click("#annAucun")                               # 1er edit: aucun spoil
    pg.wait_for_timeout(500)
    pg.click('#annSaisons [data-ann-ep="saison1/serie-test_2.mp4"]')   # 2e: montre jusqu'a l'episode 2
    pg.wait_for_timeout(1200)
    pg.screenshot(path=os.path.join(OUT, "3-atelier-apres.png"))
    fiche = pg.evaluate(LIRE_FICHE, "serie-test")
    print("  bibliotheque.json:", json.dumps(fiche, ensure_ascii=False))
    attendu = {"edits/" + ordre[0]: "aucun", "edits/" + ordre[1]: "saison1/serie-test_2.mp4"}
    verifie("le fichier porte les deux annotations", fiche and fiche.get("spoil_edits") == attendu, fiche and fiche.get("spoil_edits"))
    verifie("le 3e edit reste a faire", "edits/" + ordre[2] not in (fiche or {}).get("spoil_edits", {}))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)

    print("2. la bibliotheque lit le fichier et filtre le fil")
    pg.goto(BASE + "index.html")
    pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate("() => localStorage.removeItem('ad2.spoils')")    # preuve que ca vient du fichier
    pg.evaluate("""async () => { S.dirHandle = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
                                 S.mode = 'fs'; S.rootName = 'videos'; await scan(); }""")
    verifie("annotations relues depuis bibliotheque.json", len(pg.evaluate("() => spoilMap()")) == 2, pg.evaluate("() => spoilMap()"))
    FIL = "() => ({ liste: edCtx.list.map(e => e.name), bouton: document.getElementById('edSpoilTxt').textContent, on: document.getElementById('edSpoil').classList.contains('on') })"
    def fil(cle, nom):
        pg.evaluate("() => closeEdits()")
        pg.evaluate("(k) => k ? openEdits(k) : openEditsTous()", cle)
        pg.wait_for_timeout(900)
        r = pg.evaluate(FIL)
        if nom: pg.screenshot(path=os.path.join(OUT, nom + ".png"))
        return r
    r = fil("serie-test", "6-fil-rien-vu")
    print("  rien vu:", r)
    verifie("rien vu: seul l'edit « aucun spoil »", r["liste"] == [ordre[0]] and r["bouton"] == "Voir 2 spoilers" and not r["on"])
    pg.evaluate("() => store.set('pg.serie-test/saison1/serie-test_2.mp4', { t:1400, d:1400, done:true, at:Date.now() })")
    r = fil("serie-test", "7-fil-episode-2-vu")
    print("  episode 2 vu:", r)
    verifie("episode 2 vu: + l'edit de l'episode 2", sorted(r["liste"]) == sorted(ordre[:2]) and r["bouton"] == "Voir 1 spoiler")
    pg.click("#edSpoil"); pg.wait_for_timeout(800)
    r = pg.evaluate(FIL); pg.screenshot(path=os.path.join(OUT, "8-fil-spoilers-visibles.png"))
    print("  bouton active:", r)
    verifie("bouton: tout s'affiche", sorted(r["liste"]) == sorted(ordre) and r["on"] and r["bouton"] == "Remasquer")
    pg.click("#edSpoil"); pg.wait_for_timeout(600)
    r = pg.evaluate(FIL)
    verifie("bouton re-clique: de nouveau masques", len(r["liste"]) == 2 and not r["on"])
    pg.click("#edSpoil"); pg.wait_for_timeout(400)
    r = fil("serie-test", None)
    verifie("une nouvelle ouverture repart protegee", len(r["liste"]) == 2 and not r["on"])
    r = fil(None, "9-fil-tous-les-edits")
    print("  fil de toute la bibliotheque:", r)
    verifie("tous les edits: l'oeuvre sans episode n'est jamais masquee", "edit4.mov" in r["liste"] and r["bouton"] == "Voir 1 spoiler")
    for n in (1, 3, 4):
        pg.evaluate("(n) => store.set('pg.serie-test/saison1/serie-test_' + n + '.mp4', { t:1400, d:1400, done:true, at:Date.now() })", n)
    r = fil("serie-test", None)
    verifie("serie finie: l'edit non annote arrive aussi", len(r["liste"]) == 3 and r["bouton"] == "Sans spoiler", r)
    # tout masque: le fil s'ouvre quand meme, avec le bouton. Les edits deja vus
    # quand ils etaient permis ne se recachent plus jamais (vus a 2): on repart
    # d'un spectateur neuf, sans edit vu.
    pg.evaluate("""() => { store.del('edvus'); edVusCache = null;
                           for (let n = 1; n <= 4; n++) store.del('pg.serie-test/saison1/serie-test_' + n + '.mp4');
                           const s = store.get('spoils', {}); for (const k in s) if (s[k] === 'aucun') s[k] = 'saison1/serie-test_3.mp4';
                           store.set('spoils', s); }""")
    r = fil("serie-test", "10-fil-tout-masque")
    verifie("tout masque: fil vide avec message", r["liste"] == [] and r["bouton"] == "Voir 3 spoilers")
    pg.click("#edSpoil"); pg.wait_for_timeout(800)
    verifie("tout masque puis bouton: les 3 reviennent", len(pg.evaluate(FIL)["liste"]) == 3)
    pg.evaluate("() => closeEdits()")

    print("3. la bibliotheque reecrit le fichier sans perdre les annotations")
    pg.evaluate("() => setFav('serie-test', true)")
    pg.wait_for_timeout(1200)
    fiche = pg.evaluate(LIRE_FICHE, "serie-test")
    verifie("favori ajoute et annotations gardees", fiche.get("favori") is True and len(fiche.get("spoil_edits", {})) == 2, fiche)

    print("4. lien de partage: l'invite suit les reperes de l'hote")
    pg.evaluate("() => adopterFiches({ 'serie-test': { spoil_edits: { 'edits/x.mov': 'aucun' } } })")
    verifie("spoilMap de l'invite", pg.evaluate("() => spoilMap()") == {"serie-test/edits/x.mov": "aucun"})
    b.close()
srv.shutdown()
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
sys.exit(0 if ok else 1)
