/* 10-vignettes.js
 *
 * Jaquettes et vignettes d'episodes.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ============================================== images & vignettes === */
const artUrls  = new Map();   // rel de l'image -> adresse (blob ou http)
const artEnCours = new Map(); // rel -> promesse de l'adresse: deux rendus rapproches n'en font qu'une
const artReady = new Set();   // rel des jaquettes deja decodees par le navigateur

/**
 * Balise d'une jaquette. Si l'image a deja ete affichee une fois, sa source part
 * dans le HTML avec la classe d'apparition: changer d'onglet ne laisse plus voir
 * les initiales du fond pendant la frame ou l'image se rebranche.
 */
/* Par le partage, une affiche se demande reduite (400 px pour une vignette,
   1280 pour une grande image de fond): le serveur en fait une copie legere.
   Certaines pesaient 5 Mo pour 168 px affiches. En local, l'original.
   Ensuite, celles qu'on voit passent a la copie qui suffit a leur taille a
   l'ecran (cibleAffiche): 800 px sur un telephone, l'originale sur un 4K. */
function urlAffiche(url, taille){
  if (!url || !taille || /^(blob|data|file):/.test(url) || !/^https?:$/.test(location.protocol)) return url;
  return url + (url.includes('?') ? '&' : '?') + 'mini=' + taille;
}
function artTag(a, grand){
  if (!a || !a.art) return '';
  const url = artUrls.get(a.art.rel);
  const ready = url && artReady.has(a.art.rel);
  const taille = grand ? 1280 : 400;
  const mini = urlAffiche(url, taille);
  // deja chargee mieux une fois (l'originale, ou la copie de 800): directement elle
  const src = meilleureChargee(url, mini, taille);
  // paresseuses: 134 affiches d'un coup pesaient 34 Mo au premier affichage sur telephone
  const x = cadrageOf(a.key);
  return '<img data-art="' + esc(a.key) + '" data-mini="' + taille + '" alt="" loading="lazy" decoding="async"' +
    (x != null ? ' style="--ax:' + x + '%"' : '') +
    (ready ? ' src="' + esc(src) + '" class="in" data-done="1"' + (src !== url ? ' data-pleine="' + esc(url) + '"' : '') : '') + '>';
}
/* D'abord la copie legere (le premier affichage arrive vite), puis la vraie
 * affiche — mais seulement pour celles qu'on voit vraiment (a l'ecran ou
 * juste a cote), deux a la fois, et seulement apres le premier chargement:
 * sinon on retombait sur les 34 Mo d'un coup. La vraie est chargee a part
 * avant d'etre posee, l'echange ne clignote pas. */
const affichesPleines = new Set();          // url deja chargees en mieux (originale ou copie de 800)
/** La meilleure copie deja chargee d'une affiche, a defaut la legere. */
function meilleureChargee(url, mini, taille){
  if (affichesPleines.has(url)) return url;
  const m800 = urlAffiche(url, 800);
  return taille < 800 && m800 !== url && affichesPleines.has(m800) ? m800 : mini;
}
/* La copie qu'il faut a une image telle qu'elle est affichee: sa largeur a
   l'ecran fois la densite de pixels (une jaquette rognee en largeur par
   object-fit en demande plus que sa boite). null: celle qu'elle a suffit. */
function cibleAffiche(img, pleine){
  const dpr = window.devicePixelRatio || 1;
  const r = img.naturalWidth && img.naturalHeight ? img.naturalWidth / img.naturalHeight : 0;
  const besoin = Math.max(img.clientWidth || 0, r ? (img.clientHeight || 0) * r : 0) * dpr;
  const m = String(img.currentSrc || img.src || '').match(/[?&]mini=(\d+)/);
  const actuelle = m ? +m[1] : Infinity;
  if (besoin <= actuelle * 1.15) return null;
  const m800 = urlAffiche(pleine, 800);
  if (besoin <= 800 * 1.15 && m800 !== pleine && actuelle < 800) return m800;
  return pleine;
}
const fileAffiches = [];
let affichesEnCours = 0, affichesPretes = false;
const veilleAffiches = ('IntersectionObserver' in window) ? new IntersectionObserver((entrees) => {
  for (const en of entrees){
    if (!en.isIntersecting) continue;
    veilleAffiches.unobserve(en.target);
    en.target.dataset.veille = '2';           // vue: lacherVue n'y touche plus
    fileAffiches.push(en.target);
  }
  pomperAffiches();
}, { rootMargin: '300px' }) : null;
function pomperAffiches(){
  if (!affichesPretes) return;
  while (affichesEnCours < 2 && fileAffiches.length){
    const img = fileAffiches.shift(), pleine = img.dataset.pleine;
    if (!pleine || !img.isConnected) continue;
    const cible = cibleAffiche(img, pleine);
    if (!cible || img.src === cible) continue;
    affichesEnCours++;
    const pre = new Image();
    const fin = () => { affichesEnCours--; pomperAffiches(); };
    pre.onload = () => { affichesPleines.add(cible); if (img.isConnected) img.src = cible; fin(); };
    pre.onerror = fin;
    pre.src = cible;
  }
}
function veillerAffiche(img){
  if (!img.dataset.pleine || img.dataset.veille || !veilleAffiches) return;
  img.dataset.veille = '1';
  veilleAffiches.observe(img);
}
function paintArt(img, rel, url){
  img.addEventListener('load',  () => { artReady.add(rel); img.classList.add('in'); }, { once:true });
  img.addEventListener('error', () => { artReady.delete(rel); artUrls.delete(rel); }, { once:true });
  img.src = url;
}

/* `root`: seulement ce morceau de la page (l'ecran Annoter repeint sa colonne
   a chaque choix: repasser sur toute la page dessous coutait cher). */
async function hydrate(root){
  root = root || document;
  // jaquettes
  for (const img of $$('img[data-art]', root)){
    if (img.dataset.done) continue;
    img.dataset.done = '1';
    const a = S.byKey.get(img.dataset.art);
    if (!a || !a.art) continue;
    let url = artUrls.get(a.art.rel);
    if (!url){
      let p = artEnCours.get(a.art.rel);
      if (!p){
        p = srcOf(a.art).then(s => (s ? s.url : null), () => null);
        artEnCours.set(a.art.rel, p);
      }
      url = await p;
      artEnCours.delete(a.art.rel);
      if (!url) continue;
      artUrls.set(a.art.rel, url);
    }
    const taille = +img.dataset.mini || 0;
    const mini = urlAffiche(url, taille);
    const src = meilleureChargee(url, mini, taille);
    if (src !== url) img.dataset.pleine = url;
    paintArt(img, a.art.rel, src);
  }
  // la vraie affiche, plus tard, pour celles qu'on voit
  $$('img[data-pleine]', root).forEach(veillerAffiche);
  if (!affichesPretes && !hydrate.premier){
    hydrate.premier = true;
    setTimeout(() => { affichesPretes = true; pomperAffiches(); }, 2500);
  }
  // vignettes d'épisodes (paresseux)
  thumbObserver && $$('[data-thumb]', root).forEach(el => { if (!el.dataset.obs){ el.dataset.obs = '1'; thumbObserver.observe(el); } });
  hydrateCovers(root);              // couvertures de chapitres, y compris dans « Reprendre »
}
/* Avant de remplacer une vue, ce qu'elle faisait surveiller est lache: une
   vignette ne quittait l'observateur qu'en apparaissant a l'ecran, et les
   lignes jamais atteintes (le bas d'une longue saison) restaient gardees en
   memoire une fois sorties de la page — des milliers apres une soiree de
   fiches. Ce qui reste dans la page est resurveille par hydrate(). */
function lacherVue(root){
  if (!root) return;
  for (const el of root.querySelectorAll('[data-obs="1"]')){
    if (thumbObserver) thumbObserver.unobserve(el);
    if (typeof coverObs !== 'undefined' && coverObs) coverObs.unobserve(el);
    delete el.dataset.obs;
  }
  if (veilleAffiches) for (const el of root.querySelectorAll('[data-veille="1"]')){
    veilleAffiches.unobserve(el);
    delete el.dataset.veille;
  }
}

const thumbQueue = [];
let thumbBusy = 0;
const thumbObserver = ('IntersectionObserver' in window) ? new IntersectionObserver((entries, obs) => {
  for (const en of entries){
    if (!en.isIntersecting) continue;
    obs.unobserve(en.target);
    en.target.dataset.obs = '2';              // servie: lacherVue n'y touche plus
    queueThumb(en.target);
  }
}, { rootMargin:'250px' }) : null;

/* Les vignettes vivent dans IndexedDB, plus dans localStorage: 1 300
   episodes en JPEG faisaient bien plus que ses 5 Mo, et chaque debordement
   effacait la moitie des vignettes — et risquait d'emporter une
   progression avec. La memoire de la page garde celles deja lues, pour
   repeindre une liste sans attendre la base. Base indisponible (navigation
   privee): elles restent le temps de la page. */
const vignettes = new Map();
function vignetteConnue(rel){
  return vignettes.get(rel) || store.get('th.' + rel, null);    // l'ancien rangement, le temps qu'il se vide
}
async function lireVignette(rel){
  const m = vignettes.get(rel);
  if (m) return m;
  let url = null;
  try { url = await idb.get('th.' + rel); } catch(e){}
  if (!url){
    url = store.get('th.' + rel, null);
    if (url) garderVignette(rel, url);           // migre a la premiere lecture
  }
  if (typeof url === 'string') vignettes.set(rel, url);
  return typeof url === 'string' ? url : null;
}
function garderVignette(rel, url){
  vignettes.set(rel, url);
  idb.set('th.' + rel, url).then(() => store.del('th.' + rel), () => {});
}
/* Ce qui reste de l'ancien rangement part dans la base, par petits
   paquets, quand la page n'a rien d'autre a faire: la place se libere pour
   ce qui compte vraiment dans localStorage. */
function viderAnciennesVignettes(){
  const cles = store.keys().filter(k => k.startsWith('th.')).slice(0, 40);
  if (!cles.length) return;
  Promise.all(cles.map(k => {
    const url = store.get(k, null);
    return typeof url === 'string'
      ? idb.set(k, url).then(() => store.del(k))
      : Promise.resolve(store.del(k));
  })).then(() => plusTard(viderAnciennesVignettes), () => {});
}
function plusTard(fn){
  if ('requestIdleCallback' in window) requestIdleCallback(fn, { timeout: 5000 });
  else setTimeout(fn, 400);
}
setTimeout(() => plusTard(viderAnciennesVignettes), 6000);

/* Par un lien, le serveur fait la vignette lui-meme (une image a 22 %, ~15 Ko,
   gardee un jour par le navigateur): le telephone ne lit plus des Mo de video
   par le tunnel pour chaque episode. Un serveur qui ne sait pas (pas de
   ffmpeg, ancienne version) repond 404: apres deux refus, on revient a la
   facon d'avant pour toute la session. */
let vignettesServeur = 0;                        // refus du serveur; 2 = on n'essaie plus
function vignetteDuServeur(ep){
  if (!S.shared || vignettesServeur >= 2 || !ep.ref || ep.ref.kind !== 'url') return null;
  return ep.ref.url + (ep.ref.url.includes('?') ? '&' : '?') + 'vignette=1';
}
function queueThumb(el){
  const rel = el.dataset.thumb;
  const m = vignettes.get(rel);
  if (m) return paintThumb(el, m);
  const ep = findEp(rel);
  const serveur = ep && vignetteDuServeur(ep);
  if (serveur){
    return paintThumb(el, serveur, () => {
      vignettesServeur++;
      if (ep.play === 'native'){ thumbQueue.push({ el, ep }); pumpThumbs(); }
    });
  }
  lireVignette(rel).then(url => {
    if (url) return paintThumb(el, url);
    if (!ep || ep.play !== 'native') return;       // on ne sait pas décoder un .ts hors lecteur
    thumbQueue.push({ el, ep });
    pumpThumbs();
  });
}
function paintThumb(el, url, rate){
  if (el.querySelector('img[data-thumbimg]')) return;
  const img = document.createElement('img');
  img.dataset.thumbimg = '1';
  img.alt = '';
  img.addEventListener('load', () => { img.classList.add('in'); if (rate) vignettesServeur = 0; }, { once:true });
  if (rate) img.addEventListener('error', () => { img.remove(); rate(); }, { once:true });
  img.src = url;
  el.insertBefore(img, el.firstChild);
}
/* Un autre dossier: les images de l'ancien ne doivent pas s'afficher sur une
   serie du meme nom, et leurs adresses blob: sont rendues. */
function oublierImages(){
  for (const url of artUrls.values()) if (/^blob:/.test(url)) URL.revokeObjectURL(url);
  artUrls.clear(); artReady.clear(); vignettes.clear();
  thumbQueue.length = 0;
}
/* Les vignettes des episodes qui ne sont plus la bibliotheque, retirees de la
   base une fois par session, au calme. */
function purgerVignettes(){
  if (purgerVignettes.fait || !S.animes.length) return;
  purgerVignettes.fait = true;
  plusTard(async () => {
    try {
      const db = await idb.open();
      const tx = db.transaction('kv', 'readwrite');
      const req = tx.objectStore('kv').openCursor();
      req.onsuccess = () => {
        const c = req.result;
        if (!c) return;
        const k = String(c.key);
        if (k.startsWith('th.') && !S.epParRel.has(k.slice(3))) c.delete();
        c.continue();
      };
    } catch(e){}
  });
}
function pumpThumbs(){
  while (thumbBusy < 2 && thumbQueue.length){
    const job = thumbQueue.shift();
    if (!job.el.isConnected) continue;        // un ecran quitte: plus personne pour la voir
    thumbBusy++;
    makeThumb(job.ep).then(url => {
      if (url){ garderVignette(job.ep.rel, url); paintThumb(job.el, url); }
    }).catch(()=>{}).finally(() => { thumbBusy--; pumpThumbs(); });
  }
}
/* srcOf est attendu hors de la promesse: un echec dans un executeur async
   laissait la promesse en suspens pour toujours, thumbBusy ne redescendait
   jamais, et deux echecs gelaient toute la file. */
async function makeThumb(ep){
  let src = null;
  try { src = await srcOf(ep); } catch(e){ return null; }
  if (!src) return null;
  return new Promise((resolve) => {
    const url = src.url;
    const v = document.createElement('video');
    let done = false;
    const finish = (val) => { if (done) return; done = true; if (src.revoke) src.revoke(); v.removeAttribute('src'); v.load(); resolve(val); };
    const timer = setTimeout(() => finish(null), 12000);
    v.muted = true; v.preload = 'metadata'; v.playsInline = true;
    v.addEventListener('loadedmetadata', () => {
      const t = Math.min(Math.max(v.duration * 0.22, 8), Math.max(v.duration - 2, 1));
      const onSeek = () => {
        try {
          const c = document.createElement('canvas');
          const w = 320, h = Math.round(w * (v.videoHeight || 9) / (v.videoWidth || 16));
          c.width = w; c.height = h;
          c.getContext('2d').drawImage(v, 0, 0, w, h);
          clearTimeout(timer);
          finish(c.toDataURL('image/jpeg', 0.62));
        } catch(e){ clearTimeout(timer); finish(null); }
      };
      v.addEventListener('seeked', onSeek, { once:true });
      try { v.currentTime = t; } catch(e){ clearTimeout(timer); finish(null); }
    }, { once:true });
    v.addEventListener('error', () => { clearTimeout(timer); finish(null); }, { once:true });
    v.src = url;
  });
}
