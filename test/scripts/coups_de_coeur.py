"""Fil d'edits: il repart du premier quand on le rouvre, et les coups de coeur
(pastille, fil a part, fusion du compte sans perdre un like).
    python test/scripts/coups_de_coeur.py   (copie isolee)"""
import json, os, shutil, subprocess, sys, tempfile, threading
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PROJET, "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
T = tempfile.mkdtemp(prefix="netflox-coeurs-")
shutil.copy(os.path.join(PROJET, "index.html"), T)
for d in ("js", "css", "icones"): shutil.copytree(os.path.join(PROJET, d), os.path.join(T, d))
clip = os.path.join(T, "clip.mp4")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=0x553366:size=360x640:rate=5:duration=3",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", clip], check=True)
for serie, n in (("serie-a-1080p-vostfr", 40), ("serie-b-1080p-vostfr", 6)):
    V = os.path.join(T, "videos", serie)
    os.makedirs(os.path.join(V, "edits")); os.makedirs(os.path.join(V, "saison1"))
    shutil.copy(clip, os.path.join(V, "saison1", serie[:7] + "_1.mp4"))
    for k in range(1, n + 1): shutil.copy(clip, os.path.join(V, "edits", "edit%02d.mp4" % k))
os.remove(clip)
partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8797), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
A = "serie-a-1080p-vostfr"
ETAT = "() => ({ i: edCtx && edCtx.i, compteur: document.getElementById('edCount').textContent, haut: Math.round(document.getElementById('edRail').scrollTop / document.getElementById('edRail').clientHeight) })"
PILL = "() => { const b = document.getElementById('edAimes'); return { cache: b.hidden, on: b.classList.contains('on'), txt: document.getElementById('edAimesTxt').textContent, spoil: document.getElementById('edSpoil').hidden } }"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
    for mobile in (False, True):
        print("== " + ("telephone" if mobile else "PC"))
        ctx = b.new_context(**({"viewport": {"width": 390, "height": 760}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2} if mobile else {"viewport": {"width": 1280, "height": 800}}))
        ctx.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
        pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
        pg.goto("http://127.0.0.1:8797/"); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length", timeout=30000)
        pg.evaluate("(k) => { for (const a of S.animes) marquerVu(a.episodes, true); S.view = 'anime'; S.animeKey = k; render(); }", A)
        pg.wait_for_timeout(400)
        ouvrir = lambda: (pg.locator("[data-edits='%s']:visible" % A).first.click(), pg.wait_for_timeout(700))
        if mobile:
            # l'hote change d'appareil: ses coups de coeur l'y suivent (ranges dans les fiches)
            ouvrir()
            verifie("autre appareil de l'hote: les 2 coups de coeur du PC sont la", pg.evaluate(PILL)["txt"] == "2", pg.evaluate(PILL))
            pg.evaluate("() => closeEdits()")
            # puis on repart d'un appareil neuf, sans coeur nulle part
            for serie in (A, "serie-b-1080p-vostfr"):
                f = os.path.join(T, "videos", serie, "bibliotheque.json")
                if os.path.exists(f):
                    d = json.load(open(f, encoding="utf-8")); d.pop("coeurs_edits", None)
                    json.dump(d, open(f, "w", encoding="utf-8"))
            pg.evaluate("() => { localStorage.removeItem('ad2.edstats'); edStatsCache = null; }")
            pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length", timeout=30000)
            pg.evaluate("(k) => { for (const a of S.animes) marquerVu(a.episodes, true); S.view = 'anime'; S.animeKey = k; render(); }", A)
            pg.wait_for_timeout(400)
        ouvrir()
        verifie("pas de coup de coeur: pastille cachee", pg.evaluate(PILL)["cache"])
        # 1. on quitte a l'edit 20, on revient: le fil repart du premier, rail en haut
        pg.evaluate("() => edGo(19, false)"); pg.wait_for_timeout(500)
        pg.click("#edClose"); pg.wait_for_timeout(400)
        r = pg.evaluate("""async () => { const rail = document.getElementById('edRail'), ED = document.getElementById('edits');
            ED.hidden = false; rail.innerHTML = Array.from({length: 40}, (_, i) => '<section class="ed-slide"></section>').join('');
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            const t = rail.scrollTop; rail.innerHTML = ''; ED.hidden = true; return t; }""")
        verifie("ferme a l'edit 20: le rail ne garde plus sa position", r == 0, r)
        ouvrir(); e = pg.evaluate(ETAT)
        verifie("rouvert: premier edit, rail en haut", e["i"] == 0 and e["haut"] == 0 and e["compteur"].startswith("1 /"), e)
        # 2. trois likes, a des moments differents
        aimes = []
        for k in (2, 5, 9):
            pg.evaluate("(k) => edGo(k, false)", k); pg.wait_for_timeout(250)
            pg.click("#edJaime"); pg.wait_for_timeout(120)
            aimes.append(pg.evaluate("() => edCtx.list[edCtx.i].rel"))
        pl = pg.evaluate(PILL)
        verifie("3 likes: la pastille dit 3", not pl["cache"] and pl["txt"] == "3" and not pl["on"], pl)
        pg.click("#edAimes"); pg.wait_for_timeout(600)
        l = pg.evaluate("() => ({ rels: edCtx.list.map(e => e.rel), titre: document.getElementById('edTitle').textContent, sub: document.getElementById('edSub').textContent, i: edCtx.i, h: location.hash })")
        pl = pg.evaluate(PILL)
        verifie("coups de coeur: les 3, du plus recent", l["rels"] == aimes[::-1], l["rels"])
        verifie("  au premier, sous-titre et pastille allumee", l["i"] == 0 and l["sub"] == "3 coups de cœur" and pl["on"] and pl["txt"] == "Tout le fil", (l["sub"], pl))
        verifie("  le bouton spoilers s'efface", pl["spoil"])
        # un coeur retire ici: l'edit reste, le compte baisse
        pg.click("#edJaime"); pg.wait_for_timeout(150)
        verifie("  coeur retire (le plus recent): l'edit reste sous le doigt", pg.evaluate("() => edCtx.list.length") == 3 and not pg.evaluate("() => edAime(edCtx.list[0].rel)"))
        pg.click("#edAimes"); pg.wait_for_timeout(600)
        pl = pg.evaluate(PILL); n = pg.evaluate("() => edCtx.list.length")
        verifie("retour au fil: les 40, pastille a 2", n == 40 and pl["txt"] == "2" and not pl["on"] and not pl["spoil"], (n, pl))
        # persiste: on ferme, on recharge
        pg.click("#edClose"); pg.wait_for_timeout(300)
        pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length", timeout=30000)
        verifie("apres rechargement: les 2 likes sont la", pg.evaluate("(r) => r.map(edAime)", aimes) == [True, True, False], pg.evaluate("(r) => r.map(edAime)", aimes))
        # la serie B n'a pas de coup de coeur: pastille cachee; le fil global en compte 2
        pg.evaluate("() => openEditsTous()"); pg.wait_for_timeout(600)
        verifie("fil global: 2 coups de coeur", pg.evaluate(PILL)["txt"] == "2")
        pg.evaluate("() => closeEdits()")
        pg.evaluate("() => openEdits('serie-b-1080p-vostfr')"); pg.wait_for_timeout(500)
        verifie("serie sans like: pastille cachee", pg.evaluate(PILL)["cache"])
        pg.evaluate("() => closeEdits()")
        ctx.close()
    b.close()
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
# A: appareil qui a like X a 1000 ; B: vieille fiche de X sans like, mesures plus recentes
vieille = {"n": 3, "t": 9, "j": 0, "at": 500}
likee = {"n": 2, "t": 5, "j": 1000, "jt": 1000, "at": 400}
retiree = {"n": 4, "t": 12, "j": 0, "jt": 2000, "at": 1900}
cas = [
  ("le compte a le like, un appareil renvoie sa vieille fiche", {"X": likee}, {"X": vieille}, (1000, 3)),
  ("l'appareil like, le compte avait une vieille fiche",         {"X": vieille}, {"X": likee}, (1000, 2)),
  ("un retrait plus recent l'emporte sur le like",               {"X": likee}, {"X": retiree}, (0, 4)),
  ("un like plus recent l'emporte sur un vieux retrait",         {"X": dict(retiree, jt=10)}, {"X": dict(likee, jt=50, j=50)}, (50, 2)),
  ("edit absent d'un cote: garde tel quel",                      {"X": likee}, {"Y": vieille}, (1000, 2)),
]
def py(a, r): return partager.fusionner_edstats(a, r)
# l'app (app/, en Rust) fusionne elle-meme: son exe le fait sans fenetre
APP_EXE = next((x for x in (os.path.join(PROJET, "app", "target", d, "Netflox.exe") for d in ("release", "debug")) if os.path.exists(x)), None)
def rust(a, r):
    if not APP_EXE:
        return "pas d'exe de l'app (cd app, cargo build --release)"
    d = tempfile.mkdtemp(prefix="netflox-fusion-")
    try:
        json.dump([a, r, "edstats"], open(os.path.join(d, "e.json"), "w", encoding="utf-8"))
        subprocess.run([APP_EXE, "--essai-fusion", os.path.join(d, "e.json"), os.path.join(d, "s.json")], check=True, timeout=20)
        return json.load(open(os.path.join(d, "s.json"), encoding="utf-8"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
src_page = open(os.path.join(PROJET, "js", "16-compte.js"), encoding="utf-8").read()
src_fil = open(os.path.join(PROJET, "js", "13-fil-edits.js"), encoding="utf-8").read()
def extraire(src, nom):
    i = src.index("function " + nom)
    premiere = src[i:src.index("\n", i)]
    if premiere.rstrip().endswith("}"):          # une fonction d'une ligne
        return premiere + "\n"
    j = src.index("\n}\n", i) + 3
    return src[i:j]
# momentDuCoeur vit dans 13-fil-edits.js (l'ecriture du fil s'en sert aussi)
js_page = extraire(src_fil, "momentDuCoeur") + extraire(src_page, "fusionnerEdstats")
print("== fusion du compte (partager.py, l'app en Rust, js/16-compte.js)")
for nom, ancien, recent, (j, n) in cas:
    rp = py(ancien, recent)
    res = [rp, rust(ancien, recent)]
    for code in (js_page,):
        out = subprocess.run(["node", "-e", code + "\nconsole.log(JSON.stringify(fusionnerEdstats(%s, %s)))" % (json.dumps(ancien), json.dumps(recent))],
                             capture_output=True, text=True)
        res.append(json.loads(out.stdout))
    pareils = all(json.dumps(x, sort_keys=True) == json.dumps(rp, sort_keys=True) for x in res)
    bon = rp["X"]["j"] == j and rp["X"]["n"] == n and pareils
    verifie(nom, bon, rp["X"] if pareils else ("les trois fusions different", res))
# la fusion du serveur passe bien par elle
d = partager.fusionner_donnees({"edstats": {"X": likee}}, {"edstats": {"X": vieille}})
verifie("fusionner_donnees la suit", d["edstats"]["X"]["j"] == 1000)
print()
print("TOUT EST BON" if ok else "DES ECHECS")
raise SystemExit(0 if ok else 1)
