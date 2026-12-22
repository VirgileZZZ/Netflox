"""Le fil d'edits et l'ecran Annoter, sur une bibliotheque factice (jamais la vraie):
   python test/scripts/edits_isole.py   (ffmpeg et Playwright requis)

Ce qui est verifie (rapport 04): un film vu ne devoile pas la serie, la mesure
du son des edits (outils/mesurer_edits.py) et son passage par l'index, le
cache des edits sur les reponses partielles, les coups de coeur de l'hote
ranges dans la fiche, le prechargement progressif, le retour au fil apres la
fiche, les coups de coeur ou l'annotation, le bouton Suivant, le haut-parleur
a volume nul, l'edit illisible saute puis ecarte, l'annotation orpheline,
l'annulation d'une annotation et la numerotation de la pellicule."""
import os, sys, shutil, subprocess, tempfile, threading, json, time, urllib.request
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager
import mesurer_edits
from playwright.sync_api import sync_playwright

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

CACHE = os.path.join(tempfile.gettempdir(), 'netflox-medias-test')
T = tempfile.mkdtemp(prefix='netflox-edits-')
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
def clip(nom, src, freq, vol, duree):
    return media(nom, '-f', 'lavfi', '-i', '%s=size=240x426:rate=25' % src, '-f', 'lavfi',
                 '-i', 'sine=frequency=%d' % freq, '-t', str(duree), '-af', 'volume=%s' % vol,
                 '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
ep = media('ed-ep.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440',
           '-t', '8', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
fort = clip('ed-fort8.mp4', 'testsrc', 500, '8.0', 4)
faible = clip('ed-faible.mp4', 'testsrc2', 700, '0.05', 4)
moyen = clip('ed-moyen.mp4', 'rgbtestsrc', 600, '0.4', 4)

K = 'serie-test'
SER = os.path.join(T, 'videos', K)
for s in ('saison1', 'film', 'edits'):
    os.makedirs(os.path.join(SER, s))
for i in (1, 2, 3):
    shutil.copy(ep, os.path.join(SER, 'saison1', 'serie-test_%d.mp4' % i))
shutil.copy(ep, os.path.join(SER, 'film', 'serie-test-le-film.mp4'))
E = {}
for nom, src in (('e1', fort), ('e2', faible), ('e3', moyen), ('e4', fort), ('e5', moyen), ('e6', faible)):
    shutil.copy(src, os.path.join(SER, 'edits', nom + '.mp4')); E[nom] = K + '/edits/' + nom + '.mp4'
open(os.path.join(SER, 'edits', 'casse.mp4'), 'wb').write(os.urandom(40000))     # un fichier illisible
E['casse'] = K + '/edits/casse.mp4'
# les annotations: e1 sur l'episode 1, e2 sur le film, e3 pas annote, e4 et la casse « aucun »,
# e5 sur un episode qui n'existe plus (renomme), e6 « aucun »
json.dump({'version': 1, 'serie': K, 'spoil_edits': {
    'edits/e1.mp4': 'saison1/serie-test_1.mp4', 'edits/e2.mp4': 'film/serie-test-le-film.mp4',
    'edits/e4.mp4': 'aucun', 'edits/e5.mp4': 'saison1/ancien_9.mp4', 'edits/e6.mp4': 'aucun',
    'edits/casse.mp4': 'aucun'}}, open(os.path.join(SER, 'bibliotheque.json'), 'w', encoding='utf-8'))

print('0. mesure du son des edits')
mesurer_edits.RACINE = T
res = mesurer_edits.maj(log=lambda m: None)
fiche = json.load(open(os.path.join(SER, 'bibliotheque.json'), encoding='utf-8'))
g = fiche.get('gains_edits', {})
verifie('mesurer_edits: les 6 edits lisibles mesures, la casse signalee', res == (6, 0, 1) and len(g) == 6, res)
verifie('le plus fort est baisse, le plus faible passe tel quel', g['edits/e1.mp4']['g'] < 0.6 and g['edits/e2.mp4']['g'] == 1,
        (g['edits/e1.mp4'], g['edits/e2.mp4']))
verifie('les annotations de la fiche sont intactes', fiche.get('spoil_edits', {}).get('edits/e1.mp4') == 'saison1/serie-test_1.mp4')
res2 = mesurer_edits.maj(log=lambda m: None)
verifie('deuxieme passage: rien a remesurer', res2 == (0, 6, 1), res2)
# les doublons: e1/e4, e2/e6 et e3/e5 sont les memes fichiers
fiche = json.load(open(os.path.join(SER, 'bibliotheque.json'), encoding='utf-8'))
g = fiche.get('gains_edits', {})
verifie('chaque edit a sa duree et son empreinte', all(isinstance(m.get('d'), float) and len(m.get('e') or '') == 80 for m in g.values()),
        {k: (m.get('d'), len(m.get('e') or '')) for k, m in g.items()})
verifie('les trois paires de copies sont trouvees, rien d\'autre', fiche.get('doublons_edits') == [
    ['edits/e1.mp4', 'edits/e4.mp4'], ['edits/e2.mp4', 'edits/e6.mp4'], ['edits/e3.mp4', 'edits/e5.mp4']], fiche.get('doublons_edits'))
# le meme edit reencode plus petit, dans un autre conteneur: reconnu quand meme
reenc = os.path.join(T, 'ed-fort-petit.mkv')
subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', fort, '-vf', 'scale=120:212', '-c:v', 'libx264',
                '-crf', '30', '-preset', 'ultrafast', '-c:a', 'aac', '-b:a', '64k', reenc], check=True)
d1 = mesurer_edits.duree_rapide(fort)
e_fort, e_petit = mesurer_edits.empreinte(fort, d1), mesurer_edits.empreinte(reenc, mesurer_edits.duree_rapide(reenc))
e_autre = mesurer_edits.empreinte(moyen, mesurer_edits.duree_rapide(moyen))
verifie('un reencodage plus petit reste le meme edit', mesurer_edits.distance(e_fort, e_petit) <= mesurer_edits.DOUBLON_BITS,
        mesurer_edits.distance(e_fort, e_petit))
verifie('un autre edit, non', mesurer_edits.distance(e_fort, e_autre) > mesurer_edits.DOUBLON_BITS, mesurer_edits.distance(e_fort, e_autre))
os.remove(reenc)

partager.RACINE = T; partager.construire_index()
PORT = 8794
srv = partager.Serveur(('127.0.0.1', PORT), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d/' % PORT

print('1. serveur: un edit se garde')
url_e1 = BASE + 'videos/' + K + '/edits/e1.mp4'
r = urllib.request.urlopen(urllib.request.Request(url_e1, headers={'Range': 'bytes=0-99'}))
h = r.headers
verifie('206 avec ETag, Last-Modified et un jour de garde',
        r.status == 206 and h.get('ETag') and h.get('Last-Modified') and 'max-age=86400' in (h.get('Cache-Control') or ''),
        (r.status, h.get('ETag'), h.get('Cache-Control')))
r2 = urllib.request.urlopen(urllib.request.Request(url_e1, headers={'Range': 'bytes=0-99', 'If-Range': '"autre"'}))
verifie('If-Range qui ne correspond plus: le fichier entier', r2.status == 200)
idx = json.load(urllib.request.urlopen(BASE + 'bibliotheque-index.json'))
fi = idx['fiches'][K]
verifie('l\'index porte les gains, pas les coeurs', 'gains_edits' in fi and 'coeurs_edits' not in fi
        and fi['gains_edits']['edits/e1.mp4'] == {'g': g['edits/e1.mp4']['g']})
verifie('l\'index porte les doublons, pas les empreintes', len(fi.get('doublons_edits') or []) == 3 and 'e' not in fi['gains_edits']['edits/e1.mp4'])

erreurs = []
def lu(pg, js, *a): return pg.evaluate(js, *a)
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    pg = b.new_page(viewport={'width': 1280, 'height': 720})
    pg.on('pageerror', lambda e: erreurs.append(str(e)))
    pg.on('console', lambda m: erreurs.append('console: ' + m.text) if m.type == 'error' and 'casse.mp4' not in m.text else None)
    pg.goto(BASE)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 0 && S.estHote", timeout=30000)
    pg.wait_for_timeout(600)

    print('2. le son mesure et la regle des films')
    verifie('le fil prend le gain mesure', abs(lu(pg, "(r) => edGainDe(r)", E['e1']) - g['edits/e1.mp4']['g']) < 1e-6)
    garder = lambda: lu(pg, "(k) => filtrerSpoils(S.byKey.get(k).edits).garder.map(e => e.rel.split('/').pop())", K)
    verifie('rien de vu: seuls les « aucun spoil »', sorted(garder()) == ['casse.mp4', 'e4.mp4', 'e6.mp4'], garder())
    lu(pg, "(k) => { const f = S.byKey.get(k).episodes.find(e => e.seasonKey === 'film'); store.set('pg.' + f.rel, { t: 8, d: 8, done: true, at: Date.now() }); }", K)
    verifie('le film vu: son edit sort, pas ceux de la saison', sorted(garder()) == ['casse.mp4', 'e2.mp4', 'e4.mp4', 'e6.mp4'], garder())
    lu(pg, "(k) => { for (const e of S.byKey.get(k).episodes) store.set('pg.' + e.rel, { t: 8, d: 8, done: true, at: Date.now() }); }", K)
    # un orphelin vaut « toute la serie »: il ne sort qu'une fois tout vu (et l'annotation le signale)
    verifie('tout vu: tout sort, l\'orphelin compris', len(garder()) == 7, garder())

    print('3. le fil')
    lu(pg, "(k) => { S.view = 'anime'; S.animeKey = k; render(); }", K)
    pg.wait_for_timeout(300)
    lu(pg, "(k) => { store.set('edAide', true); openEdits(k); }", K)
    pg.wait_for_function("() => edCtx && edCtx.i === 0 && edVideo(0) && edVideo(0).readyState >= 2", timeout=15000)
    verifie('le fil est un dialogue qui prend le focus', lu(pg, "() => ED.getAttribute('role') === 'dialog' && ED.contains(document.activeElement)"))
    verifie('l\'edit a l\'ecran se charge en entier', lu(pg, "() => edVideo(0).preload === 'auto'"))
    pg.wait_for_timeout(1500)
    verifie('le suivant se charge une fois le courant pret', lu(pg, "() => edSrcs.has(1) && edVideo(1).preload === 'auto'"),
            lu(pg, "() => [...edSrcs.keys()]"))
    n = lu(pg, "() => edCtx.list.length")
    verifie('l\'edit casse est servi tant qu\'il n\'a pas echoue trois fois', n == 7, n)
    # le haut-parleur a volume nul rend le dernier volume
    lu(pg, "() => { edPoserVolume(.6); edPoserVolume(0); }")
    pg.click('#edMute')
    verifie('volume a zero: le haut-parleur rend le dernier volume', abs(lu(pg, "() => edVolume()") - 0.6) < 1e-6 and not lu(pg, "() => edMuted()"))

    # quitter un edit en defilant lentement (molette, pouce qui hesite): tant
    # qu'il est encore a l'ecran, il garde son image; il ne revient a son debut
    # qu'une fois sorti. Avant, une minuterie de 900 ms le remettait a zero
    # meme encore visible, et sa premiere image passait pendant le defilement.
    pg.wait_for_function("() => edCtx.i === 0 && !edVideo(0).paused && edVideo(0).currentTime > .6", timeout=10000)
    lu(pg, "() => { const r = $('#edRail'); r.style.scrollSnapType = 'none'; r.scrollTop = r.clientHeight * .6; }")
    pg.wait_for_function("() => edCtx.i === 1", timeout=5000)
    pg.wait_for_timeout(1400)
    t = lu(pg, "() => ({ t: edVideo(0).currentTime, pause: edVideo(0).paused })")
    verifie("l'edit qu'on quitte, encore a moitie a l'ecran, ne saute pas a sa premiere image", t['pause'] and t['t'] > .5, t)
    lu(pg, "() => { const r = $('#edRail'); r.scrollTop = r.clientHeight; }")
    pg.wait_for_timeout(500)
    verifie("sorti de l'ecran, il revient a son debut pour la prochaine fois", lu(pg, "() => edVideo(0).currentTime") == 0,
            lu(pg, "() => edVideo(0).currentTime"))
    lu(pg, "() => { $('#edRail').style.scrollSnapType = ''; }")

    # un coup de coeur part dans la fiche
    lu(pg, "() => edGo(2, false)")
    pg.wait_for_timeout(400)
    aime = lu(pg, "() => edCtx.list[2].rel")
    lu(pg, "() => edBasculerAime()")
    pg.wait_for_timeout(600)
    fiche = json.load(open(os.path.join(SER, 'bibliotheque.json'), encoding='utf-8'))
    court = aime[len(K) + 1:]
    verifie('le coeur de l\'hote est range dans la fiche', (fiche.get('coeurs_edits', {}).get(court) or {}).get('j', 0) > 0,
            fiche.get('coeurs_edits'))
    moi = json.load(urllib.request.urlopen(BASE + '__moi'))
    verifie('/__moi le rend a l\'hote', court in (moi.get('coeurs') or {}).get(K, {}))

    # coups de coeur puis « Tout le fil »: meme fil, meme place
    avant = lu(pg, "() => ({ list: edCtx.list.map(e => e.rel), i: edCtx.i })")
    lu(pg, "() => edBasculerAimes()")
    verifie('les coups de coeur s\'ouvrent', lu(pg, "() => edCtx.aimes && edCtx.list.length === 1"))
    lu(pg, "() => edBasculerAimes()")
    pg.wait_for_timeout(300)
    apres = lu(pg, "() => ({ list: edCtx.list.map(e => e.rel), i: edCtx.i })")
    verifie('« Tout le fil » rend le meme fil, a la meme place', apres == avant, (avant['i'], apres['i']))

    # le nom de l'oeuvre, puis retour: le fil revient
    pg.click('#edTitle')
    pg.wait_for_timeout(500)
    verifie('le nom de l\'oeuvre ouvre sa fiche', lu(pg, "() => ED.hidden && S.view === 'anime'"))
    pg.go_back()
    pg.wait_for_timeout(800)
    verifie('retour: le fil revient a sa place', lu(pg, "() => !ED.hidden && edCtx && edCtx.i") == avant['i'],
            lu(pg, "() => ({ cache: ED.hidden, i: edCtx && edCtx.i, h: location.hash })"))

    print('4. annoter depuis le fil')
    pg.click('#edAnnoter')
    pg.wait_for_timeout(800)
    verifie('l\'annotation s\'ouvre sur l\'edit du fil', lu(pg, "() => !ANNE.hidden && ANN.serie.edits[ANN.i].rel") == avant['list'][avant['i']])
    total = lu(pg, "() => ANN.serie.edits.length")
    verifie('la pellicule porte le numero du titre', lu(pg, "() => $('#annPellicule button').textContent") == str(total))
    verifie('« Épisode disparu » dans Voir, pellicule en orange',
            lu(pg, "() => !!$('#annVoir option[value=\"!\"]') && $$('#annPellicule .perdu').length === 1"))
    verifie('l\'orphelin ne compte pas comme annote', lu(pg, "() => annFaits(ANN.serie)") == 5, lu(pg, "() => annFaits(ANN.serie)"))
    verifie('« En double » dans Voir: les six copies', lu(pg, "() => ($('#annVoir option[value=\"=\"]') || {}).textContent") == 'En double (6)')
    lu(pg, "(r) => { ANN.i = ANN.serie.edits.findIndex(e => e.rel === r); annMontrer(); }", E['e1'])
    pg.wait_for_timeout(300)
    jumeau = lu(pg, "() => { const b = $('#annDoublon button'); return !$('#annDoublon').hidden && b && ANN.serie.edits[+b.dataset.annI].rel; }")
    verifie('sous l\'edit: « Même vidéo que », vers son jumeau', jumeau == E['e4'], jumeau)
    pg.click('#annDoublon button')
    pg.wait_for_timeout(300)
    verifie('un clic y mene', lu(pg, "() => ANN.serie.edits[ANN.i].rel") == E['e4'])
    lu(pg, "(r) => { ANN.i = ANN.serie.edits.findIndex(e => e.rel === r); annMontrer(); }", avant['list'][avant['i']])
    pg.wait_for_timeout(300)
    # retirer puis annuler
    lu(pg, "(r) => { ANN.i = ANN.serie.edits.findIndex(e => e.rel === r); annMontrer(); }", E['e1'])
    pg.wait_for_timeout(300)
    pg.keyboard.press('Backspace')
    pg.wait_for_timeout(500)
    verifie('Retour arriere retire, et propose d\'annuler', lu(pg, "(r) => !spoilMap()[r] && !!$('#toast .tundo')", E['e1']))
    pg.click('#toast .tundo')
    pg.wait_for_timeout(600)
    verifie('Annuler remet l\'annotation', lu(pg, "(r) => spoilMap()[r]", E['e1']) == 'saison1/serie-test_1.mp4')
    pg.keyboard.press('Escape')
    pg.wait_for_timeout(600)
    verifie('fermer l\'annotation ramene au fil, a sa place', lu(pg, "() => ANNE.hidden && !ED.hidden && edCtx.i") == avant['i'])

    print('5. historique, onglet cache, illisible')
    pg.go_back()
    pg.wait_for_timeout(700)
    verifie('retour ferme le fil', lu(pg, "() => ED.hidden"))
    pg.go_forward()
    pg.wait_for_timeout(900)
    verifie('Suivant rouvre le fil', lu(pg, "() => !ED.hidden && !!edCtx"), lu(pg, "() => location.hash"))
    pg.wait_for_function("() => edCtx && edVideo(edCtx.i) && edVideo(edCtx.i).readyState >= 2", timeout=10000)
    lu(pg, "() => { const v = edVideo(edCtx.i); v.play(); }")
    pg.wait_for_timeout(300)
    lu(pg, "() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange', { bubbles: true })); }")
    pg.wait_for_timeout(200)
    verifie('onglet cache: l\'edit se met en pause', lu(pg, "() => edVideo(edCtx.i).paused"))
    lu(pg, "() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => false }); document.dispatchEvent(new Event('visibilitychange', { bubbles: true })); }")
    pg.wait_for_timeout(400)
    verifie('retour sur l\'onglet: il repart', not lu(pg, "() => edVideo(edCtx.i).paused"))
    # l'illisible: saute tout seul
    ic = lu(pg, "(r) => edCtx.list.findIndex(e => e.rel === r)", E['casse'])
    lu(pg, "(i) => edGo(i, false)", ic)
    # un etat, pas une duree: sous la charge de la suite complete, 3 s ne suffisaient pas toujours
    try:
        pg.wait_for_function("(i) => edCtx && edCtx.i !== i", arg=ic, timeout=10000)
    except Exception:
        pass
    verifie('un edit illisible est saute tout seul', lu(pg, "() => edCtx.i") != ic, (ic, lu(pg, "() => edCtx.i")))
    lu(pg, "(r) => { const s = edStatDe(r); s.ko = 3; s.t = 0; s.c = 0; edStatsMarquer(); edStatsEcrire(); closeEdits(); }", E['casse'])
    lu(pg, "(k) => openEdits(k)", K)
    pg.wait_for_timeout(400)
    verifie('trois echecs sans jamais se lire: plus servi', lu(pg, "(r) => !edCtx.list.some(e => e.rel === r)", E['casse']))
    lu(pg, "() => closeEdits()")
    lu(pg, "() => ouvrirAnnoter()")
    pg.wait_for_timeout(400)
    verifie('l\'annotation le liste, a convertir', lu(pg, "() => !!$('#annVoir option[value=\"×\"]')"))
    lu(pg, "() => fermerAnnoter()")

    verifie('aucune erreur JS', not erreurs, erreurs[:5])
    b.close()

srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print()
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
