"""Le son des edits en boucle, et la jauge de volume de l'annotation.

Avec l'attribut loop, Chromium rend certains edits muets pour de bon des le
deuxieme tour (le son est decode, mais plus rien ne sort). Le defaut est dans
la piste son: le temoin prend celle d'un edit de Mushoku Tensei qui l'a, sous
une image fabriquee. Sans ce fichier sur le disque, le temoin est saute et un
clip ordinaire sert pour le reste.

Le son est mesure a la sortie de la balise (Web Audio), tour apres tour:
dans l'annotation, puis dans le fil d'edits. Ensuite la jauge de l'annotation:
glisser, clavier, molette, et le meme niveau que le fil.

    python test/scripts/edits_son_boucle.py   (copie isolee, Chrome sans fenetre)
"""
import functools, http.server, os, shutil, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REVELATEUR = os.path.join(PROJET, "videos", "mushoku-tensei-1080p-vostfr-multisub", "edits", "wins.fz_7718890111429070100.mp4")
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""), flush=True)

SITE = tempfile.mkdtemp(prefix="netflox-son-boucle-")
for nom in ("index.html", "annoter-edits.html", "manifest.webmanifest", "sw.js"):
    shutil.copy(os.path.join(PROJET, nom), SITE)
for d in ("js", "css", "icones"): shutil.copytree(os.path.join(PROJET, d), os.path.join(SITE, d))
FIX = os.path.join(SITE, "fixtures"); os.makedirs(FIX)
def ff(*a): subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *a], check=True)
revele = os.path.isfile(REVELATEUR)
if revele:
    # sa piste son telle quelle, sous une mire: rien de l'edit ne se voit
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", REVELATEUR],
                       capture_output=True, text=True).stdout.strip()
    ff("-f", "lavfi", "-i", "testsrc2=duration=%s:size=360x640:rate=30" % d, "-i", REVELATEUR,
       "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "copy",
       os.path.join(FIX, "boucle.mp4"))
else:
    print("  (l'edit qui revele le defaut n'est pas sur ce disque: temoin saute, clip ordinaire)")
    ff("-f", "lavfi", "-i", "testsrc2=duration=6:size=360x640:rate=30", "-f", "lavfi", "-i", "sine=frequency=440:duration=6:sample_rate=48000",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", os.path.join(FIX, "boucle.mp4"))
ff("-f", "lavfi", "-i", "testsrc2=duration=4:size=360x640:rate=30", "-f", "lavfi", "-i", "sine=frequency=330:duration=4:sample_rate=48000",
   "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", os.path.join(FIX, "autre.mp4"))
DUREE = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", os.path.join(FIX, "boucle.mp4")],
                             capture_output=True, text=True).stdout.strip())

class Discret(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8794), functools.partial(Discret, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:8794/"

MONTER = """async () => {
  const racine = await navigator.storage.getDirectory();
  for await (const [n] of racine.entries()) await racine.removeEntry(n, { recursive:true });
  const videos = await racine.getDirectoryHandle('videos', { create:true });
  const ecrire = async (dir, nom, data) => {
    const w = await (await dir.getFileHandle(nom, { create:true })).createWritable();
    await w.write(data); await w.close();
  };
  const serie = await videos.getDirectoryHandle('serie-test', { create:true });
  const s1 = await serie.getDirectoryHandle('saison1', { create:true });
  await ecrire(s1, 'serie-test_1.mp4', 'pas une vraie video');
  const ed = await serie.getDirectoryHandle('edits', { create:true });
  for (const n of ['boucle.mp4', 'autre.mp4']) await ecrire(ed, n, await (await fetch('/fixtures/' + n, { cache:'no-store' })).blob());
}"""
OUVRIR_DOSSIER = """async () => { S.dirHandle = await (await navigator.storage.getDirectory()).getDirectoryHandle('videos');
                                   S.mode = 'fs'; S.rootName = 'videos'; await scan(); }"""
# le son a la sortie de la balise, tour par tour; et chaque fois que l'ecran
# a montre « a l'arret » (une classe posee sur un element) pendant la mesure
MESURE = """async ([video, secondes, ecran, classe]) => {
  const v = (new Function('return ' + video))();
  const ctx = window.__ctx || (window.__ctx = new AudioContext()); await ctx.resume();
  const src = ctx.createMediaElementSource(v), an = ctx.createAnalyser(); an.fftSize = 2048;
  src.connect(an); an.connect(ctx.destination);
  const el = ecran ? (new Function('return ' + ecran))() : null;
  let arrets = 0;
  const obs = el && new MutationObserver(() => { if (el.classList.contains(classe)) arrets++; });
  if (obs) obs.observe(el, { attributes: true, attributeFilter: ['class'] });
  let fins = 0, tFin = 0; const trous = [];
  const surFin = () => { fins++; tFin = performance.now(); };
  const surJeu = () => { if (tFin){ trous.push(Math.round(performance.now() - tFin)); tFin = 0; } };
  v.addEventListener('ended', surFin); v.addEventListener('playing', surJeu);
  const buf = new Float32Array(an.fftSize), tours = [[]];
  let avant = v.currentTime; const t0 = performance.now();
  while (performance.now() - t0 < secondes * 1000){
    an.getFloatTimeDomainData(buf); let s = 0; for (const x of buf) s += x * x;
    const t = v.currentTime; if (t < avant - 1) tours.push([]); avant = t;
    tours[tours.length - 1].push(Math.sqrt(s / buf.length));
    await new Promise(r => setTimeout(r, 100));
  }
  if (obs) obs.disconnect();
  v.removeEventListener('ended', surFin); v.removeEventListener('playing', surJeu);
  return { tours: tours.map(l => +(l.reduce((a, b) => a + b, 0) / Math.max(1, l.length)).toFixed(4)),
           fins, trous, arrets, vitesse: v.playbackRate, muet: v.muted, enPause: v.paused };
}"""
def sonne(r, tour): return len(r["tours"]) > tour and r["tours"][tour] > 0.01

try:
  with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(viewport={"width": 1440, "height": 860})
    pg = ctx.new_page(); erreurs = []; pg.on("pageerror", lambda e: erreurs.append(str(e)))
    pg.goto(BASE + "index.html"); pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate(MONTER); pg.evaluate("() => localStorage.clear()"); pg.reload()
    pg.wait_for_function("() => typeof S !== 'undefined'")
    pg.evaluate("() => { localStorage.setItem('ad2.edAide', 'true'); }")
    pg.evaluate(OUVRIR_DOSSIER)
    secondes = DUREE * 2.4

    if revele:
        print("0. le temoin: ce fichier, avec l'attribut loop")
        pg.evaluate("""async () => { const v = document.createElement('video'); v.id = 'temoin'; v.loop = true; v.playsInline = true;
            v.src = URL.createObjectURL(await (await fetch('/fixtures/boucle.mp4')).blob()); document.body.appendChild(v); await v.play(); }""")
        r = pg.evaluate(MESURE, ["document.getElementById('temoin')", secondes, None, None])
        verifie("avec loop, il se tait au 2e tour (le defaut est bien la)", sonne(r, 0) and not sonne(r, 1), r["tours"])
        pg.evaluate("() => { const v = document.getElementById('temoin'); v.pause(); v.remove(); }")

    print("1. l'annotation: la boucle garde le son")
    pg.evaluate("() => ouvrirAnnoter('serie-test', 'serie-test/edits/boucle.mp4')")
    pg.wait_for_function("() => { const v = document.getElementById('annVid'); return v.readyState >= 2 && !v.paused; }", timeout=15000)
    verifie("muette a l'ouverture, comme avant", pg.evaluate("() => document.getElementById('annVid').muted"))
    pg.click("#annSon"); pg.wait_for_timeout(200)
    r = pg.evaluate(MESURE, ["document.getElementById('annVid')", secondes, "document.getElementById('annEcran')", "arret"])
    verifie("le son a chaque tour", len(r["tours"]) >= 3 and all(sonne(r, k) for k in range(3)), r["tours"])
    verifie("elle repart toute seule, sans montrer la pause", r["fins"] >= 2 and r["arrets"] == 0 and not r["enPause"], r)
    verifie("la relance est rapide", r["trous"] and max(r["trous"]) < 400, r["trous"])

    print("2. la jauge de l'annotation")
    pg.hover(".ann-volwrap"); pg.wait_for_timeout(350)
    verifie("au survol du haut-parleur, la jauge monte", pg.evaluate("() => getComputedStyle(document.getElementById('annVolBar')).opacity") == "1")
    t = pg.evaluate("() => { const r = document.querySelector('#annVolBar .ed-voltrack').getBoundingClientRect(); return [r.left + r.width / 2, r.top, r.height]; }")
    pg.mouse.move(t[0], t[1] + t[2] * 0.1); pg.mouse.down(); pg.mouse.move(t[0], t[1] + t[2] * 0.5, steps=4); pg.mouse.up(); pg.wait_for_timeout(200)
    e = pg.evaluate("() => ({ vol: document.getElementById('annVid').volume, pct: document.getElementById('annVolPct').textContent, store: edVolume(), lit: !document.getElementById('annVid').paused })")
    verifie("glisser: 50 %, sur la balise et a l'ecran", abs(e["vol"] - 0.5) < 0.03 and e["pct"] == "50" and abs(e["store"] - 0.5) < 0.03, e)
    verifie("toucher la jauge ne met pas en pause", e["lit"], e)
    pg.focus("#annNom") if pg.locator("#annNom[tabindex]").count() else pg.evaluate("() => document.activeElement && document.activeElement.blur()")
    pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(150)
    verifie("fleche bas: 45 %", abs(pg.evaluate("() => edVolume()") - 0.45) < 0.001, pg.evaluate("() => edVolume()"))
    pg.mouse.move(t[0], t[1] + t[2] + 30); pg.mouse.wheel(0, -100); pg.wait_for_timeout(150)
    verifie("molette sur le coin du son: 50 %", abs(pg.evaluate("() => edVolume()") - 0.5) < 0.001, pg.evaluate("() => edVolume()"))
    pg.keyboard.press("m"); pg.wait_for_timeout(100)
    coupe = pg.evaluate("() => [document.getElementById('annVid').muted, document.querySelector('.ann-volwrap').classList.contains('muet')]")
    pg.keyboard.press("ArrowUp"); pg.wait_for_timeout(150)
    e = pg.evaluate("() => ({ muet: document.getElementById('annVid').muted, vol: document.getElementById('annVid').volume })")
    verifie("coupe, puis monter le volume rallume le son", coupe == [True, True] and not e["muet"] and abs(e["vol"] - 0.55) < 0.01, [coupe, e])
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)

    print("3. le fil d'edits: la boucle garde le son, a la bonne vitesse")
    pg.evaluate("() => { marquerVu(S.byKey.get('serie-test').episodes, true); openEdits('serie-test'); }")
    pg.wait_for_timeout(600)
    i = pg.evaluate("() => edCtx.list.findIndex(e => e.name === 'boucle.mp4')")
    pg.evaluate("(i) => edGo(i, false)", i)
    pg.wait_for_function("() => { const v = edVideo(edCtx.i); return v && v.readyState >= 2 && !v.paused; }", timeout=15000)
    verifie("le fil garde le volume pose dans l'annotation", abs(pg.evaluate("() => edVideo(edCtx.i).volume") - 0.55) < 0.01, pg.evaluate("() => edVideo(edCtx.i).volume"))
    pg.click("#edRate"); pg.wait_for_timeout(150)
    r = pg.evaluate(MESURE, ["edVideo(edCtx.i)", DUREE / 1.5 * 2.4, "edSlide(edCtx.i)", "paused"])
    verifie("le son a chaque tour", len(r["tours"]) >= 3 and all(sonne(r, k) for k in range(3)), r["tours"])
    verifie("il repart tout seul, sans montrer la pause", r["fins"] >= 2 and r["arrets"] == 0 and not r["enPause"], r)
    verifie("la vitesse choisie reste apres la relance", r["vitesse"] == 1.5, r["vitesse"])
    verifie("aucune erreur dans la page", not erreurs, erreurs[:3])
    b.close()
finally:
    srv.shutdown()
    shutil.rmtree(SITE, ignore_errors=True)
print()
print("TOUT EST BON" if ok else "DES ECHECS")
raise SystemExit(0 if ok else 1)
