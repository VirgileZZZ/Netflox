"""Annotation « Suite » et filtre « Voir », de bout en bout, sans toucher a la vraie bibliotheque.

Une fausse bibliotheque est montee dans le stockage prive du navigateur (OPFS):
une serie de 4 episodes avec 3 edits, et une oeuvre qui n'a que des edits.
On annote dans l'ecran « Annoter les edits » de la bibliotheque, on relit le
bibliotheque.json ecrit, puis on regarde ce que le fil garde, et ce qu'un invite voit.

    python test/scripts/annoter_suite.py   -> captures dans test/annoter-suite/
"""
import functools, http.server, json, os, shutil, sys, threading

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
RACINE = PROJET
OUT = os.path.join(RACINE, "test", "annoter-suite")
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
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8788), functools.partial(SansListe, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:8788/"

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
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1440, "height": 860})
    ctx.add_init_script(PICKER)
    pg = ctx.new_page()
    pg.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")   # l'aide du fil d'edits: deja vue
    pg.on("pageerror", lambda e: print("pageerror:", e))
    OUVRIR_DOSSIER = """async () => { S.dirHandle = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
                                       S.mode = 'fs'; S.rootName = 'videos'; await scan(); }"""
    print("1. annoter, dans la bibliotheque")
    pg.goto(BASE + "index.html"); pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate(MONTER); pg.evaluate("() => localStorage.clear()"); pg.reload()
    pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate("() => localStorage.setItem('ad2.edAide', 'true')")
    pg.evaluate(OUVRIR_DOSSIER)
    verifie("l'hote (dossier ouvert) peut annoter", pg.evaluate("() => peutAnnoter()"))
    pg.click("#btnReglages"); pg.wait_for_timeout(300)
    verifie("Parametres: la section Administration propose d'annoter", pg.locator('#reglagesPanel [data-admin="annoter"]').count() == 1)
    pg.click('#reglagesPanel [data-admin="annoter"]'); pg.wait_for_selector("#annoter:not([hidden])"); pg.wait_for_timeout(800)
    verifie("l'adresse dit ou l'on est", pg.evaluate("() => location.hash").startswith("#/annoter"), pg.evaluate("() => location.hash"))
    ordre = pg.evaluate("() => ANN.serie.edits.map(e => e.name)")
    verifie("l'oeuvre sans episode est grisee", pg.locator('[data-ann-serie="que-des-edits"][disabled]').count() == 1)
    pg.click("#annSuite"); pg.wait_for_timeout(500)                                   # 1er: la suite
    pg.click('#annSaisons [data-ann-ep="saison1/serie-test_2.mp4"]'); pg.wait_for_timeout(500)   # 2e: ep 2
    pg.click('#annPellicule [data-ann-i="2"]'); pg.wait_for_timeout(300)
    pg.click('#annSaisons [data-ann-ep="saison1/serie-test_2.mp4"]'); pg.wait_for_timeout(1200)   # 3e: ep 2 aussi
    fiche = pg.evaluate(LIRE_FICHE, "serie-test")
    verifie("« Suite » enregistre dans bibliotheque.json", fiche and fiche.get("spoil_edits", {}).get("edits/" + ordre[0]) == "suite", fiche and fiche.get("spoil_edits"))
    nb = pg.evaluate("() => document.querySelector('#annSaisons [data-ann-ep=\"saison1/serie-test_2.mp4\"] .ann-nb').textContent")
    verifie("l'episode 2 affiche « 2 » edits", nb == "2", nb)
    opts = pg.evaluate("() => [...document.querySelectorAll('#annVoir option')].map(o => o.textContent)")
    print("  menu Voir:", opts)
    verifie("menu Voir: tous, a faire, l'episode 2, la suite", any("Ép. 2 (2)" in o for o in opts) and any(o.startswith("Suite (1)") for o in opts))
    pg.select_option("#annVoir", "saison1/serie-test_2.mp4"); pg.wait_for_timeout(500)
    pell = pg.evaluate("() => [...document.querySelectorAll('#annPellicule [data-ann-i]')].map(b => +b.dataset.annI)")
    verifie("Voir « Ép. 2 »: seulement ses 2 edits", pell == [1, 2], pell)
    pg.screenshot(path=os.path.join(OUT, "1-voir-episode-2.png"))
    # corriger l'un d'eux en « Suite », en restant dans la revue de l'episode 2
    pg.click('#annPellicule [data-ann-i="1"]'); pg.wait_for_timeout(300); pg.keyboard.press("s"); pg.wait_for_timeout(1200)
    verifie("touche S: corrige en Suite", pg.evaluate(LIRE_FICHE, "serie-test")["spoil_edits"].get("edits/" + ordre[1]) == "suite")
    verifie("on reste dans la revue de l'episode 2", pg.evaluate("() => ANN.voir") == "saison1/serie-test_2.mp4" and pg.evaluate("() => ANN.i") == 2)
    # Espace apres un clic a la souris: pause, pas un second clic (le clic ne
    # laisse plus le focus sur le bouton). Des boutons de la pellicule: ils ne
    # changent que l'edit montre, aucune annotation.
    av = pg.evaluate(LIRE_FICHE, "serie-test")["spoil_edits"]
    pell = pg.evaluate("() => [...document.querySelectorAll('#annPellicule [data-ann-i]')].map(b => +b.dataset.annI)")
    pg.click('#annPellicule [data-ann-i="%d"]' % pell[-1]); pg.wait_for_timeout(500)
    verifie("un clic souris ne laisse pas le focus sur le bouton",
            not pg.evaluate("() => !!document.activeElement.closest('#annoter button')"),
            pg.evaluate("() => document.activeElement && document.activeElement.outerHTML.slice(0, 60)"))
    pause = pg.evaluate("() => { const v = document.querySelector('#annoter video'); return v ? v.paused : null; }")
    pg.keyboard.press(" "); pg.wait_for_timeout(400)
    verifie("Espace met en pause ou relance, sans reposer d'annotation",
            pg.evaluate("() => { const v = document.querySelector('#annoter video'); return v ? v.paused : null; }") != pause
            and pg.evaluate(LIRE_FICHE, "serie-test")["spoil_edits"] == av)
    # au clavier, Espace active le bouton qui a le focus (07.16)
    pg.select_option("#annVoir", ""); pg.wait_for_timeout(400)          # tous les edits: plusieurs boutons
    autre = pg.evaluate("() => +[...document.querySelectorAll('#annPellicule [data-ann-i]')].find(b => +b.dataset.annI !== ANN.i).dataset.annI")
    pg.focus('#annPellicule [data-ann-i="%d"]' % autre); pg.keyboard.press(" "); pg.wait_for_timeout(400)
    verifie("au clavier, Espace active le bouton choisi", pg.evaluate("() => ANN.i") == autre and
            pg.evaluate(LIRE_FICHE, "serie-test")["spoil_edits"] == av, pg.evaluate("() => ANN.i"))
    pg.screenshot(path=os.path.join(OUT, "2-corrige-en-suite.png"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    verifie("Echap ferme l'ecran", pg.locator("#annoter").is_hidden() and not pg.evaluate("() => location.hash").startswith("#/annoter"))
    m = ctx.new_page(); m.set_viewport_size({"width": 390, "height": 844})
    m.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    m.goto(BASE + "index.html"); m.wait_for_function("() => typeof S !== 'undefined'"); m.evaluate(OUVRIR_DOSSIER)
    m.evaluate("() => ouvrirAnnoter('serie-test')"); m.wait_for_timeout(900)
    larg = m.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1 && document.getElementById('annoter').scrollWidth <= innerWidth + 1")
    verifie("telephone: rien ne deborde en largeur", larg)
    m.screenshot(path=os.path.join(OUT, "3-annoter-mobile.png")); m.close()

    print("2. la bibliotheque: serie finie, la suite reste cachee")
    pg.goto(BASE + "index.html"); pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate("() => localStorage.removeItem('ad2.spoils')")    # preuve que ca vient du fichier
    pg.evaluate(OUVRIR_DOSSIER)
    for n in (1, 2, 3, 4):
        pg.evaluate("(n) => store.set('pg.serie-test/saison1/serie-test_' + n + '.mp4', { t:1400, d:1400, done:true, at:Date.now() })", n)
    r = pg.evaluate("() => { openEdits('serie-test'); return { l: edCtx.list.map(e => e.name), b: document.getElementById('edSpoilTxt').textContent }; }")
    verifie("serie finie: les 2 « Suite » restent caches", r["l"] == [ordre[2]] and "Voir 2 spoilers" in r["b"], r)
    verifie("le fil montre « Annoter » a l'hote", pg.locator("#edAnnoter").is_visible())
    pg.click("#edSpoil"); pg.wait_for_timeout(600)
    verifie("bouton Spoilers: ils apparaissent", len(pg.evaluate("() => edCtx.list")) == 3)
    cur = pg.evaluate("() => edCtx.list[edCtx.i].rel")
    pg.click("#edAnnoter"); pg.wait_for_selector("#annoter:not([hidden])"); pg.wait_for_timeout(500)
    verifie("« Annoter » ouvre l'ecran sur l'edit qu'on regardait", pg.evaluate("() => ANN.serie.edits[ANN.i].rel") == cur and pg.locator("#edits").is_hidden())
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)

    print("3. un invite ne voit rien de tout ca")
    r = pg.evaluate("""() => { S.shared = true; S.estHote = false; S.peutNoter = true;
                               const res = { peut: peutAnnoter(), bloc: blocAdmin() };
                               ouvrirAnnoter(); res.ouvert = !document.getElementById('annoter').hidden;
                               openEdits('serie-test'); res.bouton = !document.getElementById('edAnnoter').hidden; closeEdits();
                               return res; }""")
    verifie("invite: pas d'annotation, pas d'Administration, pas de bouton", r == {"peut": False, "bloc": "", "ouvert": False, "bouton": False}, r)
    r = pg.evaluate("() => { S.estHote = true; return { peut: peutAnnoter(), bloc: blocAdmin().includes('Annoter') }; }")
    verifie("machine de l'hote sur le lien de partage: oui", r == {"peut": True, "bloc": True}, r)
    b.close()
srv.shutdown()
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
sys.exit(0 if ok else 1)
