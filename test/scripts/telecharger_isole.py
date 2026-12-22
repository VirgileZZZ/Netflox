"""« Télécharger l'épisode », sur une bibliotheque factice (jamais la vraie):
   python test/scripts/telecharger_isole.py   (ffmpeg, ffprobe et Playwright requis)

   Le partage assemble un MP4 sans reencoder: la video, son audio, la VF
   d'a cote, et les sous-titres ranges dedans (mov_text), pas incrustes.
   Puis la page: le bouton « Télécharger les 3 prochains » est parti, le menu
   d'un episode (clic droit, appui long sur telephone) propose le fichier, et
   « Enregistrer » le donne a l'appareil.
"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager
from playwright.sync_api import sync_playwright

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""), flush=True)

FF, FP = shutil.which('ffmpeg'), shutil.which('ffprobe')
CACHE = os.path.join(tempfile.gettempdir(), 'netflox-medias-test')
os.makedirs(CACHE, exist_ok=True)
def media(nom, *args):
    p = os.path.join(CACHE, nom)
    if not os.path.exists(p): subprocess.run([FF, '-y', '-loglevel', 'error', *args, p], check=True)
    return p
EP = media('dl-ep.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440',
           '-t', '6', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest')
EP_HEVC = media('dl-ep-hevc.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=330',
                '-t', '4', '-c:v', 'libx265', '-preset', 'ultrafast', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-shortest')
# une video qui porte deja la VF en piste 2 (comme les MP4 de Game of Thrones)
EP_VF = media('dl-ep-vf.mp4', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=500',
              '-f', 'lavfi', '-i', 'sine=frequency=600', '-t', '4', '-map', '0', '-map', '1', '-map', '2',
              '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
              '-metadata:s:a:0', 'language=eng', '-metadata:s:a:1', 'language=fre', '-shortest')
VF = media('dl-vf.m4a', '-f', 'lavfi', '-i', 'sine=frequency=880', '-t', '6', '-c:a', 'aac')
AFFICHE = media('idees-affiche.jpg', '-f', 'lavfi', '-i', 'testsrc=size=1000x1500', '-frames:v', '1')

T = tempfile.mkdtemp(prefix='netflox-dl-')
for f in ('index.html', 'sw.js', 'manifest.webmanifest'):
    shutil.copy(os.path.join(SRC, f), T)
for d in ('js', 'css', 'assets', 'icones'):
    shutil.copytree(os.path.join(SRC, d), os.path.join(T, d))
V = os.path.join(T, 'videos')
S1 = os.path.join(V, 'serie-alpha', 'saison1')
os.makedirs(os.path.join(S1, 'sous-titres'))
os.makedirs(os.path.join(S1, 'audio'))
shutil.copy(EP, os.path.join(S1, 'serie-alpha_1.mp4'))
shutil.copy(EP_HEVC, os.path.join(S1, 'serie-alpha_2.mp4'))
shutil.copy(EP_VF, os.path.join(S1, 'serie-alpha_3.mp4'))
shutil.copy(EP, os.path.join(S1, 'serie-alpha_4.mp4'))
shutil.copy(AFFICHE, os.path.join(V, 'serie-alpha', 'serie-alpha.jpg'))
for n in (1, 2, 3):
    open(os.path.join(S1, 'sous-titres', 'serie-alpha_%d.fr.vtt' % n), 'w', encoding='utf-8').write(
        "WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nBonjour à tous.\n\n00:00:02.500 --> 00:00:03.500\nJe suis ton père.\n")
    open(os.path.join(S1, 'sous-titres', 'serie-alpha_%d.en.srt' % n), 'w', encoding='utf-8').write(
        "1\n00:00:00,500 --> 00:00:02,000\nHello everyone.\n")
    shutil.copy(VF, os.path.join(S1, 'audio', 'serie-alpha_%d.fr.m4a' % n))
# une autre serie: ses pistes ne s'invitent pas chez serie-alpha
S2 = os.path.join(V, 'serie-beta', 'saison1')
os.makedirs(os.path.join(S2, 'sous-titres'))
shutil.copy(EP, os.path.join(S2, 'serie-beta_1.mp4'))
open(os.path.join(S2, 'sous-titres', 'serie-beta_1.de.vtt'), 'w', encoding='utf-8').write(
    "WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nHallo.\n")
json.dump({"version": 1, "serie": "serie-alpha", "titres_episodes": {"saison1/serie-alpha_1.mp4": "La lettre de Roxy"}},
          open(os.path.join(V, 'serie-alpha', 'bibliotheque.json'), 'w', encoding='utf-8'))

partager.RACINE = T
partager.construire_index()
PORT = 8811
srv = partager.Serveur(('127.0.0.1', PORT), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d' % PORT
SORTIES = tempfile.mkdtemp(prefix='netflox-dl-recu-')


def appel(chemin, corps=None, entetes=None):
    req = urllib.request.Request(URL + chemin, data=json.dumps(corps).encode() if corps is not None else None,
                                 headers=dict({'Content-Type': 'application/json'}, **(entetes or {})))
    try:
        r = urllib.request.urlopen(req, timeout=60)
        return r.status, json.loads(r.read() or b'{}'), r.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}'), e.headers


def u(rel):
    return '/videos/' + '/'.join(urllib.parse.quote(m) for m in rel.split('/'))


def attendre(rep, limite=60):
    fin = time.time() + limite
    while rep.get('etat') in ('attente', 'prepare') and time.time() < fin:
        time.sleep(0.3)
        rep = appel('/__telecharger?id=' + rep['id'])[1]
    return rep


def sonder(chemin):
    r = subprocess.run([FP, '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', chemin],
                       capture_output=True, check=True)
    return json.loads(r.stdout)


def recevoir(url, nom):
    p = os.path.join(SORTIES, nom)
    with urllib.request.urlopen(URL + url, timeout=60) as r, open(p, 'wb') as f:
        shutil.copyfileobj(r, f)
        return p, r.headers


def pistes(info, genre):
    return [s for s in info['streams'] if s['codec_type'] == genre]


print("1. le partage assemble un MP4 : video, audio, VF d'a cote, sous-titres ranges dedans")
corps = {'v': u('serie-alpha/saison1/serie-alpha_1.mp4'),
         's': [u('serie-alpha/saison1/sous-titres/serie-alpha_1.fr.vtt'), u('serie-alpha/saison1/sous-titres/serie-alpha_1.en.srt')],
         'a': [u('serie-alpha/saison1/audio/serie-alpha_1.fr.m4a')],
         'd': u('serie-alpha/saison1/sous-titres/serie-alpha_1.fr.vtt'),
         'nom': 'Serie Alpha - Ép. 1 - La lettre de Roxy'}
code, rep, _ = appel('/__telecharger', corps)
verifie('la preparation demarre', code == 200 and rep.get('ok') and rep.get('id'), rep)
rep = attendre(rep)
verifie('puis le fichier est pret, avec sa taille et son adresse', rep.get('etat') == 'pret' and rep.get('taille', 0) > 10000 and rep.get('url'), rep)
chemin, ent = recevoir(rep['url'], 'ep1.mp4')
cd = ent.get('Content-Disposition', '')
verifie('servi en piece jointe, le nom accentue compris', cd.startswith('attachment') and "filename*=UTF-8''Serie%20Alpha%20-%20%C3%89p.%201" in cd, cd)
verifie('video/mp4, sa taille annoncee, rien de garde en cache', ent.get('Content-Type') == 'video/mp4'
        and int(ent.get('Content-Length', 0)) == os.path.getsize(chemin) and 'no-store' in ent.get('Cache-Control', ''))
info = sonder(chemin)
src = sonder(os.path.join(S1, 'serie-alpha_1.mp4'))
verifie('une seule video, recopiee sans reencoder (meme codec, meme debit)',
        len(pistes(info, 'video')) == 1 and pistes(info, 'video')[0]['codec_name'] == 'h264'
        and pistes(info, 'video')[0].get('bit_rate') == pistes(src, 'video')[0].get('bit_rate'))
aud = pistes(info, 'audio')
verifie("deux pistes audio : celle de la video, puis la VF d'a cote nommee « Français »",
        len(aud) == 2 and aud[1]['tags'].get('language') == 'fre' and aud[1]['tags'].get('handler_name') == 'Français',
        [(a['tags'].get('language'), a['tags'].get('handler_name')) for a in aud])
sts = pistes(info, 'subtitle')
verifie('deux sous-titres en pistes mov_text (pas incrustes), fr puis en',
        len(sts) == 2 and all(s['codec_name'] == 'mov_text' for s in sts)
        and [s['tags'].get('language') for s in sts] == ['fre', 'eng']
        and [s['tags'].get('handler_name') for s in sts] == ['Français', 'Anglais'], [(s['codec_name'], s['tags']) for s in sts])
verifie('le francais, allume dans le lecteur, l\'est dans le fichier; l\'anglais non',
        sts[0]['disposition']['default'] == 1 and sts[1]['disposition']['default'] == 0)
duree = float(info['format']['duration'])
verifie('la duree de l\'episode, entiere', 5.5 < duree < 6.6, duree)
# le texte des sous-titres est bien dedans
r = subprocess.run([FF, '-v', 'error', '-i', chemin, '-map', '0:s:0', '-f', 'webvtt', '-'], capture_output=True)
verifie('le texte du .vtt est dans la piste', 'Je suis ton père.' in r.stdout.decode('utf-8', 'replace'))

print('2. la reprise : une coupure ne recommence pas tout')
req = urllib.request.Request(URL + rep['url'], headers={'Range': 'bytes=100-199'})
r = urllib.request.urlopen(req)
morceau = r.read()
verifie('206 et les 100 octets demandes', r.status == 206 and len(morceau) == 100
        and r.headers.get('Content-Range') == 'bytes 100-199/%d' % os.path.getsize(chemin)
        and morceau == open(chemin, 'rb').read()[100:200])
req = urllib.request.Request(URL + rep['url'], headers={'Range': 'bytes=999999999-'})
try:
    urllib.request.urlopen(req); verifie('une plage hors du fichier : 416', False)
except urllib.error.HTTPError as e:
    verifie('une plage hors du fichier : 416', e.code == 416)

print('3. la meme demande retrouve le fichier deja pret')
code, rep2, _ = appel('/__telecharger', corps)
verifie('meme preparation, prete tout de suite', rep2.get('etat') == 'pret' and rep2.get('id') == rep['id'], rep2)

print('4. HEVC : etiquete hvc1, sinon un iPhone ne le lit pas')
code, rep, _ = appel('/__telecharger', {'v': u('serie-alpha/saison1/serie-alpha_2.mp4'), 's': [], 'a': [], 'nom': 'hevc'})
rep = attendre(rep)
chemin, _ = recevoir(rep['url'], 'hevc.mp4')
v = pistes(sonder(chemin), 'video')[0]
verifie('hevc, etiquette hvc1', v['codec_name'] == 'hevc' and v.get('codec_tag_string') == 'hvc1', v.get('codec_tag_string'))

print('5. la VF deja dans la video ne se double pas')
code, rep, _ = appel('/__telecharger', {'v': u('serie-alpha/saison1/serie-alpha_3.mp4'),
                                         's': [u('serie-alpha/saison1/sous-titres/serie-alpha_3.fr.vtt')],
                                         'a': [u('serie-alpha/saison1/audio/serie-alpha_3.fr.m4a')], 'd': None, 'nom': 'vf'})
rep = attendre(rep)
chemin, _ = recevoir(rep['url'], 'vf.mp4')
info = sonder(chemin)
verifie('deux pistes audio (eng, fre), pas trois', [a['tags'].get('language') for a in pistes(info, 'audio')] == ['eng', 'fre'],
        [a['tags'].get('language') for a in pistes(info, 'audio')])
# « Aucun »: rien n'est choisi, mais le format MP4 allume tout de meme la premiere piste
verifie('« Aucun » dans le lecteur : rien de choisi en plus de ce que le MP4 impose',
        sum(s['disposition']['default'] for s in pistes(info, 'subtitle')) <= 1)

print('6. ce qui ne passe pas')
for nom, v in (('le code de la page', '/js/09-fiches.js'), ('une remontee', '/videos/../outils/partager.py'),
               ('une remontee encodee', '/videos/serie-alpha/%2e%2e/%2e%2e/outils/partager.py'),
               ('un fichier absent', u('serie-alpha/saison1/absent.mp4')), ('pas une video', u('serie-alpha/serie-alpha.jpg'))):
    code, r, _ = appel('/__telecharger', {'v': v, 'nom': 'x'})
    verifie(nom + ' : refuse', code == 404 and not r.get('ok'), (code, r))
code, rep, _ = appel('/__telecharger', {'v': u('serie-alpha/saison1/serie-alpha_4.mp4'),
                                         's': [u('serie-beta/saison1/sous-titres/serie-beta_1.de.vtt'), '/js/00-etat.js', '/videos/../index.html'],
                                         'nom': 'a/b:c*?"<>|.'})
rep = attendre(rep)
verifie("les sous-titres d'une autre serie ou hors des videos sont ignores",
        rep.get('etat') == 'pret' and not pistes(sonder(recevoir(rep['url'], 'ep4.mp4')[0]), 'subtitle'))
verifie('un nom de fichier nettoye (ni / ni : ni point final)', rep.get('nom') == 'a b c.mp4', rep.get('nom'))
code, r, _ = appel('/__telecharger', {'v': u('serie-alpha/saison1/serie-alpha_1.mp4')}, {'Origin': 'https://ailleurs.example'})
verifie("une page d'un autre site ne lance rien : 403", code == 403)
verifie('un identifiant inconnu : etat inconnu', appel('/__telecharger?id=nimporte')[1].get('etat') == 'inconnu')
try:
    urllib.request.urlopen(URL + '/__telecharger/nimporte/x.mp4'); verifie('un fichier inconnu : 404', False)
except urllib.error.HTTPError as e:
    verifie('un fichier inconnu : 404', e.code == 404)
# un invite sans le code du partage
partager.CODE_PARTAGE['valeur'] = '4321'
code, r, _ = appel('/__telecharger', corps, {'Cf-Connecting-Ip': '198.51.100.9'})
verifie('un invite sans le code : 401', code == 401 and r.get('code'))
s, r, _ = appel('/__telecharger?id=' + rep['id'], None, {'Cf-Connecting-Ip': '198.51.100.9'})
verifie("ni l'avancee : 401", s == 401)
partager.CODE_PARTAGE['valeur'] = ''

print('7. le menage')
orphelin = os.path.join(T, partager.CACHE_TELECHARGEMENTS, 'reste-d-avant.mp4')
open(orphelin, 'wb').write(b'x' * 100)
appel('/__telecharger', corps)
verifie("ce qu'un partage precedent a laisse part a la demande suivante", not os.path.exists(orphelin))
verifie('le fichier en cours de service reste', os.path.isfile(os.path.join(T, partager.CACHE_TELECHARGEMENTS, rep['id'] + '.mp4')))

print('8. la page, sur un telephone')
erreurs = []
INIT = "try { localStorage.setItem('ad2.edAide', 'true'); localStorage.setItem('ad2.sublang', JSON.stringify('en')); } catch (e) {}"
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                        accept_downloads=True)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: erreurs.append(str(e)))
    pg.goto(URL + '/')
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length >= 2", timeout=30000)
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-alpha'; S.seasonKey = null; render(); scrollTo(0, 0); }")
    pg.wait_for_timeout(400)
    verifie('la fiche n\'a plus « Télécharger les 3 prochains »',
            pg.evaluate("() => !document.querySelector('[data-hl-suite]') && !/prochains?/.test(document.querySelector('#view-anime').textContent)"))
    # l'appui long sur la ligne d'un episode (un vrai doigt, par CDP)
    pg.evaluate("() => { const b = document.querySelector('[data-vue-eps=\"liste\"]'); if (b) b.click(); }")
    pg.wait_for_timeout(200)
    ligne = pg.locator('#view-anime .ep[data-play$="serie-alpha_1.mp4"]').first
    ligne.scroll_into_view_if_needed()
    bx = ligne.bounding_box()
    cdp = ctx.new_cdp_session(pg)
    x, y = bx['x'] + bx['width'] / 2, bx['y'] + bx['height'] / 2
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    pg.wait_for_timeout(900)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    pg.wait_for_timeout(200)
    item = pg.locator('#ctxMenu [data-ctx="fichier"]')
    verifie("l'appui long ouvre le menu, avec « Télécharger l'épisode » et sa taille",
            pg.evaluate("() => !document.querySelector('#ctxMenu').hidden") and item.count() == 1
            and 'Télécharger l’épisode' in item.inner_text() and item.inner_text().rstrip().endswith('o'),
            item.inner_text() if item.count() else '')
    boite = pg.evaluate("() => { const r = document.querySelector('#ctxMenu').getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom]; }")
    verifie('le menu tient dans l\'ecran', boite[0] >= 0 and boite[1] <= 390 and boite[2] >= 0 and boite[3] <= 844, boite)
    verifie("lacher le doigt ne declenche pas l'option sous lui (iPhone)",
            pg.evaluate("() => !document.querySelector('#ctxMenu').hidden && document.querySelector('#player').hidden"))
    item.click()
    pg.wait_for_selector('#toast.on .tundo', timeout=30000)
    verifie('« Fichier prêt », avec « Enregistrer »', 'Fichier prêt' in pg.inner_text('#toast') and pg.inner_text('#toast .tundo') == 'Enregistrer',
            pg.inner_text('#toast'))
    with pg.expect_download(timeout=30000) as dl:
        pg.click('#toast .tundo')
    d = dl.value
    recu = os.path.join(SORTIES, 'page.mp4')
    d.save_as(recu)
    # le titre d'un episode pas encore vu reste cache (reglage anti-spoiler, actif par defaut)
    verifie('« Enregistrer » donne le fichier, nomme d\'apres la serie et l\'episode, sans divulgacher son titre',
            d.suggested_filename == 'Serie Alpha - Ép. 1.mp4', d.suggested_filename)
    info = sonder(recu)
    sts = pistes(info, 'subtitle')
    verifie('dedans : 1 video, 2 audio (VO + VF), 2 sous-titres',
            len(pistes(info, 'video')) == 1 and len(pistes(info, 'audio')) == 2 and len(sts) == 2)
    verifie("la langue choisie dans le lecteur (anglais) est celle allumee",
            [s['tags'].get('language') for s in sts if s['disposition']['default']] == ['eng'],
            [(s['tags'].get('language'), s['disposition']['default']) for s in sts])
    # une seconde demande pendant la preparation n'en lance pas une autre
    txt = pg.evaluate("() => { const e = findEp('serie-alpha/saison1/serie-alpha_4.mp4'); telechargerFichier(e); telechargerFichier(e); return document.querySelector('#toast').textContent; }")
    verifie('deux appuis : « déjà en préparation »', 'déjà en préparation' in txt, txt)
    pg.wait_for_selector('#toast.on .tundo', timeout=30000)
    # sans partage (dossier ouvert sur le PC, l'app), pas d'option
    verifie("sans partage (l'app, un dossier ouvert) : pas d'option",
            pg.evaluate("() => { const m = S.mode; S.mode = 'fs'; const r = fichierDispo(findEp('serie-alpha/saison1/serie-alpha_1.mp4')); S.mode = m; return r; }") is False)
    b.close()
verifie('aucune erreur de page', not erreurs, erreurs)

srv.shutdown()
srv.server_close()
shutil.rmtree(T, ignore_errors=True)
shutil.rmtree(SORTIES, ignore_errors=True)
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
