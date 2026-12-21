"""Les idees du brainstorm (reviews/09), sur une bibliotheque factice (jamais la vraie):
   python test/scripts/idees_isole.py   (ffmpeg, Pillow et Playwright requis)

   B10  les notes d'IMDb se taisent sur les episodes pas encore vus
   B238 le noir pur des ecrans OLED
   B25  le badge « nouvel episode » sur l'affiche d'une serie suivie
   B94  .srt et .ass lus comme des .vtt
   B2   la recherche dans les dialogues (page et partage)
   B36  la recherche tolere inversions et mots colles, cherche les titres d'episodes
   B243 la jaquette a la taille ou elle est affichee
   B43  la carte de chaleur des notes
   B7   le sens de lecture manga, retenu par serie
   B235 l'affiche qui grandit jusqu'a la fiche
   B220 telecharger mes donnees
   B150 l'avatar decoupe dans une affiche
   B1   « Ton annee »: le journal, le bilan, l'image a partager
   B78  telecharger pour le hors-ligne (OPFS), et la page sans reseau
"""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager
from playwright.sync_api import sync_playwright

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

CACHE = os.path.join(tempfile.gettempdir(), 'netflox-medias-test')
os.makedirs(CACHE, exist_ok=True)
FF = shutil.which('ffmpeg')
def media(nom, *args):
    p = os.path.join(CACHE, nom)
    if not os.path.exists(p): subprocess.run([FF, '-y', '-loglevel', 'error', *args, p], check=True)
    return p
EP = media('idees-ep.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440',
           '-t', '8', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
AFFICHE = media('idees-affiche.jpg', '-f', 'lavfi', '-i', 'testsrc=size=1000x1500', '-frames:v', '1')
PAGE = media('idees-page.png', '-f', 'lavfi', '-i', 'testsrc=size=600x900', '-frames:v', '1')

T = tempfile.mkdtemp(prefix='netflox-idees-')
for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'comptes.html'):
    shutil.copy(os.path.join(SRC, f), T)
for d in ('js', 'css', 'assets', 'icones'):
    shutil.copytree(os.path.join(SRC, d), os.path.join(T, d))
V = os.path.join(T, 'videos')
for serie in ('serie-alpha', 'serie-beta'):
    s1 = os.path.join(V, serie, 'saison1')
    os.makedirs(os.path.join(s1, 'sous-titres'))
    for i in (1, 2, 3):
        shutil.copy(EP, os.path.join(s1, '%s_%d.mp4' % (serie, i)))
    shutil.copy(AFFICHE, os.path.join(V, serie, serie + '.jpg'))
ST = os.path.join(V, 'serie-alpha', 'saison1', 'sous-titres')
open(os.path.join(ST, 'serie-alpha_1.fr.vtt'), 'w', encoding='utf-8').write(
    "WEBVTT\n\n00:00:00.500 --> 00:00:01.800\nBonjour à tous.\n\n00:00:03.000 --> 00:00:05.000\nJe suis ton père, Luke !\n")
open(os.path.join(ST, 'serie-alpha_1.en.vtt'), 'w', encoding='utf-8').write(
    "WEBVTT\n\n00:00:03.000 --> 00:00:05.000\nI am your father.\n")
open(os.path.join(ST, 'serie-alpha_2.fr.srt'), 'w', encoding='cp1252').write(
    "1\r\n00:00:01,000 --> 00:00:02,000\r\nIl fait nuit.\r\n\r\n2\r\n00:00:03,500 --> 00:00:05,500\r\n<i>Le dragon se réveille.</i>\r\n")
open(os.path.join(ST, 'serie-alpha_3.fr.ass'), 'w', encoding='utf-8').write(
    "[Script Info]\nTitle: essai\n\n[V4+ Styles]\nFormat: Name, Fontname\nStyle: Default,Arial\n\n[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    "Dialogue: 0,0:00:01.50,0:00:03.00,Default,,0,0,0,,{\\an8}Tu ne passeras pas,\\Nvieux sorcier !\n"
    "Dialogue: 0,0:00:04.00,0:00:05.00,Default,,0,0,0,,{\\p1}m 0 0 l 10 10{\\p0}\n")
json.dump({"version": 1, "serie": "serie-alpha",
           "notes_episodes_imdb": {"saison1/serie-alpha_1.mp4": 7.4, "saison1/serie-alpha_2.mp4": 8.1,
                                   "saison1/serie-alpha_3.mp4": 9.8},
           "titres_episodes": {"saison1/serie-alpha_1.mp4": "La lettre de Roxy"}},
          open(os.path.join(V, 'serie-alpha', 'bibliotheque.json'), 'w', encoding='utf-8'))

for serie, cat in (('manga-test', 'Manga'), ('bd-test', 'BD')):
    ch = os.path.join(V, serie, 'tome-1', 'chapitre-1')
    os.makedirs(ch)
    for i in range(1, 6):
        shutil.copy(PAGE, os.path.join(ch, '%03d.png' % i))
    json.dump({"version": 1, "serie": serie, "categories": [cat]},
              open(os.path.join(V, serie, 'bibliotheque.json'), 'w', encoding='utf-8'))
partager.RACINE = T
partager.construire_index()
PORT = 8801
srv = partager.Serveur(('127.0.0.1', PORT), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d/' % PORT

print('0. le partage cherche dans les dialogues')
def repliques(q, langue='fr'):
    return json.loads(urllib.request.urlopen(URL + '__repliques?q=' + urllib.parse.quote(q) + '&langue=' + langue).read())
r = repliques('ton pere')
verifie('« ton pere » trouve la replique du .vtt, accents ignores',
        r['total'] == 1 and r['resultats'][0]['sub'].endswith('serie-alpha_1.fr.vtt') and r['resultats'][0]['t'] == 3.0, r)
verifie('un .srt en Windows-1252 se lit', repliques('dragon reveille')['total'] == 1)
verifie('un .ass se lit, le dessin vectoriel est saute', repliques('vieux sorcier')['total'] == 1 and repliques('m 0 0')['total'] == 0)
verifie('la langue choisie seulement', repliques('father', 'en')['total'] == 1 and repliques('father')['total'] == 0)
verifie('moins de 3 lettres: rien', repliques('je')['total'] == 0)
verifie('la reponse ne se garde pas', 'no-store' in urllib.request.urlopen(URL + '__repliques?q=luke').headers.get('Cache-Control', ''))
verifie('une copie de 800 px de la jaquette', urllib.request.urlopen(URL + 'videos/serie-alpha/serie-alpha.jpg?mini=800').headers.get('Content-Type') == 'image/jpeg')

maintenant = int(time.time() * 1000)
INIT = """
try {
  if (!sessionStorage.getItem('idees.init')) {
    sessionStorage.setItem('idees.init', '1');
    localStorage.setItem('ad2.edAide', 'true');
    localStorage.setItem('ad2.pg.serie-alpha/saison1/serie-alpha_1.mp4', JSON.stringify({t: 8, d: 8, done: true, at: %(m)d}));
    localStorage.setItem('ad2.seen', JSON.stringify({
      'serie-alpha/saison1/serie-alpha_1.mp4': 0, 'serie-alpha/saison1/serie-alpha_2.mp4': 0,
      'serie-alpha/saison1/serie-alpha_3.mp4': %(m)d - 1000,
      'serie-beta/saison1/serie-beta_1.mp4': 0, 'serie-beta/saison1/serie-beta_2.mp4': %(m)d - 1000,
      'serie-beta/saison1/serie-beta_3.mp4': 0 }));
  }
} catch (e) {}
""" % {'m': maintenant}

erreurs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 800})
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: erreurs.append(str(e)))
    pg.goto(URL)
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    pg.wait_for_timeout(500)

    print('1. B25 le badge « nouvel episode »')
    verifie('serie suivie (un episode vu): « Nouvel ép. » sur l\'affiche',
            pg.evaluate("() => { S.view = 'all'; render(); const t = document.querySelector('.gridview [data-anime=\"serie-alpha\"] .tag.new'); return t && t.textContent; }") == 'Nouvel ép.')
    verifie('serie jamais ouverte: pas de badge (tout y est neuf)',
            pg.evaluate("() => !document.querySelector('.gridview [data-anime=\"serie-beta\"] .tag.new')"))

    print('1b. B235 la transition vers la fiche')
    pg.wait_for_function("() => { const i = document.querySelector('.gridview [data-anime=\"serie-alpha\"] img[data-art]'); return i && i.complete && i.naturalWidth > 0; }", timeout=10000)
    pg.evaluate("""() => { window.__vt = []; const o = document.startViewTransition.bind(document);
      document.startViewTransition = (f) => { const vt = o(() => { f(); const c = document.querySelector('#view-anime .dposter img');
        window.__vt.push(c && c.style.viewTransitionName); }); return vt; }; }""")
    pg.click(".gridview [data-anime='serie-alpha']")
    pg.wait_for_timeout(900)
    vt = pg.evaluate("() => ({ appels: window.__vt, vue: S.view, apres: (document.querySelector('#view-anime .dposter img') || {style:{}}).style.viewTransitionName })")
    verifie('l\'affiche de la fiche prend le relais de celle cliquee', vt['appels'] == ['affiche'] and vt['vue'] == 'anime', vt)
    verifie('puis le nom de transition est rendu', vt['apres'] == '', vt)
    pg.evaluate("() => { S.view = 'all'; render(); }")
    pg.wait_for_timeout(300)

    print('2. B10 les notes des episodes pas vus')
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-alpha'; render(); }")
    pg.wait_for_timeout(300)
    ep1 = "[data-rate='e:serie-alpha/saison1/serie-alpha_1.mp4']"
    ep3 = "[data-rate='e:serie-alpha/saison1/serie-alpha_3.mp4']"
    verifie('episode vu: sa note IMDb se lit', pg.evaluate("(s) => (document.querySelector(s).querySelector('.val') || {}).textContent", ep1) == '7,4/10')
    verifie('episode pas vu: « Note cachée », pas de 9,8',
            pg.evaluate("(s) => { const r = document.querySelector(s); return r.classList.contains('cachee') && !r.querySelector('.val') && r.textContent.includes('Note cachée'); }", ep3))
    verifie('le badge « Nouveau » sur l\'episode arrive cette semaine',
            pg.evaluate("() => !!document.querySelector('[data-play=\"serie-alpha/saison1/serie-alpha_3.mp4\"] .chip.new')"))
    pg.click('#btnReglages')
    pg.wait_for_timeout(200)
    verifie('trois interrupteurs anti-spoiler et un d\'affichage', pg.evaluate("() => $$('#reglagesPanel [data-reglage]').map(c => c.dataset.reglage).join(',')") == 'flouMiniatures,cacherTitres,cacherNotes,noirPur')
    pg.click("[data-reglage='cacherNotes']")
    pg.wait_for_timeout(300)
    verifie('reglage eteint: la note revient', pg.evaluate("(s) => (document.querySelector(s).querySelector('.val') || {}).textContent", ep3) == '9,8/10')
    pg.click("[data-reglage='cacherNotes']")

    print('2b. B43 la carte des notes')
    pg.keyboard.press('Escape')
    pg.click("[data-vue-eps='carte']")
    pg.wait_for_selector('.carte-notes .hc-grille', timeout=5000)
    cases = pg.evaluate("() => $$('.hc-grille [data-ep-page]').map(c => c.className.replace('hc ', '') + ':' + c.textContent)")
    verifie('une case par episode, couleur selon la note, pas vu = grise sans chiffre', cases == ['p1 vu:7,4', 'cache:', 'cache:'], cases)
    pg.hover(".hc-grille [data-ep-page='serie-alpha/saison1/serie-alpha_1.mp4']")
    pg.wait_for_timeout(150)
    verifie('la bulle dit la note, ou, et le titre', pg.evaluate("() => !$('.hc-bulle').hidden && $('.hc-bulle').textContent") == '7,4 sur IMDbSaison 1 · Ép. 1 · vuLa lettre de Roxy',
            pg.evaluate("() => $('.hc-bulle').textContent"))
    verifie('la legende dit les paliers et le gris', pg.evaluate("() => $('.hc-legende').textContent").startswith('IMDbmoins de 777,588,59 et pluspas encore vu'),
            pg.evaluate("() => $('.hc-legende').textContent"))
    verifie('le choix reste', pg.evaluate("() => { renderAnime('serie-alpha'); return !!$('.carte-notes') && store.get('carteNotes') === true; }"))
    pg.click(".hc-grille [data-ep-page='serie-alpha/saison1/serie-alpha_1.mp4']")
    pg.wait_for_timeout(300)
    verifie('un clic ouvre la page de l\'episode', pg.evaluate("() => S.view === 'episode' && S.epRel.endsWith('_1.mp4')"))
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-alpha'; render(); }")
    pg.click("[data-vue-eps='liste']")
    pg.wait_for_timeout(200)
    verifie('retour a la liste', pg.evaluate("() => !$('.carte-notes') && !!$('.eplist')"))

    print('3. B238 le noir pur')
    pg.click('#btnReglages'); pg.wait_for_timeout(200)
    pg.click("[data-reglage='noirPur']")
    pg.wait_for_timeout(300)
    verifie('le fond passe au noir', pg.evaluate("() => document.documentElement.classList.contains('oled') && getComputedStyle(document.body).backgroundColor") == 'rgb(0, 0, 0)')
    verifie('la barre du telephone aussi', pg.evaluate("() => document.querySelector('meta[name=theme-color]').content") == '#000000')
    pg.reload()
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    verifie('des le rechargement, sans clignoter', pg.evaluate("() => document.documentElement.classList.contains('oled')"))
    pg.click('#btnReglages'); pg.wait_for_timeout(200)
    pg.click("[data-reglage='noirPur']")
    pg.wait_for_timeout(300)
    verifie('eteint: le fond d\'origine revient', pg.evaluate("() => getComputedStyle(document.body).backgroundColor") == 'rgb(8, 8, 12)')
    pg.keyboard.press('Escape')

    print('4. B94 .srt et .ass')
    conv = pg.evaluate("""() => [
      versVtt('1\\r\\n00:00:01,000 --> 00:00:02,500\\r\\n<font color="red">Salut</font> {\\\\an8}toi\\r\\n', 'srt'),
      repliquesDe('[Events]\\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\\nDialogue: 0,0:01:02.50,0:01:03.00,Default,,0,0,0,,Un, deux\\\\Ntrois', 'ass')[0]
    ]""")
    verifie('un .srt devient un .vtt propre', conv[0] == 'WEBVTT\n\n00:00:01.000 --> 00:00:02.500\nSalut toi\n', repr(conv[0]))
    verifie('un .ass garde ses virgules et ses retours a la ligne', conv[1] == {'s': 62.5, 'e': 63, 't': 'Un, deux\ntrois'}, conv[1])
    pg.evaluate("() => openPlayer(findEp('serie-alpha/saison1/serie-alpha_2.mp4'))")
    pg.wait_for_function("() => document.querySelectorAll('#player track').length >= 1", timeout=10000)
    piste = pg.evaluate("() => { const t = document.querySelector('#player track'); return { src: t.src.slice(0, 5), label: t.label }; }")
    verifie('le .srt devient une piste du lecteur', piste == {'src': 'blob:', 'label': 'Français'}, piste)
    pg.wait_for_function("() => { const t = $('#player video').textTracks[0]; return t && t.cues && t.cues.length >= 2; }", timeout=10000)
    verifie('avec ses repliques', pg.evaluate("() => $('#player video').textTracks[0].cues[1].text") == '<i>Le dragon se réveille.</i>')
    pg.evaluate("() => closePlayer()")

    print('5. B2 dans les dialogues')
    pg.fill('#q', 'ton pere')
    pg.wait_for_selector('#replSec .repl', timeout=10000)
    verifie('la replique, mots surlignes', pg.evaluate("() => $('#replSec .repl mark') && $$('#replSec .repl mark').map(m => m.textContent).join('|')") == 'ton père', pg.evaluate("() => $('#replSec').textContent"))
    verifie('ou elle est dite', 'Ép. 1 · 0:03' in pg.evaluate("() => $('#replSec .repl-ou').textContent"), pg.evaluate("() => $('#replSec .repl-ou').textContent"))
    verifie('meme reponse en lisant les fichiers soi-meme (dossier ouvert)',
            pg.evaluate("async () => { const r = await chercherLocal('ton pere', 'fr'); return r.res.length === 1 && r.res[0].s === 3; }"))
    pg.fill('#q', 'dragon')
    pg.wait_for_selector('#replSec [data-repl-devoiler]', timeout=10000)
    verifie('episode pas vu: la replique attend qu\'on la demande', pg.evaluate("() => !$('#replSec .repl') && $('[data-repl-devoiler]').textContent") == '1 réplique dans des épisodes pas encore vus')
    pg.click('[data-repl-devoiler]')
    pg.wait_for_selector('#replSec .repl', timeout=5000)
    verifie('devoilee a la demande', pg.evaluate("() => $$('#replSec .repl').length") == 1)
    pg.click('#replSec .repl')
    pg.wait_for_function("() => !$('#player').hidden && $('#player video').currentTime > 0", timeout=10000)
    pg.wait_for_timeout(300)
    lu = pg.evaluate("() => ({ rel: S.current.rel, t: $('#player video').currentTime, st: [...$('#player video').textTracks].filter(t => t.mode !== 'disabled').map(t => t.language) })")
    verifie('un clic ouvre la scene, une seconde avant la replique', lu['rel'].endswith('serie-alpha_2.mp4') and 2.3 <= lu['t'] <= 4.2, lu)
    verifie('avec les sous-titres ou on l\'a trouvee', lu['st'] == ['fr'], lu)
    pg.evaluate("() => closePlayer()")
    pg.fill('#q', 'father')
    pg.wait_for_selector('#replSec select[data-repl-langue]', timeout=10000)
    pg.select_option('#replSec select[data-repl-langue]', 'en')
    pg.wait_for_selector('#replSec .repl', timeout=10000)
    verifie('une autre langue au choix (retenue)', pg.evaluate("() => store.get('repliques.lang') === 'en' && $$('#replSec .repl').length === 1"))
    pg.evaluate("() => store.set('repliques.lang', 'fr')")

    print('5b. B7 le sens manga')
    pg.fill('#q', '')
    pg.evaluate("() => openScan(chapSpec(S.byKey.get('manga-test'), S.byKey.get('manga-test').scanGroups[0], S.byKey.get('manga-test').scanGroups[0].chapters[0]), 0)")
    pg.wait_for_selector('#scanview:not([hidden])', timeout=5000)
    pg.wait_for_timeout(300)
    etat = pg.evaluate("() => ({ dir: scanDir(), bouton: $('#svDir').textContent, reglette: $('#svRange').dir, toast: $('#toast').textContent })")
    verifie('categorie Manga: de droite a gauche d\'office, et on le dit', etat['dir'] == 'rtl' and etat['bouton'] == 'Manga' and etat['reglette'] == 'rtl' and 'Sens manga' in etat['toast'], etat)
    pg.evaluate("() => svPoke()")
    pg.click('#svPrev')
    pg.wait_for_timeout(300)
    verifie('le bouton de gauche avance', pg.evaluate("() => svPage") == 1)
    pg.keyboard.press('ArrowLeft')
    pg.wait_for_timeout(300)
    verifie('la fleche gauche aussi', pg.evaluate("() => svPage") == 2)
    pg.click('#svDir')
    pg.wait_for_timeout(200)
    verifie('change, et retenu pour cette serie', pg.evaluate("() => store.get('svDir.manga-test') === 'ltr' && $('#svDir').textContent === 'Classique'"))
    pg.click('#svDir')
    pg.evaluate("() => closeScan()")
    pg.evaluate("() => openScan(chapSpec(S.byKey.get('bd-test'), S.byKey.get('bd-test').scanGroups[0], S.byKey.get('bd-test').scanGroups[0].chapters[0]), 0)")
    pg.wait_for_timeout(300)
    verifie('une BD reste de gauche a droite', pg.evaluate("() => scanDir() === 'ltr' && $('#svDir').textContent === 'Classique'"))
    pg.evaluate("() => closeScan()")
    pg.evaluate("() => openScan(chapSpec(S.byKey.get('manga-test'), S.byKey.get('manga-test').scanGroups[0], S.byKey.get('manga-test').scanGroups[0].chapters[0]), 0)")
    pg.wait_for_timeout(300)
    verifie('le manga a garde son sens', pg.evaluate("() => scanDir()") == 'rtl')
    pg.evaluate("() => closeScan()")

    print('6. B36 la recherche')
    def trouve(q):
        pg.fill('#q', q)
        pg.wait_for_timeout(400)
        return pg.evaluate("() => ({ series: $$('#view-list .gridview.posters [data-anime]').map(x => x.dataset.anime), "
                           "eps: $$('#view-list .gridview [data-play]').map(x => x.dataset.play), "
                           "proche: ($('.lien-proche') || {}).textContent || '' })")
    verifie('deux lettres inversees: « serei aplha »', 'serie-alpha' in trouve('serei aplha')['series'])
    verifie('des mots colles: « seriealpha »', 'serie-alpha' in trouve('seriealpha')['series'])
    verifie('un episode par son titre, avec une faute', trouve('letre de roxy')['eps'] == ['serie-alpha/saison1/serie-alpha_1.mp4'])
    verifie('rien trouve: « Tu voulais dire »', trouve('seriealphx')['proche'] == 'Serie Alpha', trouve('seriealphx'))
    pg.fill('#q', '')

    print('6b. B220 telecharger mes donnees')
    pg.evaluate("() => { store.set('fav.serie-beta', { on: true, at: Date.now() }); S.view = 'all'; render(); }")
    pg.click('#btnReglages')
    pg.wait_for_selector('#reglagesPanel [data-donnees]', timeout=3000)
    with pg.expect_download(timeout=10000) as dl:
        pg.click('#reglagesPanel [data-donnees]')
    fichier = dl.value
    exp = json.load(open(fichier.path(), encoding='utf-8'))
    verifie('le nom du fichier porte la date', re.match(r'netflox-donnees(-[a-z0-9_-]+)?-\d{4}-\d{2}-\d{2}\.json$', fichier.suggested_filename), fichier.suggested_filename)
    alpha = next((s for s in exp.get('series', []) if s['dossier'] == 'serie-alpha'), {})
    ep = (alpha.get('episodes') or [{}])[0]
    verifie('l\'episode vu, en clair (titre de serie, date lisible)',
            exp.get('format') == 'netflox-donnees' and exp['resume']['episodes_vus'] == 1 and ep.get('vu') is True
            and alpha.get('serie') == 'Serie Alpha' and str(ep.get('dernier_visionnage', '')).endswith('Z'), alpha)
    verifie('le favori, et tout le brut pour le reprendre',
            [f['dossier'] for f in exp['favoris']] == ['serie-beta'] and 'pg.serie-alpha/saison1/serie-alpha_1.mp4' in exp['brut'], exp['favoris'])
    verifie('rien d\'autre que le compte (pas les miniatures ni le cache)',
            not any(k.startswith('th.') or k in ('seen', 'edAide') for k in exp['brut']), list(exp['brut'])[:20])
    pg.keyboard.press('Escape')

    print('6c. B150 l\'avatar')
    pg.evaluate("() => { COMPTE.dispo = true; COMPTE.actif = true; COMPTE.pseudo = 'Testeur'; paintCompte(); ouvrirCompte(); }")
    pg.wait_for_selector('#comptePanel [data-cp="avatar"]', timeout=3000)
    verifie('sans avatar: l\'initiale', pg.evaluate("() => $('#btnCompte .cp-initiale').textContent") == 'T')
    pg.click('#comptePanel [data-cp="avatar"]')
    pg.wait_for_selector('#comptePanel .cp-av-choix', timeout=3000)
    choix = pg.evaluate("() => $$('#comptePanel [data-avatar]').map(b => b.dataset.avatar)")
    verifie('l\'initiale, puis ce qu\'on regarde en premier', choix[:2] == ['', 'serie-alpha'], choix)
    pg.click('#comptePanel [data-avatar="serie-alpha"]')
    pg.wait_for_function("() => { const i = $('#btnCompte .cp-avatar img'); return i && i.classList.contains('in'); }", timeout=8000)
    av = pg.evaluate("() => store.get('avatar')")
    verifie('choisi: la serie, son affiche et le cadrage, dans le compte',
            av.get('k') == 'serie-alpha' and av.get('rel', '').startswith('serie-alpha/') and av.get('y') == 22
            and pg.evaluate("() => cleDuCompte('avatar')"), av)
    pg.evaluate("() => { const r = $('#comptePanel [data-cp=\"avatar-y\"]'); r.value = 60; r.dispatchEvent(new Event('input', { bubbles: true })); }")
    verifie('le cadrage se voit en direct sur le bouton',
            pg.evaluate("() => $('#btnCompte .cp-avatar img').style.getPropertyValue('--ay')") == '60%'
            and pg.evaluate("() => store.get('avatar').y") == 60)
    pg.click('#comptePanel [data-avatar=""]')
    verifie('retour a l\'initiale', pg.evaluate("() => store.get('avatar', null) === null && !$('#btnCompte img')"), pg.evaluate("() => [store.get('avatar', null), $('#btnCompte').innerHTML]"))
    pg.evaluate("() => { store.set('avatar', { k: 'serie-disparue', y: 10 }); boutonCompteSig = ''; paintCompte(); }")
    verifie('une serie disparue: l\'initiale', pg.evaluate("() => !$('#btnCompte img') && $('#btnCompte .cp-initiale').textContent === 'T'"))
    pg.keyboard.press('Escape')

    print('6d. B1 ton annee')
    an = pg.evaluate("() => new Date().getFullYear()")
    pg.evaluate("""(an) => {
      for (const k of store.keys()) if (k.startsWith('bilan.')) store.del(k);
      store.set('bilan.' + an + '-03.abcdef12', { j: { '14': 7200 }, s: { 'serie-alpha': 7200 },
        n: { 'serie-alpha/saison1/serie-alpha_1.mp4': 3 }, d: new Date(an, 2, 14, 9).getTime(), at: new Date(an, 2, 14, 23).getTime() });
      store.set('pg.serie-beta/saison1/serie-beta_1.mp4', { t: 1800, d: 1800, done: true, at: new Date(an, 1, 3).getTime() });
    }""", an)
    r = pg.evaluate("(an) => { const r = calculerBilan(an); return { mesure: r.mesure, estime: r.estime, vus: r.vus, total: r.total, top: r.top.map(t => t.key), revu: r.revu && r.revu.n, jour: r.grosJour && r.grosJour.cle }; }", an)
    verifie('le journal compte mars, l\'estimation fevrier (avant le journal)', r['mesure'][2] == 7200 and r['estime'][1] == 1800 and sum(r['estime']) == 1800, r)
    verifie('episodes vus, series en tete, episode revu, plus gros jour',
            r['vus'] == 2 and r['top'] == ['serie-alpha', 'serie-beta'] and r['revu'] == 3 and r['jour'] == '03-14', r)
    pg.evaluate("() => { location.hash = '#/bilan/' + new Date().getFullYear(); }")
    pg.wait_for_selector('.bilan-chiffres', timeout=5000)
    page = pg.evaluate("""() => ({ titre: $('#view-list h1').textContent, une: $('.bc-une b').textContent,
      cols: $$('.bm-col').length, mars: !!$$('.bm-col')[2].querySelector('.bm-mes'), fev: !!$$('.bm-col')[1].querySelector('.bm-est'),
      legende: !!$('.bm-legende'), top: $$('.bilan-top li').length, faits: $('.bilan-faits').textContent,
      table: $$('.bm-tableau tr').length, note: $('.bilan-note').textContent, route: location.hash })""")
    verifie('la page: titre, total estime en partie (≈), douze mois', page['titre'] == 'Ton année %d' % an and page['une'] == '≈ 2 h 30' and page['cols'] == 12, page)
    verifie('mars compte a la seconde, fevrier estime, et la legende le dit', page['mars'] and page['fev'] and page['legende'], page)
    verifie('le top, les faits et le tableau des chiffres', page['top'] == 2 and 'lancé 3 fois' in page['faits'] and '14 mars' in page['faits'] and page['table'] == 13, page)
    verifie('la note dit d\'ou viennent les chiffres', 'estimé' in page['note'] and '14 mars' in page['note'], page['note'])
    pg.hover('.bm-col:nth-child(4) .bm-zone')
    pg.wait_for_timeout(150)
    verifie('la bulle d\'un mois', pg.evaluate("() => !$('.bm-bulle').hidden && $('.bm-bulle').textContent") == 'mars2 hcompté à la seconde',
            pg.evaluate("() => $('.bm-bulle').textContent"))
    with pg.expect_download(timeout=15000) as dl:
        pg.click('[data-bilan-image]')
    png = open(dl.value.path(), 'rb').read()
    larg, haut = int.from_bytes(png[16:20], 'big'), int.from_bytes(png[20:24], 'big')
    verifie('l\'image a partager: un PNG de 1080 x 1350', png[:8] == b'\x89PNG\r\n\x1a\n' and (larg, haut) == (1080, 1350) and len(png) > 20000,
            (dl.value.suggested_filename, larg, haut, len(png)))
    # le journal pendant une vraie lecture
    pg.evaluate("() => openPlayer(findEp('serie-beta/saison1/serie-beta_2.mp4'))")
    pg.wait_for_function("() => V.currentTime > 2.5", timeout=15000)
    pg.evaluate("() => { V.pause(); saveNow(); }")
    j = pg.evaluate("""() => { const k = store.keys().find(k => k.startsWith('bilan.') && k.endsWith('.' + appareilId())); const v = k && store.get(k);
      return { k, s: v && v.s['serie-beta'], jour: v && v.j[String(new Date().getDate()).padStart(2, '0')], compte: cleDuCompte(k || '') }; }""")
    verifie('une lecture s\'inscrit dans le journal du mois, sur cet appareil, et suit le compte',
            j['k'] and j['s'] and 1.5 <= j['s'] <= 6 and j['jour'] >= j['s'] and j['compte'], j)
    pg.evaluate("() => closePlayer()")
    pg.evaluate("() => { S.view = 'home'; location.hash = ''; render(); }")
    pg.wait_for_timeout(300)
    if pg.evaluate("() => [0, 11].includes(new Date().getMonth())"):
        verifie('en decembre et en janvier: l\'annonce en tete de l\'accueil', pg.evaluate("() => !!$('#rows .bilan-une[data-bilan]')"))
    pg.click('#btnReglages')
    verifie('et dans les Parametres', pg.evaluate("() => !!$('#reglagesPanel [data-bilan]')"))
    pg.keyboard.press('Escape')

    print('6e. B78 hors ligne')
    REL = 'serie-alpha/saison1/serie-alpha_2.mp4'
    verifie('sur ce PC (contexte sur): le telechargement est propose', pg.evaluate("() => hlDispo()"))
    pg.evaluate("(r) => { S.view = 'episode'; S.epRel = r; render(); }", REL)
    pg.wait_for_selector('[data-hl]', timeout=5000)
    verifie('le bouton dit le poids', 'Télécharger · ' in pg.evaluate("() => $('[data-hl]').textContent"))
    pg.click('[data-hl]')
    pg.wait_for_function("(r) => hlEstLa(r)", arg=REL, timeout=20000)
    hl = pg.evaluate("""async (r) => { const l = hlListe(); const d = await hlDossier(); const noms = [];
      for await (const [n] of d.entries()) noms.push(n);
      return { genres: Object.values(l.fichiers).map(f => f.genre).sort(), noms: noms.length, fiche: !!l.fiches['serie-alpha'],
               bouton: ($('[data-hl-suppr]') || {}).textContent }; }""", REL)
    verifie('la video, ses sous-titres et l\'affiche, dans le stockage prive', hl['genres'][:1] == ['art'] and 'video' in hl['genres']
            and hl['genres'].count('sub') == 1 and hl['noms'] == len(hl['genres']) and hl['fiche'], hl)
    verifie('le bouton passe a « Téléchargé »', hl['bouton'] == 'Téléchargé', hl)
    pg.evaluate("() => { S.view = 'home'; render(); }")
    pg.wait_for_timeout(300)
    verifie('l\'accueil a sa rangee « Téléchargés », marquee « Hors ligne »',
            pg.evaluate("() => $$('.row-head h2').some(h => h.textContent === 'Téléchargés') && !!$('.tile[data-play] .tag.hl')"))
    # sans reseau: le partage ne repond plus, les videos non plus
    p2 = ctx.new_page()
    p2.on('pageerror', lambda e: erreurs.append('hors ligne: ' + str(e)))
    p2.route('**/bibliotheque-index.json*', lambda r: r.abort('internetdisconnected'))
    p2.route('**/videos/**', lambda r: r.abort('internetdisconnected'))
    p2.goto(URL)
    p2.wait_for_function("() => typeof S !== 'undefined' && S.animes && S.animes.length > 0", timeout=30000)
    p2.wait_for_timeout(800)
    hors = p2.evaluate("() => ({ hl: S.horsLigne, series: S.animes.map(a => a.key), eps: S.animes[0].episodes.map(e => e.rel), bandeau: !!$('.hl-bandeau'), "
                       "affiche: (($('.tile .th img, img[data-art]') || {}).src || '').slice(0, 5) })")
    verifie('sans reseau: la bibliotheque des seuls telechargements, et le bandeau le dit',
            hors['hl'] and hors['series'] == ['serie-alpha'] and hors['eps'] == [REL] and hors['bandeau'], hors)
    p2.evaluate("(r) => openPlayer(findEp(r))", REL)
    p2.wait_for_function("() => V.currentTime > 1", timeout=15000)
    lect = p2.evaluate("() => ({ src: V.currentSrc.slice(0, 5), pistes: $$('#player track, video track').map(t => t.src.slice(0, 5)) })")
    verifie('l\'episode se lit depuis sa copie, avec ses sous-titres', lect['src'] == 'blob:' and lect['pistes'] and all(s == 'blob:' for s in lect['pistes']), lect)
    p2.evaluate("() => closePlayer()")
    p2.close()
    # en ligne aussi, la copie sert
    src = pg.evaluate("async (r) => { const s = await srcOf(findEp(r)); const u = s.url; if (s.revoke) s.revoke(); return u.slice(0, 5); }", REL)
    verifie('en ligne aussi, la copie sert (rien par le tunnel)', src == 'blob:', src)
    pg.evaluate("(r) => supprimerTelechargement(r, true)", REL)
    pg.wait_for_function("(r) => !hlEstLa(r)", arg=REL, timeout=5000)
    reste = pg.evaluate("async () => { const d = await hlDossier(); let n = 0; for await (const e of d.entries()) n++; return [n, Object.keys(hlListe().fichiers).length]; }")
    verifie('supprimer emporte tout (affiche comprise, plus rien de la serie)', reste == [0, 0], reste)
    # l'affiche ne repond pas: l'episode se telecharge quand meme (avant, la video partait avec)
    pg.route(lambda u: 'mini=400' in u, lambda r: r.abort('connectionfailed'))
    pg.evaluate("(r) => telechargerEpisode(findEp(r), true)", REL)
    pg.wait_for_function("(r) => hlEstLa(r)", arg=REL, timeout=20000)
    sans = pg.evaluate("() => Object.values(hlListe().fichiers).map(f => f.genre).sort()")
    verifie('sans affiche: la video et ses sous-titres restent', 'video' in sans and 'art' not in sans, sans)
    pg.unroute_all()
    pg.evaluate("(r) => supprimerTelechargement(r, true)", REL)
    pg.wait_for_function("(r) => !hlEstLa(r)", arg=REL, timeout=5000)
    ctx.close()

    print('7. B243 les jaquettes a la taille de l\'ecran')
    for dpr, attendu in ((1, 'mini=400'), (3, 'mini=800')):
        c2 = b.new_context(viewport={'width': 1000, 'height': 700}, device_scale_factor=dpr)
        c2.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
        p2 = c2.new_page()
        p2.goto(URL)
        p2.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
        p2.evaluate("() => { S.view = 'all'; render(); }")
        p2.wait_for_timeout(4500)
        src = p2.evaluate("() => { const i = document.querySelector('.gridview [data-anime=\"serie-alpha\"] img[data-art]'); return i && i.src; }")
        verifie('densite x%d: %s' % (dpr, attendu), src and attendu in src, src)
        c2.close()
    b.close()

srv.shutdown()
verifie('aucune erreur de page', not erreurs, erreurs)
shutil.rmtree(T, ignore_errors=True)
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
