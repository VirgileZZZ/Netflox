"""Ce que la revue UX (rapport 07) a change, sur une bibliotheque factice (jamais la vraie):
   python test/scripts/ux_isole.py   (ffmpeg et Playwright requis)"""
import functools, http.server, os, sys, shutil, subprocess, tempfile, threading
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
T = tempfile.mkdtemp(prefix='netflox-ux-')
VIDE = tempfile.mkdtemp(prefix='netflox-ux-vide-')            # la page seule: un lien qui ne repond pas
for dest in (T, VIDE):
    for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'comptes.html'):
        shutil.copy(os.path.join(SRC, f), dest)
    for d in ('js', 'css', 'assets', 'icones'):
        shutil.copytree(os.path.join(SRC, d), os.path.join(dest, d))

FF = shutil.which('ffmpeg')
os.makedirs(CACHE, exist_ok=True)
def media(nom, *args):
    p = os.path.join(CACHE, nom)
    if not os.path.exists(p): subprocess.run([FF, '-y', '-loglevel', 'error', *args, p], check=True)
    return p
ep = media('ux-ep.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440',
           '-t', '6', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
page = media('ux-p2.png', '-f', 'lavfi', '-i', 'testsrc=size=900x1300', '-frames:v', '1')
for serie in ('serie-a', 'serie-b'):
    d = os.path.join(T, 'videos', serie, 'saison1'); os.makedirs(d)
    for i in (1, 2, 3): shutil.copy(ep, os.path.join(d, '%s_%d.mp4' % (serie, i)))
    e = os.path.join(T, 'videos', serie, 'edits'); os.makedirs(e)
    shutil.copy(ep, os.path.join(e, 'e1.mp4'))
d = os.path.join(T, 'videos', 'manga-test', 'tome-1', 'chapitre-1'); os.makedirs(d)
for i in range(1, 5): shutil.copy(page, os.path.join(d, '%03d.png' % i))

partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(('127.0.0.1', 8795), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
class Simple(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv2 = http.server.ThreadingHTTPServer(('127.0.0.1', 8796), functools.partial(Simple, directory=VIDE))
threading.Thread(target=srv2.serve_forever, daemon=True).start()

erreurs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 800})
    ctx.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: erreurs.append(str(e)))
    pg.goto('http://127.0.0.1:8795/')
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    pg.wait_for_timeout(600)

    print('1. couleurs, rangees, toasts')
    verifie('07.6 le gris --dim se lit (#8e8ea8)', pg.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--dim').trim()") == '#8e8ea8')
    verifie('07.5 une fleche de rangee invisible ne prend pas les clics',
            pg.evaluate("() => { const r = document.querySelector('.rail-btn'); return !r || getComputedStyle(r).pointerEvents === 'none'; }"))
    pg.evaluate("() => { toast('Erreur importante', 'bad'); toast('Message neutre'); }")
    pg.wait_for_timeout(200)
    verifie('07.18 un message neutre attend que l\'erreur parte', pg.evaluate("() => $('#toast').textContent") == 'Erreur importante')
    verifie('07.20 le toast laisse passer les clics', pg.evaluate("() => getComputedStyle($('#toast')).pointerEvents") == 'none')
    pg.evaluate("() => { toastErreurJusque = 0; toast('ok', 'ok'); }")
    verifie('07.25 la recherche annonce « / »', '(/)' in pg.evaluate("() => $('#q').placeholder"))

    print('2. fiche, retour, notes')
    pg.evaluate("() => { S.view = 'all'; S.query = ''; render(); }")
    pg.wait_for_timeout(300)
    pg.locator(".gridview [data-anime='serie-a']").first.click()
    pg.wait_for_timeout(500)
    verifie('07.12 le Retour dit d\'ou l\'on vient', pg.evaluate("() => $('.backbtn[data-retour]').textContent") == '‹ Toutes les séries')
    pg.click('.backbtn[data-retour]')
    pg.wait_for_timeout(600)
    verifie('07.12 et y ramene', pg.evaluate("() => S.view") == 'all', pg.evaluate("() => S.view"))
    pg.locator(".gridview [data-anime='serie-a']").first.click()
    pg.wait_for_timeout(500)
    sel = "[role=slider][data-rate^='e:']"
    verifie('07.13 une note d\'episode est un seul curseur', pg.locator(sel).count() == 3 and
            pg.evaluate("() => $$('.ep .hz').every(b => b.tabIndex === -1)"))
    pg.focus(sel)
    pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(150); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(250)
    v = pg.evaluate("() => document.activeElement.getAttribute('aria-valuenow')")
    verifie('07.13 deux fleches: une etoile, le focus reste', v == '2', v)
    verifie('07.24 un episode est un bouton', pg.evaluate("() => { const e = $('.ep'); return e.getAttribute('role') === 'button' && /Épisode 1/.test(e.getAttribute('aria-label')); }"))
    pg.focus('.ep'); pg.keyboard.press(' ')
    pg.wait_for_function("() => !P.hidden", timeout=10000)
    verifie('07.24 Espace lance l\'episode', True)

    print('3. lecteur, fil, scans: l\'aide a un bouton')
    pg.evaluate("() => V.pause()")
    pg.evaluate("() => poke()"); pg.click('#pAideBtn'); pg.wait_for_timeout(200)
    verifie('07.3 le bouton « ? » ouvre l\'aide du lecteur', pg.evaluate("() => !$('#pAide').hidden"))
    pg.keyboard.press('Escape'); pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    pg.evaluate("() => { if (!P.hidden) closePlayer(); openEdits('serie-a'); }")
    pg.wait_for_timeout(600)
    pg.click('#edAideBtn'); pg.wait_for_timeout(200)
    verifie('07.9 le « ? » du dock rouvre l\'aide du fil', pg.evaluate("() => !!ED.querySelector('.ed-aide') && /bord/i.test(ED.querySelector('.ed-aide').textContent)"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
    pg.evaluate("() => closeEdits()")
    verifie('07.42 l\'hote voit le format de l\'edit', pg.evaluate("() => edLegende(S.byKey.get('serie-a').edits[0], null)") != '')
    pg.evaluate("() => { const a = S.byKey.get('manga-test'); const g = a.scanGroups[0]; openScan(chapSpec(a, g, g.chapters[0])); }")
    pg.wait_for_timeout(600)
    pg.evaluate("() => svPoke()"); pg.click('#svAideBtn'); pg.wait_for_timeout(200)
    verifie('07.25 le « ? » des scans liste gestes et touches', pg.evaluate("() => !$('#svAide').hidden && /Double tap/.test($('#svAide').textContent)"))
    pg.keyboard.press('Escape'); pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
    verifie('Echap ferme l\'aide, puis les scans', pg.evaluate("() => SV.hidden"))
    verifie('07.27 le compteur dit « chapitre »', pg.evaluate("() => compteLectures(S.byKey.get('manga-test'))") == '1 chapitre')

    print('4. panneaux')
    pg.evaluate("() => { S.view = 'home'; render(); }")
    pg.focus('#btnReglages'); pg.keyboard.press('Enter'); pg.wait_for_timeout(300)
    verifie('07.15 les parametres prennent le focus', pg.evaluate("() => $('#reglagesPanel').contains(document.activeElement)"))
    for _ in range(30): pg.keyboard.press('Tab')
    verifie('07.15 Tab reste dans le panneau', pg.evaluate("() => $('#reglagesPanel').contains(document.activeElement)"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200)
    verifie('07.15 Echap rend le focus au bouton', pg.evaluate("() => $('#reglagesPanel').hidden && document.activeElement === $('#btnReglages')"))
    pg.evaluate("() => ouvrirCompte('inscription')"); pg.wait_for_timeout(300)
    verifie('07.17 des etiquettes, la regle du mot de passe avant l\'erreur',
            pg.evaluate("() => { const p = $('#comptePanel'); return [...p.querySelectorAll('.cp-champ > span')].map(s => s.textContent).join('|') === 'Pseudo|Mot de passe' && !!$('#cpAideMdp') && p.querySelector('.cp-err').getAttribute('role') === 'alert'; }"))
    pg.keyboard.press('Escape')

    print('5. au doigt')
    tel = b.new_context(viewport={'width': 390, 'height': 760}, is_mobile=True, has_touch=True, device_scale_factor=2)
    tel.add_init_script("try { localStorage.setItem('ad2.edAide', 'true') } catch(e) {}")
    pt = tel.new_page(); pt.on('pageerror', lambda e: erreurs.append(str(e)))
    pt.goto('http://127.0.0.1:8795/')
    pt.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    verifie('07.1 la recherche a 16 px (pas de loupe sur iPhone)', pt.evaluate("() => getComputedStyle($('#q')).fontSize") == '16px')
    verifie('07.5 pas de fleche de rangee au doigt', pt.evaluate("() => $$('.rail-btn').every(r => getComputedStyle(r).display === 'none')"))
    pt.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-a'; render(); }")
    pt.wait_for_timeout(400)
    pt.evaluate("""() => { const e = $('.ep .epinfo'), r = e.getBoundingClientRect();
        e.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch', clientX: r.left + 20, clientY: r.top + 10, isPrimary: true })); }""")
    pt.wait_for_timeout(700)
    verifie('07.44 l\'appui long ouvre le menu de l\'episode', pt.evaluate("() => !CTX.hidden"))
    tel.close()

    print('6. un lien qui ne repond pas encore')
    pv = ctx.new_page(); pv.on('pageerror', lambda e: erreurs.append(str(e)))
    pv.goto('http://127.0.0.1:8796/')
    pv.wait_for_function("() => document.getElementById('welcome').classList.contains('attente')", timeout=30000)
    verifie('07.10 l\'invite voit l\'attente, pas « choisis ton dossier »',
            pv.evaluate("() => /pas encore/.test($('.big').textContent) && !$('#wRetry').hidden && getComputedStyle($('#drop')).display === 'none'"))
    pv.click('#wProprio'); pv.wait_for_timeout(200)
    verifie('07.10 le proprietaire retrouve son bouton', pv.evaluate("() => getComputedStyle($('#drop')).display !== 'none' && document.activeElement === $('#btnPick')"))

    print('7. par le lien, les images se font sur le PC')
    import urllib.request, urllib.error
    def entete(chemin):
        with urllib.request.urlopen('http://127.0.0.1:8795/' + chemin, timeout=60) as r:
            return r.status, r.headers.get('Content-Type'), len(r.read()), r.headers.get('Cache-Control') or ''
    st, typ, n, cc = entete('videos/serie-a/saison1/serie-a_2.mp4?vignette=1')
    verifie("08.9 la vignette d'un episode: un petit JPEG, garde un jour", st == 200 and typ == 'image/jpeg' and 200 < n < 60000 and 'max-age' in cc, (st, typ, n, cc))
    try:
        entete('videos/serie-a/saison1/absent.mp4?vignette=1'); code = 200
    except urllib.error.HTTPError as e:
        code = e.code
    verifie('08.9 pas de vignette: 404, la page fait sans', code == 404, code)
    st, typ, n, _ = entete('videos/manga-test/tome-1/chapitre-1/001.png?mini=400&couv=1')
    verifie("08.10 la couverture d'un chapitre: une copie reduite", typ == 'image/jpeg' and n < 60000, (typ, n))
    st, typ, n, _ = entete('videos/manga-test/tome-1/chapitre-1/002.png?mini=400&couv=1')
    verifie('08.10 une autre page: jamais de copie (le cache ne se remplit pas)', typ == 'image/png', typ)
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-b'; render(); }")
    pg.wait_for_function("() => [...document.querySelectorAll('.ep img[data-thumbimg]')].filter(i => i.complete && i.naturalWidth).length >= 3", timeout=30000)
    verifie('08.9 la fiche montre les vignettes du serveur', pg.evaluate("() => $$('.ep img[data-thumbimg]').every(i => /vignette=1/.test(i.src) && i.naturalWidth === 320)"))

    print('8. le code de la page: compresse, garde tant que son empreinte tient')
    import gzip as _gz, re as _re
    def demander(chemin):
        rq = urllib.request.Request('http://127.0.0.1:8795/' + chemin, headers={'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(rq, timeout=30) as r:
            return r.headers.get('Content-Encoding'), r.headers.get('Cache-Control') or '', r.read()

    enc, cc, corps = demander('')
    page = _gz.decompress(corps).decode('utf-8') if enc == 'gzip' else corps.decode('utf-8')
    v = _re.search(r'js/03-etat\.js\?v=([0-9a-f]{10})', page)
    verifie('08.17 la page part compressee et se revalide', enc == 'gzip' and 'no-cache' in cc and v, (enc, cc))
    enc, cc, corps = demander('js/03-etat.js?v=' + v.group(1))
    verifie('08.17 un script a la bonne empreinte: compresse, garde un an', enc == 'gzip' and 'immutable' in cc and len(corps) < 40000, (enc, cc, len(corps)))
    enc, cc, _ = demander('js/03-etat.js?v=0000000000')
    verifie('08.17 une empreinte perimee: jamais garde', 'immutable' not in cc and 'no-cache' in cc, cc)
    with open(os.path.join(T, 'js', '03-etat.js'), 'a', encoding='utf-8') as f:
        f.write('\n// change\n')
    enc, cc, corps = demander('index.html')
    v2 = _re.search(r'js/03-etat\.js\?v=([0-9a-f]{10})', _gz.decompress(corps).decode('utf-8'))
    verifie('08.17 un script change: la page le renumerote toute seule', v2 and v2.group(1) != v.group(1), (v.group(1), v2 and v2.group(1)))

    print('9. le service worker: les scripts sans reseau, la page hors ligne')
    cw = b.new_context(viewport={'width': 1000, 'height': 700})
    pw = cw.new_page(); pw.on('pageerror', lambda e: erreurs.append(str(e)))
    pw.goto('http://127.0.0.1:8795/')
    pw.evaluate("() => navigator.serviceWorker.ready")
    pw.reload(); pw.wait_for_function("() => !!navigator.serviceWorker.controller && typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    pw.wait_for_timeout(800)
    # le nom du cache vient de sw.js: il change a chaque version du service worker
    cache = _re.search(r"const CACHE = '([^']+)'", open(os.path.join(SRC, 'sw.js'), encoding='utf-8').read()).group(1)
    garde = pw.evaluate("""async (nom) => { const c = await caches.open(nom);
        const r = await c.match(new URL('js/03-etat.js', location.href).href);
        return r ? r.headers.get('X-Netflox-V') : null; }""", cache)
    attendu = pw.evaluate("() => (document.querySelector('script[src^=\"js/03-etat.js\"]').getAttribute('src').match(/v=(\\w+)/) || [])[1]")
    verifie('08.18 un script garde avec son empreinte', garde and garde == attendu, (garde, attendu))
    cw.set_offline(True)
    pw.reload(); pw.wait_for_function("() => typeof S !== 'undefined' && typeof render === 'function'", timeout=15000)
    verifie('08.18 hors ligne, la page rouvre avec son code', pw.evaluate("() => typeof openPlayer === 'function'"))
    cw.close()

    verifie('aucune erreur JS', not erreurs, erreurs[:5])
    b.close()

srv.shutdown(); srv2.shutdown()
shutil.rmtree(T, ignore_errors=True); shutil.rmtree(VIDE, ignore_errors=True)
print()
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
