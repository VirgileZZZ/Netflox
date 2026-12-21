/* 18-retour.js
 *
 * Le bouton retour — celui du navigateur, et surtout celui du telephone.
 * Sans lui, il quittait le site: on ouvrait un episode, on faisait retour,
 * et l'on se retrouvait hors de Netflox.
 *
 * L'historique suit une profondeur, calculee a chaque changement: 0 a
 * l'accueil, 1 sur une fiche (ou une liste, une recherche), +1 quand un ecran
 * est ouvert par-dessus (lecteur, fil d'edits, scans, document). Quand elle
 * monte, on pose une marque; quand elle descend — par la croix, Echap, la fin
 * de la serie, peu importe — on recule d'autant. Les premieres versions
 * enveloppaient les fonctions d'ouverture: les croix appelaient les
 * originales et laissaient des marques orphelines (jusqu'a onze retours pour
 * sortir). Ici rien ne s'empile: l'historique colle a ce qui est ouvert.
 *
 * Charge par index.html apres 05 et 07 (il enveloppe render et afterScan), et
 * avant tout code qui appellerait render pendant son propre chargement.
 */
"use strict";
/* ===================================================== retour ===== */
const CALQUES = ['#player', '#edits', '#scanview', '#reader', '#annoter'];
function unCalqueOuvert(){ return CALQUES.some(s => { const el = $(s); return el && !el.hidden; }); }
/* Une fiche ouverte depuis une liste ou une recherche est un cran plus bas
   que la liste: retour y ramene (avec sa position), pas a l'accueil. */
function profondeurVoulue(){
  const vue = (S.view !== 'home' || S.query) && S.animes.length ? 1 : 0;
  return vue + (vue && S.origine ? 1 : 0) + (unCalqueOuvert() ? 1 : 0);
}
function estFiche(){
  return !S.query && (S.view === 'anime' || S.view === 'episode' || (S.view === 'docs' && !!S.docKey));
}
function profondeur(){ return (history.state && history.state.netflox) || 0; }

/* ------------------------------------------------------ l'adresse -----
 * L'adresse dit ou l'on est, apres le # — le seul morceau qu'on peut changer
 * aussi en ouvrant index.html directement (file://), et que le serveur ne
 * voit jamais:
 *   #/mushoku-tensei                  la fiche
 *   #/mushoku-tensei/saison1/3        l'episode, dans le lecteur
 *   #/mushoku-tensei/saison1/3/infos  la page de l'episode
 *   #/edits  #/edits/mushoku-tensei  #/edits/mushoku-tensei/saison1/3
 *   #/series  #/tout  #/lectures  #/lectures/la-serie  #/recherche/texte
 *   #/annoter  #/annoter/la-serie     annoter les edits (l'hote seul)
 * Collee dans un autre onglet, ou apres F5, elle rouvre le meme endroit. */
function slugDe(t){
  return String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}
let slugsDe = null, slugsPour = null;      // recalcules quand la bibliotheque change
// les mots des adresses de la page: une serie qui s'appellerait ainsi prend un suffixe
const SLUGS_RESERVES = new Set(['edits', 'recherche', 'annoter', 'series', 'tout', 'lectures']);
function slugs(){
  if (slugsPour !== S.animes){
    slugsPour = S.animes;
    slugsDe = new Map();
    const pris = new Map();
    for (const a of S.animes){ const s = slugDe(a.title); pris.set(s, (pris.get(s) || 0) + 1); }
    // deux series au meme titre: chacune garde le nom de son dossier
    for (const a of S.animes){
      const s = slugDe(a.title);
      let sl = s && pris.get(s) === 1 ? s : slugDe(a.key) || encodeURIComponent(a.key);
      if (SLUGS_RESERVES.has(sl)) sl += '-serie';
      slugsDe.set(a.key, sl);
    }
  }
  return slugsDe;
}
function serieDuSlug(s){
  if (!s) return null;
  for (const [key, sl] of slugs()) if (sl === s) return S.byKey.get(key);
  return S.byKey.get(s) || S.animes.find(a => slugDe(a.key) === s) || null;
}
function numeroDans(e, a){
  if (e.ep != null) return String(e.ep);
  const sa = a.seasons.get(e.seasonKey);
  return String(sa ? sa.eps.indexOf(e) + 1 : e.idx + 1);
}
function routeEpisode(e){
  const a = e && S.byKey.get(e.anime);
  if (!a) return '';
  return '#/' + slugs().get(a.key) + '/' + (slugDe(e.seasonKey) || 'episodes') + '/' + numeroDans(e, a);
}
function episodeDe(a, saison, num){
  if (!a) return null;
  return a.episodes.find(e => (slugDe(e.seasonKey) || 'episodes') === saison && numeroDans(e, a) === num) || null;
}

function routeActuelle(){
  if (!$('#annoter').hidden && typeof ANN !== 'undefined')
    return '#/annoter' + (ANN.serie && S.byKey.get(ANN.serie.key) ? '/' + slugs().get(ANN.serie.key) : '');
  if (!$('#player').hidden && S.current) return routeEpisode(S.current);
  if (!$('#edits').hidden && typeof edCtx !== 'undefined' && edCtx){
    if (edCtx.epRel) return '#/edits' + routeEpisode(findEp(edCtx.epRel)).slice(1);
    if (edCtx.serie && S.byKey.get(edCtx.serie)) return '#/edits/' + slugs().get(edCtx.serie);
    return '#/edits';
  }
  if (!S.animes.length) return '';
  // la recherche garde ses « / »: chaque morceau est encode a part
  if (S.query) return '#/recherche/' + S.query.split('/').map(encodeURIComponent).join('/');
  switch (S.view){
    case 'home':  return '';
    case 'anime': return S.byKey.get(S.animeKey) ? '#/' + slugs().get(S.animeKey) : '';
    case 'docs':  return '#/lectures' + (S.docKey && S.byKey.get(S.docKey) ? '/' + slugs().get(S.docKey) : '');
    case 'episode': { const r = routeEpisode(findEp(S.epRel)); return r ? r + '/infos' : ''; }
    case 'all':   return '#/series';
    case 'bilan': return '#/bilan' + (S.bilanAn ? '/' + S.bilanAn : '');
    default:      return '#/' + encodeURIComponent(S.view);
  }
}
function adresse(route){ return location.pathname + location.search + route; }

/** Rouvre l'endroit qu'une adresse designe. Faux si elle ne mene nulle part. */
function appliquerRoute(hash){
  let p, brut;
  try {
    brut = String(hash || '').replace(/^#\/?/, '').split('/');
    p = brut.map(decodeURIComponent).filter(Boolean);
  } catch(e){ return false; }
  const vue = (v, extra) => {
    S.query = ''; $('#q').value = '';
    S.view = v; Object.assign(S, extra || {});
    render(); scrollTo(0, 0);
  };
  if (!p.length){ vue('home'); return true; }
  const [t, s, n, quoi] = p;
  if (t === 'edits'){
    const a = serieDuSlug(s);
    if (a && n){ const e = episodeDe(a, n, quoi); if (e){ vue('anime', { animeKey: a.key, seasonKey: null }); openEditsEpisode(e.rel); return true; } }
    if (a){ vue('anime', { animeKey: a.key, seasonKey: null }); openEdits(a.key); return true; }
    // une serie qui n'existe plus (renommee, retiree): on le dit, plutot que
    // d'ouvrir sans un mot le fil de toute la bibliotheque
    if (s) toast('Cette série n’est plus dans la bibliothèque : voici tous les edits');
    vue('home'); openEditsTous(); return true;
  }
  if (t === 'recherche'){
    vue('home'); S.query = brut.slice(1).map(decodeURIComponent).join('/'); $('#q').value = S.query; render(); return true;
  }
  if (t === 'annoter'){
    const a = serieDuSlug(s);
    vue('home');
    // sur un lien de partage, le serveur dit un peu apres si l'on est l'hote
    quandHoteConnu(() => { if (peutReperer()) ouvrirAnnoter(a ? a.key : null); });
    return true;
  }
  if (t === 'series'){ vue('all'); return true; }
  if (t === 'bilan'){ vue('bilan', { bilanAn: /^\d{4}$/.test(s || '') ? +s : 0 }); return true; }
  if (t === 'tout'){ vue('tout'); return true; }
  if (t === 'lectures'){ const a = serieDuSlug(s); vue('docs', { docKey: a ? a.key : null }); return true; }
  const a = serieDuSlug(t);
  if (!a) return false;
  const e = s && n ? episodeDe(a, s, n) : null;
  if (e && quoi === 'infos'){ vue('episode', { epRel: e.rel }); return true; }
  vue('anime', { animeKey: a.key, seasonKey: null });
  if (e) openPlayer(e);
  return true;
}

let reculEnCours = false;                  // nous avons recule: le popstate qui vient est le notre
let retourEnCours = false;                 // l'utilisateur a recule: on ferme, sans resynchroniser
let routeAttente = location.hash;          // l'adresse d'arrivee, appliquee une fois la bibliotheque lue
let routePrete = false;
// F5 sur une adresse profonde: l'entree rechargee garde sa profondeur. La
// ramener a 0 laissait dessous l'ancien accueil: deux retours pour un.
const profondeurArrivee = (history.state && +history.state.netflox) || 0;
function synchroniser(){
  if (reculEnCours || retourEnCours || !routePrete) return;
  const v = profondeurVoulue(), c = profondeur(), url = adresse(routeActuelle());
  try {
    if (v > c){ for (let d = c + 1; d <= v; d++) history.pushState({ netflox: d }, '', url); }
    else if (v < c){ reculEnCours = true; history.go(v - c); }
    else if (location.pathname + location.search + location.hash !== url || !history.state){
      history.replaceState({ netflox: c }, '', url);   // une fiche a l'autre: meme profondeur, autre adresse
    }
  } catch(e){ reculEnCours = false; }
}
/* La premiere lecture de la bibliotheque: l'entree d'arrivee devient
   l'accueil, puis l'adresse demandee s'ouvre par-dessus — retour ramene a
   l'accueil, pas hors du site. */
const _afterScan = window.afterScan;
window.afterScan = function(...args){
  const premiere = !routePrete;
  if (premiere) retourEnCours = true;
  let r;
  try { r = _afterScan.apply(this, args); }
  finally { if (premiere) retourEnCours = false; }
  // une premiere lecture vide (dossier pas encore choisi) ne consomme pas
  // l'adresse d'arrivee: elle s'ouvrira a la lecture qui trouve la bibliotheque
  if (premiere && S.animes.length){
    routePrete = true;
    try {
      if (profondeurArrivee && routeAttente) history.replaceState({ netflox: profondeurArrivee }, '');
      else history.replaceState({ netflox: 0 }, '', adresse(''));
    } catch(e){}
    if (!(routeAttente && appliquerRoute(routeAttente))) synchroniser();
  }
  return r;
};

const veilleCalques = new MutationObserver(() => synchroniser());
CALQUES.forEach(s => { const el = $(s); if (el) veilleCalques.observe(el, { attributes: true, attributeFilter: ['hidden'] }); });
const _render = window.render;
let vueAvant = null;                       // la vue du rendu precedent: d'ou vient une fiche
window.render = function(...args){
  const y = scrollY;                       // encore celle de la liste qu'on quitte
  if (!estFiche()) S.origine = null;
  else if (!S.origine && vueAvant && !vueAvant.fiche && (vueAvant.query || vueAvant.view !== 'home'))
    S.origine = { view: vueAvant.view, query: vueAvant.query, y };
  const r = _render.apply(this, args);
  vueAvant = { view: S.view, query: S.query, fiche: estFiche() };
  synchroniser();
  return r;
};

addEventListener('popstate', () => {
  // une adresse tapee ou collee dans la barre: une entree sans marque
  if (!history.state && !reculEnCours){
    if (!routePrete){ routeAttente = location.hash; return; }
    retourEnCours = true;
    try {
      if (!$('#player').hidden) closePlayer();
      if (!$('#edits').hidden) closeEdits();
      if (!$('#scanview').hidden) closeScan();
      if (!$('#reader').hidden) closeReader();
      if (!$('#annoter').hidden) fermerAnnoter();
      if (!appliquerRoute(location.hash)) appliquerRoute('');
    } finally {
      setTimeout(() => {
        retourEnCours = false;
        try { history.replaceState({ netflox: profondeurVoulue() }, '', adresse(routeActuelle())); } catch(e){}
      }, 0);
    }
    return;
  }
  if (reculEnCours){
    // fin de notre propre recul: entre-temps, un ecran a pu se rouvrir
    reculEnCours = false;
    synchroniser();
    return;
  }
  // une entree plus profonde que ce qui est ouvert: c'est le bouton Suivant.
  // Avant, il etait traite comme un retour: tout se fermait, jusqu'a l'accueil.
  if (+history.state.netflox > profondeurVoulue()){
    retourEnCours = true;
    try { appliquerRoute(location.hash); }
    finally { setTimeout(() => { retourEnCours = false; synchroniser(); }, 0); }
    return;
  }
  retourEnCours = true;
  try {
    // du plus haut au plus bas: un menu, un panneau, un ecran, puis la vue
    if (typeof CTX !== 'undefined' && !CTX.hidden) fermerCtx();
    else if (['#comptePanel', '#reglagesPanel'].some(id => { const p = $(id); return p && !p.hidden && (p.hidden = true); })){}
    else if (!$('#annoter').hidden) fermerAnnoter();
    else if (!$('#player').hidden) closePlayer();
    else if (!$('#edits').hidden) closeEdits();
    else if (!$('#scanview').hidden) closeScan();
    else if (!$('#reader').hidden) closeReader();
    else if (S.origine && estFiche()){
      // la liste ou la recherche d'ou venait la fiche, a sa position
      const o = S.origine;
      S.origine = null;
      S.view = o.view; S.query = o.query || ''; const q = $('#q'); if (q) q.value = S.query;
      if (o.fil){
        // ouverte depuis le fil d'edits: la vue d'avant, et le fil rendu a sa place
        S.animeKey = o.animeKey; S.epRel = o.epRel; S.seasonKey = o.seasonKey; S.docKey = o.docKey;
      }
      _render(); scrollTo(0, o.y || 0);
      vueAvant = { view: S.view, query: S.query, fiche: estFiche() };
      if (o.fil) edRestaurer();               // plus de 30 minutes: on reste sur la vue
    }
    else if (S.view !== 'home' || S.query){
      S.view = 'home'; S.query = ''; const q = $('#q'); if (q) q.value = '';
      _render(); scrollTo(0, 0);
      vueAvant = { view: 'home', query: '', fiche: false };
    }
  } finally {
    // les observateurs passent apres ce gestionnaire: on les laisse passer, puis on recale
    setTimeout(() => { retourEnCours = false; synchroniser(); }, 0);
  }
});
