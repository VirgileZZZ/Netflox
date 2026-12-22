"""Netflox au telephone, sur une bibliotheque factice et vicieuse (jamais la vraie):
   python test/scripts/mobile_isole.py [--captures=<dossier>] [--appareils=se-320,iphone-390]

Chaque vue (accueil, grilles, fiches, episode, recherche, documents, Ton annee,
lecteur, scans, document, fil d'edits, panneaux, menus, accueil sans reseau)
est ouverte sur des ecrans de 280 a 844 px, en portrait et en paysage, puis
passee au crible, ecran par ecran en descendant:

  - debord     la page defile de cote, ou un element sort de l'ecran sans
               conteneur qui defile;
  - couvert    un bouton ou un lien qu'un autre element recouvre (le clic
               tomberait a cote): on demande au navigateur ce qu'il y a sous
               le centre et les cotes du bouton;
  - texte      deux textes qui se chevauchent;
  - coupe      un texte coupe net (ni points de suspension, ni nombre de
               lignes voulu);
  - cible      une cible tactile de moins de 24 px;
  - champ      un champ en dessous de 16 px: l'iPhone zoome dessus.

La bibliotheque a des titres interminables, un mot de 50 lettres sans espace,
une serie d'une lettre, du japonais et de l'arabe, 36 episodes, 12 chapitres,
un document avec un tableau large et une adresse sans fin.
"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, functools, http.server
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager
from playwright.sync_api import sync_playwright

def option(nom, defaut=None):
    for a in sys.argv[1:]:
        if a.startswith('--' + nom + '='):
            return a.split('=', 1)[1]
    return defaut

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
LARGE = media('mobile-large.jpg', '-f', 'lavfi', '-i', 'testsrc=size=1600x900', '-frames:v', '1')
PAGE = media('idees-page.png', '-f', 'lavfi', '-i', 'testsrc=size=600x900', '-frames:v', '1')

T = tempfile.mkdtemp(prefix='netflox-mobile-')
CAPTURES = option('captures', os.path.join(T, 'captures'))
os.makedirs(CAPTURES, exist_ok=True)
for f in ('index.html', 'sw.js', 'manifest.webmanifest', 'comptes.html'):
    shutil.copy(os.path.join(SRC, f), T)
for d in ('js', 'css', 'assets', 'icones'):
    shutil.copytree(os.path.join(SRC, d), os.path.join(T, d))
V = os.path.join(T, 'videos')

def fiche(serie, **champs):
    json.dump(dict({"version": 1, "serie": serie}, **champs),
              open(os.path.join(V, serie, 'bibliotheque.json'), 'w', encoding='utf-8'), ensure_ascii=False)

def serie(nom, saisons=1, eps=3, affiche=AFFICHE, sous_titres=False):
    for s in range(1, saisons + 1):
        d = os.path.join(V, nom, 'saison%d' % s)
        os.makedirs(d, exist_ok=True)
        for i in range(1, eps + 1):
            shutil.copy(EP, os.path.join(d, '%s_%d.mp4' % (nom, i)))
        if sous_titres:
            st = os.path.join(d, 'sous-titres'); os.makedirs(st, exist_ok=True)
            for i in range(1, eps + 1):
                open(os.path.join(st, '%s_%d.fr.vtt' % (nom, i)), 'w', encoding='utf-8').write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nJe suis ton père, et ceci est une réplique beaucoup trop longue pour tenir sur une seule ligne d'un téléphone.\n")
                open(os.path.join(st, '%s_%d.en.vtt' % (nom, i)), 'w', encoding='utf-8').write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nI am your father.\n")
    if affiche:
        shutil.copy(affiche, os.path.join(V, nom, nom + '.jpg'))

LONG = 'Les Chroniques Interminables du Royaume Oublié des Brumes Éternelles'
MOT = 'Supercalifragilisticexpialidocious0123456789abcdefghij'
UNI = '進撃の巨人 الموسم'
serie('serie-alpha', sous_titres=True)
os.makedirs(os.path.join(V, 'serie-alpha', 'edits'))
for i in (1, 2, 3):
    shutil.copy(EP, os.path.join(V, 'serie-alpha', 'edits', 'edit-%d.mp4' % i))
fiche('serie-alpha', categories=['Anime', 'Action', 'Fantasy', 'Isekai', 'Drame psychologique', 'Tranche de vie'],
      note_imdb=8.7, note=9,
      description=("Un jeune homme se réveille dans un monde qui n'est pas le sien. " * 6).strip(),
      notes_episodes_imdb={"saison1/serie-alpha_1.mp4": 7.4, "saison1/serie-alpha_2.mp4": 8.1, "saison1/serie-alpha_3.mp4": 9.8},
      titres_episodes={"saison1/serie-alpha_1.mp4": "La lettre que Roxy n'a jamais envoyée à celui qui l'attendait depuis toujours",
                       "saison1/serie-alpha_2.mp4": MOT})
open(os.path.join(V, 'serie-alpha', 'notes-de-lecture.md'), 'w', encoding='utf-8').write(
    "# Notes de lecture d'un titre qui ne tient pas sur une ligne de téléphone\n\n"
    "Une adresse sans fin : https://exemple.invalid/" + 'a' * 120 + "\n\n"
    "| Colonne un | Colonne deux | Colonne trois | Colonne quatre | Colonne cinq | Colonne six |\n|---|---|---|---|---|---|\n"
    "| " + " | ".join(['valeur longue %d' % i for i in range(6)]) + " |\n\n"
    "```\nune_ligne_de_code_tres_longue = fonction(argument_un, argument_deux, argument_trois, argument_quatre)\n```\n\n"
    "> Une citation un peu longue pour voir comment elle se replie sur un écran étroit.\n\n" + ("Un paragraphe ordinaire. " * 40))
serie(LONG, saisons=3, eps=12)
notes = {}
for s in range(1, 4):
    for i in range(1, 13):
        notes['saison%d/%s_%d.mp4' % (s, LONG, i)] = round(5 + ((s * 7 + i * 3) % 50) / 10, 1)
fiche(LONG, notes_episodes_imdb=notes, note_imdb=7.9, categories=['Fantasy'],
      titres_episodes={'saison1/%s_1.mp4' % LONG: 'Le premier jour du reste de leur interminable voyage vers les brumes'})
serie(MOT, affiche=None)
serie('X', eps=1)
serie(UNI, eps=2, affiche=LARGE)
for i in range(1, 9):
    serie('serie-%02d' % i, eps=2)
ch = os.path.join(V, 'manga-test')
for c in range(1, 13):
    nom = 'chapitre-%02d' % c if c != 12 else "chapitre-12 - Le commencement d'une aventure extraordinaire et sans fin"
    d = os.path.join(ch, 'tome-1', nom); os.makedirs(d)
    for p in range(1, 4):
        shutil.copy(PAGE, os.path.join(d, '%03d.png' % p))
fiche('manga-test', categories=['Manga'])

partager.RACINE = T
partager.construire_index()
PORT = 8806
srv = partager.Serveur(('127.0.0.1', PORT), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d/' % PORT
# la page seule, sans bibliotheque: l'ecran « le lien ne repond pas »
VIDE = tempfile.mkdtemp(prefix='netflox-mobile-vide-', dir=T)
for f in ('index.html', 'sw.js', 'manifest.webmanifest'):
    shutil.copy(os.path.join(SRC, f), VIDE)
for d in ('js', 'css', 'assets', 'icones'):
    shutil.copytree(os.path.join(SRC, d), os.path.join(VIDE, d))
class Simple(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv2 = http.server.ThreadingHTTPServer(('127.0.0.1', PORT + 1), functools.partial(Simple, directory=VIDE))
threading.Thread(target=srv2.serve_forever, daemon=True).start()

m = int(time.time() * 1000)
INIT = """
try {
  if (!sessionStorage.getItem('mobile.init')) {
    sessionStorage.setItem('mobile.init', '1');
    localStorage.setItem('ad2.edAide', 'true');
    // l'anti-spoiler cache les titres et les notes: on veut voir les plus longs
    localStorage.setItem('ad2.reglages', JSON.stringify({cacherTitres: false, cacherNotes: false}));
    localStorage.setItem('ad2.pg.serie-alpha/saison1/serie-alpha_2.mp4', JSON.stringify({t: 4, d: 8, at: %(m)d}));
    localStorage.setItem('ad2.pg.%(long)s/saison2/%(long)s_5.mp4', JSON.stringify({t: 3, d: 8, at: %(m)d - 5000}));
    localStorage.setItem('ad2.pg.%(mot)s/saison1/%(mot)s_1.mp4', JSON.stringify({t: 2, d: 8, at: %(m)d - 9000}));
    localStorage.setItem('ad2.fav.serie-alpha', JSON.stringify({on: 1, at: %(m)d}));
  }
} catch(e) {}
""" % {'m': m, 'long': LONG, 'mot': MOT}

# --------------------------------------------------------------- le crible --
AUDIT = r"""
(opts) => {
  opts = opts || {};
  const W = innerWidth, H = innerHeight;
  const portee = opts.portee ? document.querySelector(opts.portee) : document.body;
  if (!portee) return { erreur: 'portee introuvable: ' + opts.portee };
  window.__aidN = window.__aidN || 0;
  const id = (el) => el.__aid || (el.__aid = ++window.__aidN);
  const nom = (el) => {
    if (!el || el.nodeType !== 1) return String(el);
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    const c = [...el.classList].slice(0, 3); if (c.length) s += '.' + c.join('.');
    for (const a of el.attributes) if (a.name.startsWith('data-') && a.name !== 'data-tip') { s += '[' + a.name + ']'; break; }
    const t = (el.getAttribute('aria-label') || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 32);
    return t ? s + ' «' + t + '»' : s;
  };
  const cs = (el) => getComputedStyle(el);
  const invisible = (el) => {
    // un <details> ferme, un content-visibility: le navigateur le sait mieux
    if (el.checkVisibility && !el.checkVisibility({opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true})) return true;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement){
      const s = cs(e);
      if (s.visibility === 'hidden' || s.display === 'none' || +s.opacity < 0.05) return true;
      if (e === document.body) break;
    }
    return false;
  };
  // le rectangle visible: coupe par les ancetres qui ne debordent pas
  const visibleRect = (el) => {
    const r = el.getBoundingClientRect();
    let l = r.left, t = r.top, rr = r.right, b = r.bottom;
    for (let e = el.parentElement; e && e !== document.documentElement; e = e.parentElement){
      const s = cs(e);
      if (s.position === 'fixed' && e !== el) {}
      const cx = s.overflowX !== 'visible', cy = s.overflowY !== 'visible';
      if (cx || cy){
        const p = e.getBoundingClientRect();
        if (cx){ l = Math.max(l, p.left); rr = Math.min(rr, p.right); }
        if (cy){ t = Math.max(t, p.top); b = Math.min(b, p.bottom); }
      }
    }
    return { left: l, top: t, right: rr, bottom: b, width: rr - l, height: b - t };
  };
  const res = { debord: [], couverts: [], textes: [], coupes: [], rognes: [], depasse: [], horsEcran: [], encoche: [], cibles: [], champs: [], vus: [], horiz: [] };

  // 1. la page defile-t-elle de cote ?
  const sw = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
  if (sw > W + 1){
    const coupables = [];
    for (const el of portee.querySelectorAll('*')){
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.right <= W + 1) continue;
      let pris = false;
      for (let e = el.parentElement; e && e !== document.body; e = e.parentElement){
        const s = cs(e); if (s.overflowX !== 'visible'){ pris = true; break; }
      }
      if (!pris) coupables.push([Math.round(r.right), nom(el)]);
    }
    coupables.sort((a, b) => b[0] - a[0]);
    res.debord.push({ page: sw, ecran: W, elements: coupables.slice(0, 6) });
  }

  // 2. les barres collees en haut et en bas (fixes ou collantes)
  const barres = [];
  for (const el of document.querySelectorAll('body *')){
    const s = cs(el);
    if (s.position !== 'fixed' && s.position !== 'sticky') continue;
    if (invisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < W * 0.5 || r.height <= 0 || r.height > H * 0.4) continue;
    if (el.contains(portee) && el !== portee) continue;
    if (el.matches('.toast')) continue;      // un message passe, il ne borne pas l'ecran
    // une barre cachee sous un panneau ouvert ne compte pas: celle qu'on voit vraiment
    const dessus = document.elementFromPoint(r.left + r.width / 2, Math.min(H - 1, Math.max(0, r.top + r.height / 2)));
    if (!dessus || !el.contains(dessus)) continue;
    barres.push({ el, r });
  }
  let haut = 0, bas = H;
  for (const { r } of barres){
    if (r.top <= H * 0.3 && r.bottom <= H * 0.5) haut = Math.max(haut, r.bottom);
    else if (r.bottom >= H - 30 && r.top >= H * 0.5) bas = Math.min(bas, r.top);
  }
  const dansBarre = (el) => barres.some(b => b.el.contains(el));

  // 3. ce qui se clique: rien ne doit le recouvrir
  const SEL = 'button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=slider], [role=menuitem], summary';
  for (const el of portee.querySelectorAll(SEL)){
    if (el.disabled || invisible(el) || el.closest('[inert], [aria-hidden="true"]')) continue;
    const s = cs(el);
    if (s.pointerEvents === 'none') continue;
    let r = visibleRect(el);
    if (r.width < 2 || r.height < 2) continue;
    if (r.left < -1 || r.right > W + 1) continue;
    res.horiz.push(id(el));
    const fixe = dansBarre(el);
    // plus haut que la place entre les barres (une affiche en paysage): il
    // compte quand il en occupe l'essentiel, juge sur ce qu'on en voit
    if (!fixe && r.height > bas - haut - 4){
      const t = Math.max(r.top, haut + 2), bo = Math.min(r.bottom, bas - 2);
      if (bo - t >= 0.6 * (bas - haut - 4)) r = { left: r.left, right: r.right, width: r.width, top: t, bottom: bo, height: bo - t };
    }
    if (!fixe && (r.top < haut + 2 || r.bottom > bas - 2)) continue;
    if (r.top < 0 || r.bottom > H) continue;
    res.vus.push(id(el));
    // la cible tactile: un champ porte par son label se touche par tout le label;
    // les zones du graphique de « Ton annee » ont leur equivalent (« Voir les chiffres »)
    let vrai = el.getBoundingClientRect();
    const lab = el.closest('label') || (el.labels && el.labels[0]);
    if (lab){ const lr = lab.getBoundingClientRect(); if (lr.width * lr.height > vrai.width * vrai.height) vrai = lr; }
    // des etoiles: le doigt touche leurs demi-zones, qui debordent du dessin
    const hz = el.matches('.rate') && el.querySelector('.hz');
    if (hz){ const hr = hz.getBoundingClientRect(); vrai = { width: vrai.width, height: Math.max(vrai.height, hr.height) }; }
    if (Math.min(vrai.width, vrai.height) < 24 && !(el.tagName === 'A' && cs(el).display === 'inline') && !el.matches('.bm-zone'))
      res.cibles.push({ id: id(el), el: nom(el), taille: Math.round(vrai.width) + 'x' + Math.round(vrai.height) });
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !/^(range|checkbox|radio|color|file)$/.test(el.type) && parseFloat(s.fontSize) < 16)
      res.champs.push({ id: id(el), el: nom(el), police: s.fontSize });
    const points = [[0.5, 0.5], [0.15, 0.5], [0.85, 0.5]];
    for (const [fx, fy] of points){
      const x = r.left + r.width * fx, y = r.top + r.height * fy;
      const top = document.elementFromPoint(x, y);
      if (!top) continue;
      if (top === el || el.contains(top)) continue;
      if (top.closest('.toast') && !el.closest('.toast')) continue;   // un message passe dessus, puis s'en va
      // un label qui porte le champ, ou un parent cliquable qui le contient: ok
      if (top.contains(el) && (top.tagName === 'LABEL' || top.matches(SEL))) continue;
      if (el.labels && [...el.labels].some(l => l === top || l.contains(top))) continue;
      res.couverts.push({ id: id(el), el: nom(el), par: nom(top), point: [Math.round(x), Math.round(y)] });
      break;
    }
  }

  // 4. deux textes l'un sur l'autre
  const lignes = [], brutes = [];
  const walker = document.createTreeWalker(portee, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => /\S/.test(n.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT });
  const cache = new Map();
  for (let n = walker.nextNode(); n; n = walker.nextNode()){
    const p = n.parentElement;
    if (!p || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|OPTION)$/.test(p.tagName)) continue;
    if (!cache.has(p)) cache.set(p, invisible(p) ? null : visibleRect(p));
    const clip = cache.get(p);
    if (!clip || clip.width < 2 || clip.height < 2) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    for (const r of rg.getClientRects()){
      if (r.width >= 2 && r.bottom > 0 && r.top < H) brutes.push({ p, r });
      const l = Math.max(r.left, clip.left), t = Math.max(r.top, clip.top), rr = Math.min(r.right, clip.right), b = Math.min(r.bottom, clip.bottom);
      if (rr - l < 3 || b - t < 4) continue;
      if (b < 0 || t > H || rr < 0 || l > W) continue;
      lignes.push({ p, l, t, r: rr, b });
    }
  }
  // le plan d'un texte: le panneau fixe ou collant qui le porte. Ce qui defile
  // sous une barre opaque, ou sous un message flottant, est cache, pas superpose.
  const plans = new Map();
  const plan = (el) => {
    if (plans.has(el)) return plans.get(el);
    let p = document.body;
    for (let e = el; e && e !== document.body; e = e.parentElement){
      const s = cs(e).position; if (s === 'fixed' || s === 'sticky'){ p = e; break; }
    }
    plans.set(el, p); return p;
  };
  const deja = new Set();
  for (let i = 0; i < lignes.length; i++){
    const a = lignes[i];
    for (let j = i + 1; j < lignes.length; j++){
      const c = lignes[j];
      if (a.p === c.p || plan(a.p) !== plan(c.p)) continue;
      const ix = Math.min(a.r, c.r) - Math.max(a.l, c.l), iy = Math.min(a.b, c.b) - Math.max(a.t, c.t);
      if (ix < 3 || iy < Math.min(a.b - a.t, c.b - c.t) * 0.35) continue;
      // ce qu'on voit au milieu du chevauchement: l'un des deux (sinon, un panneau les cache tous les deux)
      const x = Math.max(a.l, c.l) + ix / 2, y = Math.max(a.t, c.t) + iy / 2;
      const top = document.elementFromPoint(x, y);
      if (!top || !(a.p.contains(top) || top.contains(a.p) || c.p.contains(top) || top.contains(c.p))) continue;
      const cle = id(a.p) + '/' + id(c.p);
      if (deja.has(cle)) continue;
      deja.add(cle);
      res.textes.push({ id: cle, a: nom(a.p), b: nom(c.p), ou: [Math.round(x), Math.round(y)] });
    }
  }

  // 5. un texte coupe net
  for (const p of cache.keys()){
    if (!cache.get(p)) continue;
    const s = cs(p);
    const r = p.getBoundingClientRect();
    if (r.bottom < 0 || r.top > H) continue;
    const coupeX = s.overflowX !== 'visible' && p.scrollWidth > p.clientWidth + 2 && s.textOverflow !== 'ellipsis' && s.whiteSpace !== 'normal';
    const clamp = s.webkitLineClamp && s.webkitLineClamp !== 'none';
    const coupeY = (s.overflowY === 'hidden' || s.overflowY === 'clip') && p.scrollHeight > p.clientHeight + 3 && !clamp && p.clientHeight > 0;
    if (coupeX || coupeY) res.coupes.push({ id: id(p), el: nom(p), sens: coupeX ? 'largeur' : 'hauteur',
      taille: (coupeX ? p.scrollWidth + '>' + p.clientWidth : p.scrollHeight + '>' + p.clientHeight) });
  }

  // 6. un texte rogne au bord de sa boite: une boite qui coupe ce qui depasse
  // (overflow, ou content-visibility qui contient le dessin) sans points de
  // suspension. Ce qui est tout entier dehors (une diapo voisine) est cache
  // expres; ce qui est a cheval sur le bord, non.
  const coupeur = (e) => {
    const s = cs(e);
    if (s.overflowX === 'auto' || s.overflowX === 'scroll') return 'defile';
    if (s.overflowX === 'hidden' || s.overflowX === 'clip') return 'coupe';
    if (/paint|strict|content/.test(s.contain) || s.contentVisibility === 'auto' || s.contentVisibility === 'hidden') return 'coupe';
    return null;
  };
  const rognesVus = new Set();
  for (const { p, r } of brutes){
    if (rognesVus.has(p)) continue;
    let suspend = false, boite = null;
    for (let e = p; e && e !== document.body; e = e.parentElement){
      if (cs(e).textOverflow === 'ellipsis') suspend = true;
      const c = coupeur(e);
      if (c === 'defile') break;
      if (c === 'coupe'){ boite = e; break; }
    }
    if (!boite || suspend) continue;
    const b = boite.getBoundingClientRect();
    const dehorsD = r.right > b.right + 1 && r.left < b.right - 1, dehorsG = r.left < b.left - 1 && r.right > b.left + 1;
    if (!dehorsD && !dehorsG) continue;
    rognesVus.add(p);
    res.rognes.push({ id: id(p), el: nom(p), boite: nom(boite), depasse: Math.round(dehorsD ? r.right - b.right : b.left - r.left) + ' px' });
  }

  // 7. un texte qui deborde d'une de ses boites sans etre coupe: il mord sur
  // la marge, sur le voisin ou sur le bord de l'ecran. On remonte jusqu'a la
  // premiere boite qui defile ou qui coupe (le constat 6 s'en charge).
  const depVus = new Set();
  for (const { p, r } of brutes){
    if (depVus.has(p) || rognesVus.has(p)) continue;
    for (let bx = p; bx && bx !== document.body; bx = bx.parentElement){
      const s = cs(bx);
      if (/^(inline|contents)$/.test(s.display)) continue;
      if (s.position === 'fixed' || s.position === 'absolute') break;
      if (s.overflowX !== 'visible') break;
      const b = bx.getBoundingClientRect();
      const g = b.left + parseFloat(s.borderLeftWidth) + parseFloat(s.paddingLeft);
      const d = b.right - parseFloat(s.borderRightWidth) - parseFloat(s.paddingRight);
      const trop = Math.max(r.right - d, g - r.left);
      if (trop <= 2) continue;
      depVus.add(p);
      res.depasse.push({ id: id(p), el: nom(p), boite: nom(bx), depasse: Math.round(trop) + ' px' });
      break;
    }
  }

  // 8. un panneau fixe a cheval sur le bord de l'ecran: il ne fait pas
  // defiler la page (le constat 1 ne le voit pas), on ne peut pas aller voir
  // ce qui depasse. Tout entier dehors, il est range expres.
  for (const el of [portee, ...portee.querySelectorAll('*')]){
    if (cs(el).position !== 'fixed' || invisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    if (r.right <= 0 || r.left >= W || r.bottom <= 0 || r.top >= H) continue;
    const trop = Math.max(-r.left, r.right - W, -r.top, r.bottom - H);
    if (trop > 1) res.horsEcran.push({ id: id(el), el: nom(el), depasse: Math.round(trop) + ' px',
      rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)] });
  }

  // 9. l'encoche et la barre d'accueil: rien a toucher ni a lire dessous.
  // Sur les cotes (paysage), pour tout; en haut et en bas, pour ce qui reste
  // fixe a l'ecran (ce qui defile ne fait qu'y passer).
  const E = opts.encoche;
  if (E){
    // fixe a l'ecran: un ancetre fixe, sans boite qui defile entre les deux
    // (un texte qui defile dans un lecteur ne fait que passer sous le bord)
    const fixeEcran = (el) => {
      for (let e = el; e && e !== document.body; e = e.parentElement){
        const s = cs(e);
        if (e !== el && /auto|scroll/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 1) return false;
        if (s.position === 'fixed') return true;
      }
      return false;
    };
    // une rangee qui defile de cote file sous le bord droit: c'est voulu
    const enRangee = (el) => { for (let e = el.parentElement; e && e !== document.body; e = e.parentElement){
      const s = cs(e); if (/auto|scroll/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1) return true; } return false; };
    const sous = (r, el) => {
      if (r.bottom <= 0 || r.top >= H || r.right <= 0 || r.left >= W) return '';
      if (E.left && r.left < E.left - 1) return 'gauche';
      if (E.right && r.right > W - E.right + 1 && !enRangee(el)) return 'droite';
      if (fixeEcran(el)){
        if (E.top && r.top < E.top - 1) return 'haut';
        if (E.bottom && r.bottom > H - E.bottom + 1) return 'bas';
      }
      return '';
    };
    const encVus = new Set();
    for (const el of portee.querySelectorAll(SEL)){
      if (el.disabled || invisible(el) || el.closest('[inert], [aria-hidden="true"]')) continue;
      const r = visibleRect(el);
      if (r.width < 2 || r.height < 2) continue;
      // dans une rangee qui defile de cote, seul ce qui est a son debut compte
      const ou = sous(r, el);
      if (ou && !encVus.has(el)){ encVus.add(el); res.encoche.push({ id: id(el), el: nom(el), cote: ou }); }
    }
    for (const { p, r } of brutes){
      if (encVus.has(p) || invisible(p)) continue;
      // le texte tel qu'on le voit: une ligne coupee par des points de
      // suspension ne s'etend pas au-dela de sa boite
      const c = cache.get(p);
      if (!c) continue;
      const vu = { left: Math.max(r.left, c.left), right: Math.min(r.right, c.right), top: Math.max(r.top, c.top), bottom: Math.min(r.bottom, c.bottom) };
      if (vu.right - vu.left < 2 || vu.bottom - vu.top < 2) continue;
      const ou = sous(vu, p);
      if (ou){ encVus.add(p); res.encoche.push({ id: id(p), el: nom(p), cote: ou }); }
    }
    // un panneau fixe qui defile: son bas ne doit pas finir sous la barre d'accueil
    if (E.bottom) for (const el of [portee, ...portee.querySelectorAll('*')]){
      const s = cs(el);
      if (s.position !== 'fixed' || !/auto|scroll/.test(s.overflowY) || invisible(el)) continue;
      const r = el.getBoundingClientRect();
      const sousBarre = r.bottom - (H - E.bottom);
      if (sousBarre > 1 && parseFloat(s.paddingBottom) < sousBarre - 1)
        res.encoche.push({ id: id(el), el: nom(el), cote: 'bas (panneau)' });
    }
  }
  return res;
}
"""

APPAREILS_TOUS = [
    ('fold-280', dict(viewport={'width': 280, 'height': 653}, device_scale_factor=3, is_mobile=True, has_touch=True)),
    ('se-320', 'iPhone SE'),
    ('android-360', dict(viewport={'width': 360, 'height': 740}, device_scale_factor=3, is_mobile=True, has_touch=True,
                         user_agent='Mozilla/5.0 (Linux; Android 14; SM-A146B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36')),
    ('iphone-390', 'iPhone 13'),
    ('pixel-412', dict(viewport={'width': 412, 'height': 839}, device_scale_factor=2.6, is_mobile=True, has_touch=True,
                       user_agent='Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36')),
    ('paysage-844', dict(viewport={'width': 844, 'height': 390}, device_scale_factor=3, is_mobile=True, has_touch=True,
                         user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')),
    ('paysage-640', dict(viewport={'width': 640, 'height': 360}, device_scale_factor=3, is_mobile=True, has_touch=True)),
    ('ipad-768', 'iPad Mini'),
    # l'appli posee sur l'ecran d'accueil d'un iPhone a encoche: la page passe
    # sous la barre d'etat (en haut) ou sous l'encoche (sur le cote en paysage)
    ('encoche-393', dict(viewport={'width': 393, 'height': 852}, device_scale_factor=3, is_mobile=True, has_touch=True,
                         user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
                         encoche={'top': 59, 'bottom': 34, 'left': 0, 'right': 0})),
    ('encoche-paysage', dict(viewport={'width': 852, 'height': 393}, device_scale_factor=3, is_mobile=True, has_touch=True,
                             user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
                             encoche={'top': 0, 'bottom': 21, 'left': 59, 'right': 59})),
]
choisis = option('appareils')
APPAREILS = [a for a in APPAREILS_TOUS if not choisis or a[0] in choisis.split(',')]

TOUS = {}          # (appareil, vue) -> constats
# tout est grave: un texte coupe net ou une cible de moins de 24 px aussi
GRAVES = ('debord', 'couverts', 'textes', 'rognes', 'depasse', 'horsEcran', 'encoche', 'coupes', 'cibles', 'champs')
ENCOCHE = [None]   # les zones de securite de l'appareil en cours
VUES = option('vues')
def cribler(pg, appareil, vue, portee=None, defiler=None, capture=True):
    """Descend la vue ecran par ecran; chaque element est juge la ou il est en entier visible."""
    if VUES and vue not in VUES.split(','):
        return
    if capture:
        pg.screenshot(path=os.path.join(CAPTURES, '%s-%s.png' % (appareil, vue)))
    vus, horiz, total = set(), set(), {k: {} for k in GRAVES}
    HAUTEUR = "(s) => { const e = s ? document.querySelector(s) : document.scrollingElement; return e ? e.scrollHeight - e.clientHeight : 0; }"
    # un pas plus court que la place libre moins la plus haute carte: sinon
    # une carte peut passer entre deux arrets sans jamais etre vue en entier
    pas = max(60, int(pg.viewport_size["height"] * 0.25))
    # la page grandit en descendant (content-visibility: une ligne dessinee
    # est plus haute que sa place reservee): la hauteur se relit a chaque arret
    y, positions = 0, []
    while len(positions) < 120:
        pg.evaluate("([s, y]) => { const e = s ? document.querySelector(s) : document.scrollingElement; if (e) e.scrollTop = y; }", [defiler, y])
        pg.wait_for_timeout(120)
        positions.append(y)
        if option('chaque-ecran'):
            pg.screenshot(path=os.path.join(CAPTURES, '%s-%s-%05d.png' % (appareil, vue, y)))
        r = pg.evaluate(AUDIT, {'portee': portee, 'encoche': ENCOCHE[0]})
        if 'erreur' in r:
            verifie('%s %s: %s' % (appareil, vue, r['erreur']), False)
            return
        vus.update(r['vus']); horiz.update(r['horiz'])
        for k in total:
            for c in r[k]:
                total[k].setdefault(str(c.get('id', json.dumps(c, ensure_ascii=False))), c)
        hauteur = max(0, pg.evaluate(HAUTEUR, defiler))
        if y >= hauteur:
            break
        y = min(y + pas, hauteur)
    pg.evaluate("(s) => { const e = s ? document.querySelector(s) : document.scrollingElement; if (e) e.scrollTop = 0; }", defiler)
    jamais = horiz - vus
    constats = {k: list(v.values()) for k, v in total.items()}
    if jamais and len(positions) > 0:
        noms = pg.evaluate("(ids) => { const out = []; for (const el of document.querySelectorAll('*')) if (ids.includes(el.__aid)) out.push(el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + [...el.classList].slice(0,2).join('.') + ' «' + (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 30) + '»'); return out; }", list(jamais))
        constats['inatteignables'] = noms
    TOUS[(appareil, vue)] = constats
    graves = sum(len(constats[k]) for k in GRAVES) + len(constats.get('inatteignables', []))
    print('  %-12s %-18s %s' % (appareil, vue, 'propre' if not any(constats.values()) else
          ', '.join('%s %d' % (k, len(v)) for k, v in constats.items() if v)))
    return constats

erreurs = []
def attendre(pg, cond, t=15000):
    pg.wait_for_function(cond, timeout=t)

def vue(pg, js):
    pg.evaluate(js)
    pg.wait_for_timeout(450)

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    for n_app, (appareil, desc) in enumerate(APPAREILS):
        reglages = dict(p.devices[desc]) if isinstance(desc, str) else dict(desc)
        reglages.pop('default_browser_type', None)
        encoche = reglages.pop('encoche', None)
        ENCOCHE[0] = encoche
        def page(ctx):
            pg = ctx.new_page()
            if encoche:          # Chrome sait simuler les zones de securite (env(safe-area-inset-*))
                ctx.new_cdp_session(pg).send('Emulation.setSafeAreaInsetsOverride', {'insets': encoche})
            return pg
        ctx = b.new_context(**reglages)
        ctx.add_init_script(INIT)
        pg = page(ctx)
        pg.on('pageerror', lambda e, a=appareil: erreurs.append(a + ': ' + str(e)))
        print('\n%s (%dx%d)' % (appareil, pg.viewport_size['width'], pg.viewport_size['height']))
        pg.goto(URL)
        attendre(pg, "() => typeof S !== 'undefined' && S.animes && S.animes.length >= 10", 30000)
        pg.wait_for_timeout(1200)
        cribler(pg, appareil, 'accueil')
        vue(pg, "() => { S.view = 'tout'; S.query = ''; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'tout')
        vue(pg, "() => { S.view = 'all'; S.query = ''; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'series')
        vue(pg, "() => { S.view = 'anime'; S.animeKey = 'serie-alpha'; S.seasonKey = null; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'fiche-alpha')
        vue(pg, "() => { S.view = 'anime'; S.animeKey = %s; S.seasonKey = null; render(); scrollTo(0, 0); }" % json.dumps(LONG))
        cribler(pg, appareil, 'fiche-longue')
        # la carte des notes: trois saisons de douze, une case par episode
        if pg.evaluate("() => !!document.querySelector('[data-vue-eps=\"carte\"]')"):
            vue(pg, "() => { document.querySelector('[data-vue-eps=\"carte\"]').click(); }")
            pg.evaluate("() => { const c = document.querySelector('.carte-notes'); if (c) c.scrollIntoView({block: 'start'}); }")
            cribler(pg, appareil, 'carte-notes')
            vue(pg, "() => { const b = document.querySelector('[data-vue-eps=\"liste\"]'); if (b) b.click(); scrollTo(0, 0); }")
        # le menu d'un episode (appui long), au bord droit de l'ecran
        vue(pg, "() => { const e = findEp(%s); ouvrirCtx(e, innerWidth - 4, innerHeight - 4); }" % json.dumps(LONG + '/saison1/' + LONG + '_1.mp4'))
        cribler(pg, appareil, 'menu-episode', portee='#ctxMenu')
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(200)
        vue(pg, "() => { S.view = 'anime'; S.animeKey = %s; S.seasonKey = null; render(); scrollTo(0, 0); }" % json.dumps(MOT))
        cribler(pg, appareil, 'fiche-mot')
        vue(pg, "() => { S.view = 'anime'; S.animeKey = 'manga-test'; S.seasonKey = null; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'fiche-manga')
        vue(pg, "() => { S.view = 'episode'; S.epRel = 'serie-alpha/saison1/serie-alpha_1.mp4'; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'episode')
        vue(pg, "() => { S.view = 'docs'; S.docKey = null; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'documents')
        vue(pg, "() => { S.view = 'bilan'; S.bilanAn = new Date().getFullYear(); render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'bilan')
        # la recherche: une faute, et une replique
        vue(pg, "() => { S.view = 'home'; render(); const q = $('#q'); q.value = 'chroniques interminabels'; q.dispatchEvent(new Event('input', {bubbles: true})); }")
        pg.wait_for_timeout(700)
        cribler(pg, appareil, 'recherche')
        vue(pg, "() => { const q = $('#q'); q.value = 'ton pere'; q.dispatchEvent(new Event('input', {bubbles: true})); }")
        pg.wait_for_timeout(1200)
        cribler(pg, appareil, 'recherche-repl')
        vue(pg, "() => { const q = $('#q'); q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); S.query = ''; S.view = 'home'; render(); }")
        # les panneaux
        vue(pg, "() => ouvrirReglages()")
        cribler(pg, appareil, 'parametres', portee='#reglagesPanel', defiler='#reglagesPanel')
        vue(pg, "() => fermerReglages()")
        if pg.evaluate("() => !$('#btnCompte').hidden"):
            vue(pg, "() => ouvrirCompte()")
            cribler(pg, appareil, 'compte', portee='#comptePanel', defiler='#comptePanel')
            vue(pg, "() => fermerCompte()")
        # le lecteur video, commandes visibles
        vue(pg, "() => openPlayer(findEp('serie-alpha/saison1/serie-alpha_1.mp4'))")
        attendre(pg, "() => typeof V !== 'undefined' && V.readyState >= 1")
        pg.wait_for_timeout(600)
        pg.evaluate("() => { V.pause(); const p = $('#player'); p.classList.add('ui'); p.dispatchEvent(new PointerEvent('pointermove', {bubbles: true})); }")
        pg.wait_for_timeout(300)
        cribler(pg, appareil, 'lecteur', portee='#player')
        if pg.evaluate("() => !$('#pSubs').hidden"):
            pg.evaluate("() => $('#pSubs').click()")
            pg.wait_for_timeout(300)
            cribler(pg, appareil, 'lecteur-soustitres', portee='#subMenu')
            pg.keyboard.press('Escape')
        vue(pg, "() => $('#pAideBtn').click()")
        cribler(pg, appareil, 'lecteur-aide', portee='#pAide', defiler='#pAide')
        vue(pg, "() => closePlayer()")
        # les scans: la page de lecture de l'oeuvre, puis un chapitre
        vue(pg, "() => { S.view = 'docs'; S.docKey = 'manga-test'; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'lectures-manga')
        carte = pg.locator('#view-docs [data-scan]').first
        verifie('%s: un chapitre a ouvrir' % appareil, carte.count() > 0)
        if carte.count():
            carte.click()
            attendre(pg, "() => !$('#scanview').hidden")
            pg.wait_for_timeout(900)
            pg.evaluate("() => { const s = $('#scanview'); s.classList.remove('hide-ui'); s.dispatchEvent(new PointerEvent('pointermove', {bubbles: true})); }")
            pg.wait_for_timeout(300)
            cribler(pg, appareil, 'scans', portee='#scanview')
            pg.keyboard.press('Escape')
            pg.wait_for_timeout(300)
        # le document
        vue(pg, "() => openDoc('serie-alpha/notes-de-lecture.md')")
        pg.wait_for_timeout(500)
        cribler(pg, appareil, 'document', portee='#reader', defiler='#reader .rbody')
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(300)
        # le fil d'edits
        vue(pg, "() => openEdits('serie-alpha')")
        pg.wait_for_timeout(900)
        cribler(pg, appareil, 'edits', portee='#edits')
        # les spoilers devoiles: un edit joue, ses commandes a l'ecran
        if pg.evaluate("() => !$('#edSpoil').classList.contains('on')"):
            pg.evaluate("() => $('#edSpoil').click()")
            pg.wait_for_timeout(1200)
            cribler(pg, appareil, 'edits-video', portee='#edits')
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(300)
        # le menu d'une tuile (appui long)
        vue(pg, "() => { S.view = 'all'; render(); scrollTo(0, 0); }")
        tuile = pg.locator(".gridview [data-anime='serie-alpha']").first
        if tuile.count():
            tuile.dispatch_event('contextmenu')
            pg.wait_for_timeout(300)
            cribler(pg, appareil, 'menu-tuile')
            pg.keyboard.press('Escape')
        # un message long
        pg.evaluate("() => { toastErreurJusque = 0; toast('Téléchargement interrompu : le partage ne répond plus, réessaie quand le réseau reviendra', 'bad'); }")
        pg.wait_for_timeout(300)
        cribler(pg, appareil, 'toast')
        ctx.close()

        # l'accueil sans bibliotheque (le lien ne repond pas)
        ctx = b.new_context(**reglages)
        pg = page(ctx)
        pg.goto('http://127.0.0.1:%d/' % (PORT + 1))
        pg.wait_for_timeout(2500)
        cribler(pg, appareil, 'sans-reseau')
        ctx.close()

        # un invite, arrive par le lien (Cloudflare signe ses requetes): sur un
        # telephone, c'est le cas de tous les jours
        ctx = b.new_context(**reglages, extra_http_headers={'Cf-Connecting-Ip': '198.51.100.%d' % (20 + n_app)})
        ctx.add_init_script(INIT)
        pg = page(ctx)
        pg.on('pageerror', lambda e, a=appareil: erreurs.append(a + ' (invite): ' + str(e)))
        pg.goto(URL)
        attendre(pg, "() => typeof S !== 'undefined' && S.animes && S.animes.length >= 10 && COMPTE.dispo", 30000)
        verifie('%s: vu comme un invite' % appareil, pg.evaluate("() => !!S.shared && !S.estHote"))
        pg.wait_for_timeout(800)
        cribler(pg, appareil, 'invite-accueil')
        vue(pg, "() => { S.view = 'anime'; S.animeKey = 'serie-alpha'; S.seasonKey = null; render(); scrollTo(0, 0); }")
        cribler(pg, appareil, 'invite-fiche')
        vue(pg, "() => ouvrirCompte('inscription')")
        cribler(pg, appareil, 'invite-compte', portee='#comptePanel', defiler='#comptePanel')
        vue(pg, "() => fermerCompte()")
        vue(pg, "() => inviterCompte()")
        pg.wait_for_timeout(900)
        cribler(pg, appareil, 'invite-toast')
        ctx.close()
    b.close()

srv.shutdown(); srv2.shutdown()
print()
compte = {}
for (appareil, v), c in TOUS.items():
    for k, l in c.items():
        compte[k] = compte.get(k, 0) + len(l)
json.dump({'%s|%s' % k: v for k, v in TOUS.items()}, open(os.path.join(CAPTURES, 'constats.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('constats:', compte, '->', os.path.join(CAPTURES, 'constats.json'))
for k in GRAVES + ('inatteignables',):
    verifie('aucun constat « %s »' % k, not compte.get(k), compte.get(k, 0))
verifie('aucune erreur de page', not erreurs, erreurs[:5])
if option('captures') is None:
    shutil.rmtree(T, ignore_errors=True)
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
