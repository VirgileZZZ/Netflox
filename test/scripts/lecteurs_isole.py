"""Lecteurs video, scans et documents, sur une bibliotheque factice (jamais la vraie):
   python test/scripts/lecteurs_isole.py   (ffmpeg et Playwright requis)"""
import os, sys, shutil, subprocess, tempfile, threading, json, time
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager
from playwright.sync_api import sync_playwright

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

CACHE = os.path.join(tempfile.gettempdir(), 'netflox-medias-test')   # les medias generes, gardes d'un essai a l'autre
T = tempfile.mkdtemp(prefix='netflox-lect-')
for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'comptes.html'):
    shutil.copy(os.path.join(SRC, f), T)
for d in ('js', 'css', 'assets', 'icones'):
    shutil.copytree(os.path.join(SRC, d), os.path.join(T, d))

FF = shutil.which('ffmpeg')
def ff(*args):
    subprocess.run([FF, '-y', '-loglevel', 'error', *args], check=True)
os.makedirs(CACHE, exist_ok=True)
def media(nom, *args):
    p = os.path.join(CACHE, nom)
    if not os.path.exists(p): ff(*args, p)
    return p
v1 = media('ep1.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440',
           '-t', '40', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
v2 = media('ep2.mp4', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=330',
           '-t', '40', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
a1 = media('vf.m4a', '-f', 'lavfi', '-i', 'sine=frequency=660', '-t', '40', '-c:a', 'aac')
pages = []
for i in range(1, 13):
    pages.append(media('p%02d.png' % i, '-f', 'lavfi', '-i', 'color=c=0x%02x4060:s=300x%d' % (i * 18, 400 + (i % 3) * 300), '-frames:v', '1'))

S1 = os.path.join(T, 'videos', 'serie-test', 'saison1')
os.makedirs(os.path.join(S1, 'sous-titres')); os.makedirs(os.path.join(S1, 'audio'))
shutil.copy(v1, os.path.join(S1, 'serie-test_1.mp4')); shutil.copy(v2, os.path.join(S1, 'serie-test_2.mp4'))
shutil.copy(a1, os.path.join(S1, 'audio', 'serie-test_1.fr.m4a')); shutil.copy(a1, os.path.join(S1, 'audio', 'serie-test_2.fr.m4a'))
open(os.path.join(S1, 'sous-titres', 'serie-test_1.en.vtt'), 'w', encoding='utf-8').write(
    'WEBVTT\n\n00:00:01.000 --> 00:00:30.000 line:0\nPANNEAU EN HAUT\n\n00:00:01.000 --> 00:00:30.000\nDialogue en bas\n')
for c in (1, 2):
    d = os.path.join(T, 'videos', 'serie-test', 'tome-1', 'chapitre-%d' % c); os.makedirs(d)
    for i, p in enumerate(pages, 1):
        shutil.copy(p, os.path.join(d, '%03d.png' % i))
d = os.path.join(T, 'videos', 'serie-test', 'livre'); os.makedirs(d)
open(os.path.join(d, 'volume-1.md'), 'w', encoding='utf-8').write(
    '\n\n'.join('# Partie %d\n\n' % i + ('Lorem ipsum dolor sit amet. ' * 120) for i in range(1, 6)))

partager.RACINE = T; partager.construire_index()
PORT = 8793
srv = partager.Serveur(('127.0.0.1', PORT), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

erreurs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    pg = b.new_page(viewport={'width': 1280, 'height': 720})
    pg.on('pageerror', lambda e: erreurs.append(str(e)))
    pg.on('console', lambda m: erreurs.append('console: ' + m.text) if m.type == 'error' else None)
    pg.context.on('response', lambda r: erreurs.append('HTTP %d %s' % (r.status, r.url)) if r.status >= 400 else None)
    pg.on('requestfailed', lambda r: erreurs.append('echec ' + r.url))
    pg.goto('http://127.0.0.1:%d/' % PORT)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 0", timeout=30000)
    pg.wait_for_timeout(800)
    info = pg.evaluate("() => { const a = S.animes[0]; return { key: a.key, eps: a.episodes.length, auds: a.episodes[0].auds.length, subs: a.episodes[0].subs.length, scans: a.scanGroups.length, docs: a.docs.length }; }")
    print('bibliotheque:', info)
    K = info['key']

    print('1. lecteur video')
    pg.evaluate("(k) => { S.view = 'anime'; S.animeKey = k; render(); }", K)
    pg.wait_for_timeout(500)
    tuile = pg.locator('[data-ep]').first
    if tuile.count() == 0: tuile = pg.locator('.ep').first
    tuile.click()
    pg.wait_for_function("() => !P.hidden && V.readyState >= 2 && !V.paused", timeout=15000)
    adr1 = pg.evaluate("() => location.hash")
    dedans = pg.evaluate("() => P.contains(document.activeElement)")
    verifie('03.1 le lecteur prend le focus a l\'ouverture', dedans, pg.evaluate("() => document.activeElement && document.activeElement.outerHTML.slice(0, 80)"))
    src1 = pg.evaluate("() => V.currentSrc")
    pg.keyboard.press(' '); pg.wait_for_timeout(300)
    verifie('03.1 Espace met en pause (sans recharger)', pg.evaluate("() => V.paused") and pg.evaluate("() => V.currentSrc") == src1)
    pg.keyboard.press(' '); pg.wait_for_timeout(300)
    verifie('03.1 Espace relance', not pg.evaluate("() => V.paused"))
    verifie('03.28 bouton lecture annonce « Pause »', pg.evaluate("() => $('#pPlay').getAttribute('aria-label')") == 'Pause')
    verifie('03.28 barre de temps en slider', pg.evaluate("() => scrub.getAttribute('role') === 'slider' && scrub.tabIndex === 0"))

    # VF
    pg.click('#pAudio'); pg.wait_for_timeout(200)
    pg.click('[data-aud="0"]')
    pg.wait_for_function("() => altLang === 'fr' && !A.paused && V.muted", timeout=10000)
    verifie('03.2 VF choisie et retenue pour la serie', pg.evaluate("(k) => store.get('aud.' + k)", K) == 'fr')
    # son coupe retenu
    pg.keyboard.press('m'); pg.wait_for_timeout(150)
    verifie('03.40 M coupe la piste qui sonne', pg.evaluate("() => A.muted && store.get('muet') === true"))
    pg.evaluate("() => playNext(true)")
    pg.wait_for_function("() => S.current && S.current.idx === 1 && V.readyState >= 2", timeout=15000)
    pg.evaluate("() => V.pause()")
    pg.wait_for_function("() => altLang === 'fr'", timeout=10000)
    verifie('03.2 episode suivant: la VF revient seule', True)
    pg.evaluate("() => V.pause()")
    pg.wait_for_timeout(600)
    verifie('03.40 episode suivant: toujours coupe', pg.evaluate("() => sortie().muted"))
    adr2 = pg.evaluate("() => location.hash")
    verifie('03.3 l\'adresse suit l\'episode suivant', adr1 != adr2, (adr1, adr2))
    pg.keyboard.press('m'); pg.wait_for_timeout(150)
    # piste introuvable -> retour VO
    pg.evaluate("() => altChoisir({ lang: 'de', rel: 'x/y.m4a', name: 'y.de.m4a', ref: { kind: 'url', url: 'videos/introuvable.de.m4a' } })")
    pg.wait_for_timeout(2500)
    verifie('03.5 piste illisible: retour a la VO avec le son', pg.evaluate("() => altLang === null && !V.muted"),
            pg.evaluate("() => ({ alt: altLang, vm: V.muted, toast: ($('#toast') || {}).textContent })"))
    # touche maintenue
    cur = pg.evaluate("() => S.current.rel")
    pg.evaluate("() => (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'n', repeat: true, bubbles: true }))")
    pg.wait_for_timeout(300)
    verifie('03.22 N maintenu ne saute pas d\'episode', pg.evaluate("() => S.current.rel") == cur)
    # vu merite
    pg.evaluate("() => { const ep = S.queue[0]; store.del('pg.' + ep.rel); }")
    pg.evaluate("() => openPlayer(S.queue[0])")
    pg.wait_for_function("() => S.current.idx === 0 && V.readyState >= 1 && V.duration > 30", timeout=15000)
    pg.evaluate("() => { V.pause(); V.currentTime = V.duration * 0.95; }"); pg.wait_for_timeout(400)
    pg.evaluate("() => saveNow()")
    verifie('03.9 sauter a 95 % ne marque pas vu', not pg.evaluate("() => getProgress(S.current).done"), pg.evaluate("() => getProgress(S.current)"))
    pg.evaluate("() => { suiteRefusee = true; V.currentTime = V.duration - 3; V.play(); }")
    pg.wait_for_function("() => V.ended", timeout=10000)
    verifie('03.9 lire jusqu\'au bout marque vu', pg.evaluate("() => getProgress(S.queue[0]).done"))
    # revoir apres la fin
    pg.evaluate("() => { V.currentTime = 5; }")
    pg.wait_for_timeout(2500)
    verifie('03.32 revoir apres la fin recharge et rejoue', pg.evaluate("() => !V.paused && V.currentTime > 4 && V.currentTime < 10"),
            pg.evaluate("() => ({ t: V.currentTime, p: V.paused })"))
    # generique saute une fois
    pg.evaluate("() => { (S.shared ? S.host.intro : {})[S.current.rel] = { start: 8, end: 14 }; if (!S.shared) store.set('intro.' + S.current.rel, { start: 8, end: 14 }); store.set('introAuto', true); suiteRefusee = false; V.currentTime = 6; V.play(); }")
    pg.wait_for_function("() => V.currentTime >= 14", timeout=8000)
    verifie('03.24 generique saute automatiquement', pg.evaluate("() => segSaute.intro"))
    pg.evaluate("() => { V.currentTime = 9; }"); pg.wait_for_timeout(1500)
    verifie('03.24 y revenir a la main: pas de nouveau saut', pg.evaluate("() => V.currentTime < 13"), pg.evaluate("() => V.currentTime"))
    pg.evaluate("() => store.set('introAuto', false)")
    # sous-titres en haut, retenus par serie
    pg.evaluate("() => { V.pause(); poke(); }")
    pg.click('#pSubs'); pg.wait_for_timeout(200)
    pg.click('[data-sub="0"]'); pg.evaluate("() => { V.currentTime = 3; }"); pg.wait_for_timeout(1200)
    verifie('03.25 replique « line:0 » dans le calque du haut', pg.evaluate("() => (document.querySelector('.pcues-haut') || {}).textContent || ''").find('PANNEAU') >= 0,
            pg.evaluate("() => [ (document.querySelector('.pcues-haut') || {}).textContent, CUES.textContent ]"))
    verifie('03.26 sous-titres retenus pour la serie', pg.evaluate("(k) => store.get('sublang.' + k)", K) == 'en')
    # touches media: liberees a la fermeture
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
    verifie('Echap ferme d\'abord le menu ouvert', pg.evaluate("() => !P.hidden && $('#subMenu').hidden"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
    verifie('lecteur ferme par Echap, focus rendu a la page', pg.evaluate("() => P.hidden && !P.contains(document.activeElement)"))
    verifie('03.7 session media videe a la fermeture', pg.evaluate("() => !('mediaSession' in navigator) || navigator.mediaSession.metadata === null"))
    pg.evaluate("() => playerError('Essai', 'msg', [['Réessayer', () => { window.__reessaye = 1; }]])")
    pg.evaluate("() => { P.hidden = false; }")
    pg.click('[data-err="0"]'); pg.wait_for_timeout(100)
    verifie('03.4 bouton Reessayer du message d\'erreur', pg.evaluate("() => window.__reessaye === 1 && $('#pErr').hidden"))
    pg.evaluate("() => { P.hidden = true; }")

    print('2. scans')
    spec = pg.evaluate("() => { const a = S.animes[0], g = a.scanGroups[0]; return chapSpec(a, g, g.chapters[0]); }")
    pg.evaluate("() => store.set('svMode', 'page')")
    pg.evaluate("(s) => openScan(s, 0)", spec); pg.wait_for_timeout(700)
    verifie('03.1 le lecteur de scans prend le focus', pg.evaluate("() => SV.contains(document.activeElement)"))
    pg.evaluate("() => { const r = $('#svRange'); for (const v of [9, 3, 7, 5, 10]){ r.value = v; r.dispatchEvent(new Event('input')); } }")
    pg.wait_for_timeout(900)
    affichee = pg.evaluate("() => { const im = $('#svStage img'); return im && im.dataset.rel; }")
    voulue = pg.evaluate("() => svCtx.c.pages[svPage].rel")
    verifie('03.13 curseur tire vite: la page affichee est la derniere voulue', affichee == voulue and pg.evaluate("() => svPage") == 10, (affichee, voulue))
    pg.evaluate("() => goPage(1)"); pg.wait_for_timeout(400)
    pg.evaluate("() => goPage(1)"); pg.wait_for_timeout(400)
    verifie('ecran de fin ouvert, focus sur « Chapitre suivant »', pg.evaluate("() => !$('#svEnd').hidden && document.activeElement && document.activeElement.id === 'svEndNext'"))
    pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(300)
    verifie('03.23 ← depuis la fin montre la derniere page', pg.evaluate("() => $('#svEnd').hidden && svPage === svCtx.c.pages.length - 1"))
    pg.evaluate("() => (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'n', repeat: true, bubbles: true }))"); pg.wait_for_timeout(300)
    verifie('03.22 n maintenu ne change pas de chapitre', pg.evaluate("(s) => chapSpec(svCtx.a, svCtx.g, svCtx.c) === s", spec))
    # defilement
    pg.evaluate("() => basculerModeScan()"); pg.wait_for_timeout(900)
    verifie('03.14 bloc de fin sous la derniere case', pg.evaluate("() => !!$('#svFin') && !!$('#svFinBack')"))
    h0 = pg.evaluate("() => $('#svStage').scrollTop")
    pg.evaluate("() => { $('#svStage').scrollTop = 0; }"); pg.wait_for_timeout(300)
    pg.evaluate("() => $('#svStage').focus()")
    pg.keyboard.press(' '); pg.wait_for_timeout(700)
    pas = pg.evaluate("() => $('#svStage').scrollTop")
    ch = pg.evaluate("() => $('#svStage').clientHeight")
    verifie('03.20 Espace descend d\'un ecran en defilement', abs(pas - ch * 0.9) < 30, (pas, ch))
    # zoom ancre
    pg.evaluate("() => { $('#svStage').scrollTop = $('#svStage').scrollHeight * 0.4; }"); pg.wait_for_timeout(500)
    avant = pg.evaluate("() => pageSousLaVue()")
    pg.evaluate("() => zoomAt(innerWidth/2, innerHeight/2, 1.6)"); pg.wait_for_timeout(300)
    verifie('03.36 zoomer en defilement garde la page lue', pg.evaluate("() => pageSousLaVue()") == avant, (avant, pg.evaluate("() => pageSousLaVue()")))
    pg.evaluate("() => resetZoom()")
    pg.evaluate("(s) => { store.del('sc.' + s); }", spec)
    pg.evaluate("() => { const st = $('#svStage'); st.scrollTop = st.scrollHeight; }"); pg.wait_for_timeout(900)
    verifie('03.14 tout en bas: chapitre lu', pg.evaluate("(s) => { const p = getScanPos(s); return p && p.p === svCtx.c.pages.length - 1; }", spec))
    pg.evaluate("() => store.set('svMode', 'page')")
    pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
    verifie('03.35 fermer libere toutes les pages', pg.evaluate("() => SV.hidden && svUrls.size === 0"), pg.evaluate("() => svUrls.size"))
    # carte de chapitre
    pg.evaluate("(s) => { store.set('sc.' + s, { p: 5, at: Date.now() }); S.view = 'anime'; S.animeKey = S.animes[0].key; render(); }", spec)
    pg.wait_for_timeout(500)
    carte = pg.evaluate("() => [...document.querySelectorAll('.volc em')].map(e => e.textContent).join(' | ')")
    if not carte:
        pg.evaluate("() => { S.view = 'docs'; S.docKey = S.animes[0].key; render(); }"); pg.wait_for_timeout(500)
        carte = pg.evaluate("() => [...document.querySelectorAll('.volc em')].map(e => e.textContent).join(' | ')")
    verifie('03.15 carte de chapitre « page 6 / 12 »', 'page 6 / 12' in carte and 'object' not in carte, carte)

    print('3. documents')
    rel = pg.evaluate("() => S.animes[0].docs[0].rel")
    pg.evaluate("(r) => openDoc(r)", rel); pg.wait_for_timeout(900)
    verifie('03.27 le texte a le focus a l\'ouverture', pg.evaluate("() => document.activeElement === $('#rBody')"))
    pg.evaluate("() => { const b = $('#rBody'); b.scrollTop = (b.scrollHeight - b.clientHeight) / 2; }"); pg.wait_for_timeout(100)
    pg.evaluate("() => { const b = $('#rBody'); b.scrollTop = (b.scrollHeight - b.clientHeight) * 0.75; }"); pg.wait_for_timeout(1800)
    pos = pg.evaluate("(r) => getReadPos(r).p", rel)
    verifie('03.21 position notee = celle de fin de defilement', abs(pos - 0.75) < 0.03, pos)
    if pg.evaluate("() => !$('#rTocBtn').hidden"):
        pg.click('#rTocBtn'); pg.wait_for_timeout(150)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
        verifie('03.27 Echap ferme d\'abord les chapitres', pg.evaluate("() => $('#rToc').hidden && !R.hidden"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    verifie('lecteur de documents ferme', pg.evaluate("() => R.hidden"))

    pg.wait_for_timeout(300)
    b.close()
srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
# un changement d'episode coupe ses requetes (echec), et la piste introuvable l'est expres
bruit = [e for e in erreurs if 'introuvable.de.m4a' not in e and not e.startswith('echec ') and 'status of 404' not in e]
verifie('aucune erreur JS', not bruit, bruit[:6])
print('\nTOUT EST BON' if ok else '\nDES ECHECS')
raise SystemExit(0 if ok else 1)
