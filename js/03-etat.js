/* 03-etat.js
 *
 * L'etat de l'application et tout ce qui se range dans le navigateur:
 * progression, notes, categories, favoris, renommages, messages.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";

/* ------------------------------------------------------------ état -- */
const $  = (s, r) => (r||document).querySelector(s);
const $$ = (s, r) => [...(r||document).querySelectorAll(s)];

/** Dossiers cherchés tout seuls à côté de la page, dans l'ordre. */
const AUTO_DIRS = ['videos/', 'video/', './'];

const S = {
  animes: [], byKey: new Map(),
  epParRel: new Map(),   // chemin -> episode, refaite a chaque scan (findEp)
  loading: false,        // pendant la relecture des fiches: rien n'est ecrit
  pendingFiles: null,    // fichiers a batir ('input', 'http')
  freshSet: null,        // episodes arrives depuis moins d'une semaine
  epRel: null,
  mode: null,            // 'fs' (File System Access) | 'input' | 'http'
  dirHandle: null,
  seriesDirs: new Map(),   // nom de dossier de serie -> handle, pour ecrire dedans
  canWrite: false,
  shared: false,           // vrai sur une bibliotheque partagee: lecture seule
  host: { cats:{}, intro:{}, outro:{}, notes:{}, epNotes:{},
           imdb:{}, epImdb:{}, descs:{}, titres:{}, spoils:{} },  // ce que l'hote a range, tel quel
  invites: {},             // « s:cle » / « e:chemin » -> { invite: note }, les votes des invites
  peutNoter: false,        // partage: le serveur accepte les notes (repond a /__moi)
  estHote: false,          // partage: c'est la machine de l'hote qui regarde
  monVote: null,           // partage: l'empreinte publiee de son identifiant de vote

  rootName: '',
  view: 'home',
  animeKey: null,
  seasonKey: null,
  docKey: null,          // série affichée sur la page documents (null = index)
  current: null,         // épisode en lecture
  queue: [],             // épisodes de la série en cours
  query: '',
  filter: { sort:'note', docSort:'note' },   // la note d'abord: l'alphabet ne dit rien
  tsReady: null,         // null = pas testé, true/false = mpegts.js dispo
  tsPlayer: null,
  srcUrl: null,          // source en cours de lecture (blob: ou http:)
  srcRevoke: null,       // à appeler pour libérer srcUrl (null si ce n'est pas un blob)
  replier: null,         // adresse de repli si l'URL directe est refusée (voir urlDirecte)
  switching: false       // vrai pendant un changement d'épisode
};

/* ------------------------------------------------------- stockage --- */
const store = (() => {
  let mem = {};
  let ok = true, plein = false;
  try { localStorage.setItem('ad2.t','1'); localStorage.removeItem('ad2.t'); }
  catch(e){ ok = false; }
  // navigation privee, stockage bloque: tout marche, mais rien ne sera garde — on le dit
  if (!ok) setTimeout(() => toast('Ce navigateur ne garde rien (navigation privée ?) : ta progression sera perdue en fermant la page', 'bad'), 2000);

  return {
    get(k, d){
      try { const v = ok ? localStorage.getItem('ad2.'+k) : mem[k];
            return v == null ? d : JSON.parse(v); }
      catch(e){ return d; }
    },
    /* Plein: on libere les vieilles vignettes encore la et on reessaie. Si
       ca coince toujours, on le dit une fois — perdre une progression en
       silence est pire qu'un message. */
    set(k, v){
      if (k === 'spoils') spoilTour = false;      // la table vient de changer: spoilMap la relira
      const s = JSON.stringify(v);
      try { if (ok) localStorage.setItem('ad2.'+k, s); else mem[k] = s; }
      catch(e){
        trimThumbs();
        try { if (ok) localStorage.setItem('ad2.'+k, s); }
        catch(e2){
          console.warn('Stockage plein, non gardé :', k);
          if (!plein){ plein = true; setTimeout(() => toast('Le stockage du navigateur est plein : ta progression n\'est plus gardée sur cet appareil', 'bad'), 0); }
        }
      }
    },
    del(k){ try { if (ok) localStorage.removeItem('ad2.'+k); else delete mem[k]; } catch(e){} },
    keys(){ try { return ok ? Object.keys(localStorage).filter(k=>k.startsWith('ad2.')).map(k=>k.slice(4)) : Object.keys(mem); } catch(e){ return []; } }
  };
})();
/* Stockage plein: ce qui se refait tout seul part d'abord — les vignettes de
   l'ancien rangement (desormais dans IndexedDB, voir 10-vignettes.js) et les
   apercus de la barre du lecteur. */
function trimThumbs(){
  store.keys().filter(k => k.startsWith('th.') || k.startsWith('pk.')).forEach(k => store.del(k));
}
const progressKey = (ep) => 'pg.' + ep.rel;
/* Une position abimee (un nombre, un objet sans duree) ne se propage plus
   dans « Reprendre » ni dans les gouts: rien, ou « vu » si elle le dit. */
/* Le temps d'un rendu, chaque position n'est lue qu'une fois: l'accueil en
   relisait des dizaines de milliers (localStorage + JSON.parse a chaque fois). */
let progRendu = null;
function getProgress(ep){
  if (progRendu){
    if (progRendu.has(ep.rel)) return progRendu.get(ep.rel);
    const v = lireProgress(ep);
    progRendu.set(ep.rel, v);
    return v;
  }
  return lireProgress(ep);
}
function lireProgress(ep){
  const p = store.get(progressKey(ep), null);
  if (!p || typeof p !== 'object' || Array.isArray(p)) return null;
  if (!isFinite(p.t) || !isFinite(p.d) || !(p.d > 0) || typeof p.t !== 'number')
    return p.done === true ? { t: 1, d: 1, done: true, at: isFinite(p.at) ? +p.at : 0 } : null;
  return p;
}
/* Vu a 90 %: ce qui reste, c'est surtout le generique. La position, elle,
   reste ou l'on s'est arrete — un episode vu a 90 % se rouvre a 90 %, pas au
   debut. Et un episode vu le reste: le revoir depuis le debut ne l'efface
   plus (avant, quelques secondes suffisaient a le remettre « en cours », et
   ses edits se recachaient). Seul « Marquer comme non vu » le retire. */
const SEUIL_VU = 0.90;
/* `opts.vu`: la fin a vraiment ete jouee (le lecteur compte les secondes lues
   au-dela de 90 %), ou l'episode a ete fini expres. Sans lui, etre au-dela
   de 90 % ne suffit plus: un saut pour voir la duree du generique marquait
   l'episode vu pour toujours. Une fois vu, il le reste (revisionnages). */
function setProgress(ep, t, d, opts){
  if (!d || !isFinite(d)) return;
  const avant = getProgress(ep);
  const merite = opts ? !!opts.vu : true;
  const done = (t / d >= SEUIL_VU && merite) || !!(avant && avant.done);
  store.set(progressKey(ep), { t: t < 12 ? 0 : t, d, done, at: Date.now() });
  touched(ep.anime);
}


/* Scans et textes retiennent une position et sa date, comme les vidéos: les
   trois médias peuvent alors être triés ensemble dans « Reprendre ».
   L'ancien format (un simple nombre) reste lisible. */
const scanKey = (spec) => 'sc.' + spec;
const readKey = (rel)  => 'rd.' + rel;
function normPos(v){
  if (v == null) return null;
  if (typeof v === 'number') return { p: v, at: 0 };   // écrit par une version précédente
  if (typeof v.p !== 'number') return null;
  const o = { p: v.p, at: v.at || 0 };
  if (v.page > 0) o.page = Math.floor(v.page);          // un PDF: la page notee
  return o;
}
function getScanPos(spec){ return normPos(store.get(scanKey(spec), null)); }
function setScanPos(spec, page, key){
  store.set(scanKey(spec), { p: page, at: Date.now() });
  touched(key || String(spec).split('|')[0]);
}
function getReadPos(rel){ return normPos(store.get(readKey(rel), null)); }
/* `page`: pour un PDF, la page ou l'on s'est arrete (le lecteur de Chrome ne
   la dit pas a la page: on la note a la main). Sans elle, celle d'avant reste. */
function setReadPos(rel, pct, key, page){
  const avant = getReadPos(rel);
  const v = { p: pct, at: Date.now() };
  const pg = page != null ? page : avant && avant.page;
  if (pg > 0) v.page = Math.floor(pg);
  store.set(readKey(rel), v);
  touched(key || String(rel).split('/')[0]);
}

/* ------------------------------------------------------- favoris ---- */
/* Chez l'hote, le favori vit dans la fiche de la serie. Par le lien, chacun a
   le sien: une cle fav.<serie> = { on, at } par serie, qui suit le compte.
   Un favori retire garde sa cle (on:false) et sa date: sans elle, un autre
   appareil du meme compte le rendrait au chargement suivant. */
let favCache = null;
function favMap(){
  if (!S.shared) return store.get('favs', {}) || {};
  if (!favCache){
    favCache = {};
    for (const k of store.keys()){
      if (!k.startsWith('fav.')) continue;
      const v = store.get(k, null);
      if (v && v.on) favCache[k.slice(4)] = +v.at || 1;
    }
  }
  return favCache;
}
function isFav(key){ return !!favMap()[key]; }
function setFav(key, on){
  if (S.shared){
    store.set('fav.' + key, { on: !!on, at: Date.now() });
    favCache = null;
    if (on && typeof inviterCompte === 'function') inviterCompte();
    return;
  }
  const all = favMap();
  if (on) all[key] = Date.now(); else delete all[key];
  store.set('favs', all);
  // le compte de l'hote le porte aussi: « Ma liste » est la meme par le lien
  store.set('fav.' + key, { on: !!on, at: Date.now() });
  saveSidecar(key);
}
/* Chez l'hote (app, navigateur), la liste vit dans les fiches; par le lien,
   dans les cles fav. du compte. Apres chaque relecture, les deux se
   rejoignent: ce que le compte a appris depuis la derniere fois (un favori
   pose par le lien) rejoint les fiches, et ce que les fiches disent repart
   dans le compte. */
function reconcilierFavoris(){
  if (S.shared || S.mode !== 'fs') return;
  const depuis = store.get('favsReconcilie', 0), t = favMap(), aEcrire = [];
  for (const k of store.keys()){
    if (!k.startsWith('fav.')) continue;
    const key = k.slice(4), v = store.get(k, null);
    if (!v || !(+v.at > depuis) || !S.byKey.has(key)) continue;
    if (v.on && !t[key]){ t[key] = +v.at; aEcrire.push(key); }
    else if (!v.on && t[key]){ delete t[key]; aEcrire.push(key); }
  }
  if (aEcrire.length) store.set('favs', t);
  for (const a of S.animes){
    const on = !!t[a.key], v = store.get('fav.' + a.key, null);
    if (v ? !!v.on !== on : on) store.set('fav.' + a.key, { on, at: Date.now() });
  }
  store.set('favsReconcilie', Date.now());
  aEcrire.forEach(k => saveSidecar(k));
}
function favList(){
  const all = favMap();
  return S.animes.filter(a => all[a.key]).sort((x,y) => all[y.key] - all[x.key]);
}

/* --------------------------------------------------------- notes ---- */
/* Une note sur dix, mise par l'hote seul: lui seul a un disque ou l'ecrire.
   L'invite la lit — la partager n'a d'interet que pour ca — mais l'interface
   qui la pose ne s'affiche pas chez lui, et setNote refuserait de toute facon.
   Les deux tables sont gardees en memoire: une note d'episode se relit une
   fois par vignette, et repasser par JSON.parse a chaque fois se sentirait. */
let noteCache = null, epNoteCache = null;
let imdbCache = null, epImdbCache = null, descCache = null, titreCache = null;
function noteMap(){
  if (S.shared) return S.host.notes;
  if (!noteCache) noteCache = store.get('notes', {}) || {};
  return noteCache;
}
function epNoteMap(){
  if (S.shared) return S.host.epNotes;
  if (!epNoteCache) epNoteCache = store.get('epnotes', {}) || {};
  return epNoteCache;
}
/* A cote de la mienne vit celle d'IMDb, reprise du fichier de la serie. Elle
   ne se clique pas: c'est une reference, pas un avis, et la modifier ici
   n'aurait aucun sens. Les deux pesent pareil dans ce qui s'affiche. */
function imdbMap(){
  if (S.shared) return S.host.imdb;
  if (!imdbCache) imdbCache = store.get('imdb', {}) || {};
  return imdbCache;
}
function epImdbMap(){
  if (S.shared) return S.host.epImdb;
  if (!epImdbCache) epImdbCache = store.get('epimdb', {}) || {};
  return epImdbCache;
}
function descMap(){
  if (S.shared) return S.host.descs;
  if (!descCache) descCache = store.get('descs', {}) || {};
  return descCache;
}
/* Le nom du fichier ne dit rien: « shingeki-no-kyojin_5.mp4 ». Le vrai titre
   de l'episode vient du fichier de la serie et lui est attache ici — le
   fichier sur le disque, lui, n'est jamais renomme. */
function titreMap(){
  if (S.shared) return S.host.titres;
  if (!titreCache) titreCache = store.get('titres', {}) || {};
  return titreCache;
}
function epTitreOf(rel){
  const t = titreMap()[rel];
  return typeof t === 'string' ? t : '';
}
function setEpTitre(rel, titre){
  if (lectureSeule()) return;
  const all = titreMap();
  titre = String(titre || '').trim();
  if (titre) all[rel] = titre; else delete all[rel];
  store.set('titres', all);
  saveSidecar(String(rel).split('/')[0]);
}
/* Une fois la bibliotheque batie, chaque episode connu prend son titre. Le
   faire ici plutot qu'a l'affichage evite d'y penser a chaque endroit qui
   nomme un episode: la liste, le lecteur, la carte du suivant. */
function appliquerTitres(){
  const tous = titreMap();
  for (const a of S.animes) for (const e of a.episodes){
    const t = titreUtile(tous[e.rel]);
    if (t) e.title = t;
  }
}
/* ------------------------------------------- spoilers des edits ---- */
/* Jusqu'ou un edit montre l'histoire, pose depuis l'ecran « Annoter les
   edits »: le chemin de l'edit donne l'episode (chemin sous la serie,
   « saison1/x_5.mp4 »), 'aucun' ou 'suite'. Une autre page peut ecrire la
   meme table pendant que celle-ci est ouverte: on relit le texte range a
   chaque appel, mais on ne le reparse que s'il a change — la grille
   d'annotation et le fil le demandent des centaines de fois d'affilee.
   Ce qui sort d'ici se lit seulement: pour ecrire, store.get une copie. */
let spoilBrut = null, spoilLu = {};
/* Le temps d'un tour de la page, la table n'est relue qu'une fois: l'ecran
   Annoter la demandait des centaines de fois par clic, chaque fois une copie
   de toute la chaine du stockage. Une ecriture (store.set) l'oublie. */
var spoilTour = false;
function spoilMap(){
  if (S.shared) return S.host.spoils;
  if (spoilTour) return spoilLu;
  let brut = null;
  try { brut = localStorage.getItem('ad2.spoils'); } catch(e){}
  if (brut === null) return store.get('spoils', {}) || {};      // stockage bloque: la memoire
  if (brut !== spoilBrut){
    spoilBrut = brut;
    try { spoilLu = JSON.parse(brut) || {}; } catch(e){ spoilLu = {}; }
  }
  spoilTour = true;
  Promise.resolve().then(() => { spoilTour = false; });
  return spoilLu;
}
function imdbOf(key){ return normNote(imdbMap()[key]); }
function epImdbOf(rel){ return normNote(epImdbMap()[rel]); }
function descOf(key){ const d = descMap()[key]; return typeof d === 'string' ? d : ''; }
function setImdb(key, n){
  if (lectureSeule()) return;
  const all = imdbMap();
  n = normNote(n);
  if (n) all[key] = n; else delete all[key];
  store.set('imdb', all);
  saveSidecar(key);
}
function setEpImdb(rel, n){
  if (lectureSeule()) return;
  const all = epImdbMap();
  n = normNote(n);
  if (n) all[rel] = n; else delete all[rel];
  store.set('epimdb', all);
  saveSidecar(String(rel).split('/')[0]);
}
/* Le cadrage horizontal de l'affiche, de 0 (bord gauche) a 100 (bord droit):
   une carte verticale ne garde qu'une bande d'un fond d'ecran 16:9. */
function cadrageMap(){
  if (S.shared) return S.host.cadrages || {};
  return store.get('cadrages', {}) || {};
}
function cadrageOf(key){
  const x = cadrageMap()[key];
  return typeof x === 'number' && x >= 0 && x <= 100 ? Math.round(x) : null;
}
function setCadrage(key, x){
  if (lectureSeule()) return;
  const all = store.get('cadrages', {}) || {};
  if (typeof x === 'number' && x >= 0 && x <= 100) all[key] = Math.round(x); else delete all[key];
  store.set('cadrages', all);
  saveSidecar(key);
}
function setDesc(key, texte){
  if (lectureSeule()) return;
  const all = descMap();
  texte = String(texte || '').trim();
  if (texte) all[key] = texte; else delete all[key];
  store.set('descs', all);
  saveSidecar(key);
}
/* ------------------------------------------------ trois voix --------
 * Une note se fait a trois: IMDb, l'hote, et les invites. Ce qui s'affiche est
 * leur moyenne, a parts egales — sauf pour les invites, dont la voix pese
 * selon leur accord avec les deux autres.
 *
 * Chaque vote d'invite compte d'autant moins qu'il s'ecarte de la moyenne
 * IMDb/hote: exp(-(ecart / 1,2)^2), soit moitie a un point, un seizieme a deux,
 * presque rien a trois. La voix des invites, elle, pese au plus autant qu'une
 * des deux autres, et seulement a hauteur de ses votes credibles: des votes
 * tous farfelus ne font pas une categorie. Sans IMDb ni note de l'hote, il
 * n'y a pas de reference: chaque vote compte plein.
 */
const ECART_INVITES = 1.2;
function voixInvites(votes, ref){
  let somme = 0, poids = 0, n = 0;
  for (const v of Object.values(votes || {})){
    const x = normNote(v);
    if (!x) continue;
    const p = ref ? Math.exp(-Math.pow((x - ref) / ECART_INVITES, 2)) : 1;
    somme += p * x; poids += p; n++;
  }
  return n ? { v: somme / poids, w: Math.min(1, poids), n } : null;
}
function melange(mine, imdb, inv){
  let s = 0, w = 0;
  if (mine){ s += mine; w += 1; }
  if (imdb){ s += imdb; w += 1; }
  if (inv){ s += inv.v * inv.w; w += inv.w; }
  return w ? Math.round(s / w * 10) / 10 : 0;
}
/** Le navigateur d'un invite: un identifiant tire une fois, pour qu'il ait un
    vote par episode, qu'il peut changer ou retirer. */
function inviteId(){
  let id = store.get('inviteId', null);
  if (!id){
    id = Array.from(crypto.getRandomValues(new Uint8Array(12)), b => b.toString(16).padStart(2, '0')).join('');
    store.set('inviteId', id);
  }
  return id;
}
/** Les votes des invites d'une serie, tels que notes-invites.json les range. */
function adopterInvites(key, d){
  for (const k of Object.keys(S.invites)) if (k.slice(2).split('/')[0] === key) delete S.invites[k];
  if (!d || typeof d !== 'object') return;
  if (d.serie && typeof d.serie === 'object') S.invites['s:' + key] = Object.assign({}, d.serie);
  for (const [rel, votes] of Object.entries(d.episodes || {}))
    if (votes && typeof votes === 'object') S.invites['e:' + key + '/' + rel] = Object.assign({}, votes);
}
/** Ce que vaut l'avis de celui qui regarde: le sien, d'hote ou d'invite. */
function noteDuSpectateur(cible, mine){
  if (!S.shared || S.estHote) return mine;
  // dans l'index, les votes sont ranges sous l'empreinte publiee de chacun
  return normNote((S.invites[cible] || {})[S.monVote || inviteId()]);
}
/* 0 = pas de note. Tout le reste est ramene dans 1..10, a une decimale:
   les notes reprises d'IMDb en ont une, et l'arrondir a l'entier ferait d'un
   8,7 et d'un 9,4 la meme chose. Les etoiles, elles, posent des entiers. */
function normNote(v){
  const n = Math.round((+v || 0) * 10) / 10;
  return n >= 1 && n <= 10 ? n : 0;
}
function noteOf(key){ return normNote(noteMap()[key]); }
function epNoteOf(rel){ return normNote(epNoteMap()[rel]); }
function setNote(key, n){
  if (lectureSeule()) return;
  const all = noteMap();
  n = normNote(n);
  if (n) all[key] = n; else delete all[key];
  store.set('notes', all);
  saveSidecar(key);
}
function setEpNote(rel, n){
  if (lectureSeule()) return;
  const all = epNoteMap();
  n = normNote(n);
  if (n) all[rel] = n; else delete all[rel];
  store.set('epnotes', all);
  saveSidecar(String(rel).split('/')[0]);
}
/* Noter ses episodes un par un dit deja ce qu'on pense de la serie: faute de
   note d'ensemble, leur moyenne en tient lieu. Elle trie et s'affiche comme
   une vraie note, en disant d'ou elle vient. */
function epNoteAvg(a){
  let somme = 0, n = 0;
  for (const e of a.episodes){
    const v = noteCible('e:' + e.rel).note;
    if (v){ somme += v; n++; }
  }
  return n ? Math.round(somme / n * 10) / 10 : 0;
}
/** Ce qu'une cible « s:cle » (serie) ou « e:chemin » (episode) vaut a l'ecran. */
function noteCible(cible){
  const genre = String(cible).slice(0, 1);
  const id    = String(cible).slice(2);
  const ep = genre === 'e';
  const mine = ep ? epNoteOf(id) : noteOf(id), imdb = ep ? epImdbOf(id) : imdbOf(id);
  const ref = mine && imdb ? (mine + imdb) / 2 : (mine || imdb);
  const inv = voixInvites(S.invites[cible], ref);
  const note = melange(mine, imdb, inv);
  const perso = noteDuSpectateur(cible, mine);
  const a = ep ? null : S.byKey.get(id);
  if (ep || note || !a) return { id, ep, mine, imdb, inv, perso, note, auto:false };
  // personne n'a note la serie: restent ses episodes, s'il y en a de notes
  return { id, ep:false, mine:0, imdb:0, inv:null, perso, note: epNoteAvg(a), auto:true };

}
function noteTri(a){ return noteCible('s:' + a.key).note; }

/* ------------------------------------- oubli d'une reprise en cours -- */
/* Le balai des tuiles « Reprendre ». Effacer la seule position affichée ne
   sert à rien: l'épisode d'avant remonterait aussitot à sa place. On oublie
   donc tout l'avancement de la série — vidéos, scans et lectures — d'un coup.
   Rien n'est supprimé sur le disque, et le message propose d'annuler. */
let lastForget = null;
/* Effacer les positions du navigateur ne suffit pas: bibliotheque.json les
   garde et les rendrait au rechargement suivant. On date donc l'oubli, et
   tout ce que le fichier contient de plus ancien est ignore puis reecrit. */
const OUBLI = 'oubli.';

/* ------------------------------------------------ dossier renomme ----
 * Tout ce que le navigateur retient d'une serie est range sous le nom de son
 * dossier: la progression, les notes, les categories, le favori, les reperes
 * de generique, les vignettes, les edits deja vus. Renommer le dossier sur le
 * disque — corriger une faute de frappe, par exemple — laisse donc tout ca
 * derriere, sous un nom que plus personne ne demande. Rien ne casse: la serie
 * revient simplement vierge, ce qui est pire, parce que ca ne se voit pas.
 *
 * On deplace donc les cles au lieu de les abandonner.
 */
function renommerSerie(ancien, nouveau){
  if (typeof ancien !== 'string' || typeof nouveau !== 'string') return 0;
  if (!ancien || !nouveau || ancien === nouveau) return 0;
  // « | » pour les positions de scans: sc.<serie>|<collection>|<chapitre>
  const vise = (s) => s === ancien || s.startsWith(ancien + '/') || s.startsWith(ancien + '|');
  const mue  = (s) => nouveau + s.slice(ancien.length);
  let n = 0;

  // les cles a prefixe: pg.<chemin>, th.<chemin>, intro.<chemin>, oubli.<serie>...
  // et fmt.<serie>.<groupe>, la seule ou la serie est suivie d'un point
  for (const k of store.keys()){
    const point = k.indexOf('.');
    if (point < 0) continue;                 // 'seen', 'vol', 'root': rien a voir
    const reste = k.slice(point + 1);
    const fmt = k.slice(0, point) === 'fmt' && reste.startsWith(ancien + '.');
    if (!vise(reste) && !fmt) continue;
    const v = store.get(k, null);
    if (v === null) continue;
    store.del(k);
    store.set(k.slice(0, point + 1) + mue(reste), v);
    n++;
  }
  // les tables, indexees par serie ou par chemin d'episode
  for (const nom of ['cats','favs','notes','imdb','descs','titres','cadrages',
                     'epnotes','epimdb','edvus','edstats','spoils','seen','edouvert']){

    const t = store.get(nom, null);
    if (!t || typeof t !== 'object') continue;
    let touche = false;
    for (const k of Object.keys(t)){
      if (!vise(k)) continue;
      t[mue(k)] = t[k]; delete t[k]; touche = true; n++;
    }
    if (touche) store.set(nom, t);
  }
  // une annotation vaut le chemin court d'un episode: l'episode renomme, elle le suit
  // (avant, les edits ranges sur lui visaient un fichier disparu, et restaient caches)
  const sp = store.get('spoils', null);
  if (sp && typeof sp === 'object'){
    let touche = false;
    for (const [k, v] of Object.entries(sp)){
      const neuf = valeurRenommee(k, v, vise, mue);
      if (neuf !== v){ sp[k] = neuf; touche = true; n++; }
    }
    if (touche) store.set('spoils', sp);
  }
  // la liste des episodes connus au dernier scan (l'ancien format), sinon tout passe pour neuf
  const seen = store.get('seen', null);
  if (Array.isArray(seen) && seen.some(vise))
    store.set('seen', seen.map(r => (vise(r) ? mue(r) : r)));

  // les tables gardees en memoire ont ete lues avant le deplacement
  noteCache = epNoteCache = imdbCache = epImdbCache = descCache = titreCache = null;
  edVusCache = edStatsCache = null;
  favCache = null;
  return n;
}
/** La valeur d'une annotation (chemin court d'episode) apres un renommage:
    `k` est l'edit (chemin complet), `v` sa valeur. */
function valeurRenommee(k, v, vise, mue){
  if (typeof v !== 'string' || !v || v === 'aucun' || v === 'suite') return v;
  const serie = String(k).split('/')[0], complet = serie + '/' + v;
  if (!vise(complet)) return v;
  const neuf = mue(complet);
  return neuf.startsWith(serie + '/') ? neuf.slice(serie.length + 1) : v;
}
/* Un autre onglet de la meme bibliotheque vient d'ecrire: les tables gardees
   en memoire ici seraient perimees jusqu'au rechargement. On les oublie, la
   prochaine lecture repart du stockage. Pas edstats: ses ecritures sont
   differees, l'oublier perdrait ce qui n'est pas encore range. */
addEventListener('storage', (ev) => {
  if (ev.storageArea && ev.storageArea !== localStorage) return;
  if (ev.key && !ev.key.startsWith('ad2.')) return;
  noteCache = epNoteCache = imdbCache = epImdbCache = descCache = titreCache = null;
  favCache = null;
  if (!ev.key || ev.key === 'ad2.edvus') edVusCache = null;
});
/* Les renommages deja faits avant que la detection ci-dessus existe: le
   fichier d'accompagnement a ete reecrit au nouveau nom entre-temps, il ne
   garde donc plus trace de l'ancien. Cette table se vide une fois passee. */
const RENOMMES = {
  'invicible-720p-vostfr': 'invincible-720p-vostfr',
  // un chemin d'episode marche aussi: progression, vignette, notes, « vu » suivent,
  // et les annotations des edits ranges sur lui
  'mushoku-tensei-1080p-vostfr-multisub/saison1/mushoku-tensei_23.5.mp4':
    'mushoku-tensei-1080p-vostfr-multisub/saison1/mushoku-tensei_24.mp4',
  // un chemin d'edit aussi: son coeur, ses mesures, son « vu », son annotation.
  // Les trois edits remis droits et convertis le 17/12/2026 (.mov -> .mp4)
  'mushoku-tensei-1080p-vostfr-multisub/edits/export_1785332900917.mov':
    'mushoku-tensei-1080p-vostfr-multisub/edits/export_1785332900917_rotated_gauche.mp4',
  'mushoku-tensei-1080p-vostfr-multisub/edits/export_1785451827098.mov':
    'mushoku-tensei-1080p-vostfr-multisub/edits/export_1785451827098_rotated_gauche.mp4',
  'shingeki-no-kyojin-720p-vostfr/edits/v29025g50000d95gihvog65v4lqna4jg.mov':
    'shingeki-no-kyojin-720p-vostfr/edits/v29025g50000d95gihvog65v4lqna4jg.mp4',
};
/* Monter RENOMMES_VERSION a chaque ajout: la table repasse une fois, et ce qui
   a deja ete deplace n'a plus de cle a l'ancien nom, donc rien ne bouge deux fois. */
const RENOMMES_VERSION = 3;
/** Un chemin complet (edit ou episode) passe par la table: le nouveau nom, ou lui-meme.
    Les fiches lues sur le disque (ou recues du partage) gardent l'ancien nom tant
    qu'on ne les a pas reecrites: on les traduit a la lecture. */
function renommeDe(complet){
  for (const [ancien, nouveau] of Object.entries(RENOMMES)){
    if (complet === ancien) return nouveau;
    if (complet.startsWith(ancien + '/')) return nouveau + complet.slice(ancien.length);
  }
  return complet;
}
/** Les annotations d'une fiche (chemins courts), traduites par RENOMMES. Une
    entree deja ecrite au nouveau nom passe avant celle de l'ancien. */
function spoilsRenommes(serie, t){
  const pre = serie + '/', out = {}, traduits = [];
  for (const [court, v] of Object.entries(t || {})){
    if (typeof v !== 'string' || !v) continue;
    const k = renommeDe(pre + court);
    let val = v;
    if (v !== 'aucun' && v !== 'suite'){
      const ep = renommeDe(pre + v);
      if (ep.startsWith(pre)) val = ep.slice(pre.length);
    }
    if (k === pre + court) out[court] = val;
    else if (k.startsWith(pre)) traduits.push([k.slice(pre.length), val]);
  }
  for (const [court, v] of traduits) if (!(court in out)) out[court] = v;
  return out;
}
function reparerRenommages(){
  if (store.get('renommes', 0) >= RENOMMES_VERSION) return;
  for (const [ancien, nouveau] of Object.entries(RENOMMES)) renommerSerie(ancien, nouveau);
  store.set('renommes', RENOMMES_VERSION);
}
function seriesOfResume(kind, ref){
  if (kind === 'scan') return ref.split('|')[0];
  return ref.split('/')[0];
}
/** Vrai pour une position de lecture appartenant à cette série. */
function isProgressKey(k, key){
  if (k.startsWith('pg.') || k.startsWith('rd.')) return k.slice(3).split('/')[0] === key;
  if (k.startsWith('sc.')) return k.slice(3).split('|')[0] === key;
  return false;
}
function forgetResume(id){
  const i = String(id).indexOf('|');
  const key = seriesOfResume(String(id).slice(0, i), String(id).slice(i + 1));
  const entries = [];
  for (const k of store.keys()) if (isProgressKey(k, key)) entries.push([k, store.get(k, null)]);
  if (!entries.length) return null;
  entries.forEach(([k]) => store.del(k));
  store.set(OUBLI + key, Date.now());
  lastForget = { entries, key };
  touched(key);
  saveSidecar(key, true);    // maintenant, pas au prochain moment calme
  return lastForget;
}
function undoForget(){
  if (!lastForget) return false;
  // redatees: si le compte a deja recu l'oubli, des positions plus vieilles
  // que lui y seraient effacees a chaque sauvegarde
  const at = Date.now();
  lastForget.entries.forEach(([k, v]) => store.set(k, v && typeof v === 'object' ? Object.assign({}, v, { at }) : v));
  store.del(OUBLI + lastForget.key);
  touched(lastForget.key);
  saveSidecar(lastForget.key, true);
  lastForget = null;
  return true;
}

/* ------------------------------------------------- focus des calques --
 * Un bouton clique a la souris gardait le focus: Espace le rappuyait au lieu
 * de mettre en pause (« Suivant » enchainait un episode de plus, « Muet »
 * recoupait le son...). Dans le lecteur, les scans, les documents et le fil,
 * un clic souris rend donc le focus a la page. Au clavier (detail vaut 0) le
 * bouton le garde: qui navigue a Tab veut l'actionner. */
function rendreFocusApresClic(racine){
  racine.addEventListener('click', (ev) => {
    if (!ev.detail) return;
    const b = ev.target.closest('button,input[type=range]');
    if (!b || !racine.contains(b)) return;
    setTimeout(() => { if (document.activeElement === b) b.blur(); }, 0);
  }, true);
  // un curseur lache a cote ne recoit pas de clic: il gardait le focus, et
  // Espace, F ou N ne faisaient plus rien
  racine.addEventListener('pointerup', (ev) => {
    const r = ev.target.closest && ev.target.closest('input[type=range]');
    if (r && ev.pointerType) setTimeout(() => { if (document.activeElement === r) r.blur(); }, 0);
  }, true);
  racine.addEventListener('lostpointercapture', (ev) => {
    const r = ev.target.closest && ev.target.closest('input[type=range]');
    if (r) setTimeout(() => { if (document.activeElement === r) r.blur(); }, 0);
  }, true);
}

/* --------------------------------------------- focus des calques ---- */
/* Un calque qui s'ouvre (lecteur, scans, document, fil) prend le focus: la
   tuile cliquee derriere le gardait, et Espace la recliquait — l'episode se
   rechargeait au lieu de se mettre en pause. A la fermeture, le focus revient
   d'ou il venait (pour le clavier). Tab ne sort plus du calque ouvert. */
let focusAvantCalque = null;
function prendreFocus(calque){
  const a = document.activeElement;
  if (a && a !== document.body && !calque.contains(a)){ focusAvantCalque = a; try { a.blur(); } catch(e){} }
  if (!calque.hasAttribute('tabindex')) calque.setAttribute('tabindex', '-1');
  try { calque.focus({ preventScroll: true }); } catch(e){}
}
function rendreFocus(){
  const a = focusAvantCalque;
  focusAvantCalque = null;
  if (a && a.isConnected && !(typeof unCalqueOuvert === 'function' && unCalqueOuvert())){
    try { a.focus({ preventScroll: true }); } catch(e){}
  }
}
/* Les panneaux du haut (compte, parametres) gardent Tab aussi: avant, il
   filait sur les tuiles cachees dessous. */
const PANNEAUX = ['#comptePanel', '#reglagesPanel'];
document.addEventListener('keydown', (ev) => {
  if (ev.key !== 'Tab' || typeof CALQUES === 'undefined') return;
  const calque = CALQUES.map(s => $(s)).find(el => el && !el.hidden) ||
                 PANNEAUX.map(s => $(s)).find(el => el && !el.hidden);
  if (!calque) return;
  const visibles = [...calque.querySelectorAll('button,[href],input,select,textarea,[tabindex]:not([tabindex="-1"])')]
    .filter(el => !el.disabled && el.offsetParent !== null);
  if (!visibles.length){ ev.preventDefault(); return; }
  const premier = visibles[0], dernier = visibles[visibles.length - 1];
  const ici = document.activeElement;
  if (!calque.contains(ici)){ ev.preventDefault(); premier.focus(); }
  else if (ev.shiftKey && (ici === premier || ici === calque)){ ev.preventDefault(); dernier.focus(); }
  else if (!ev.shiftKey && ici === dernier){ ev.preventDefault(); premier.focus(); }
});

/* ---------------------------------------------------------- toast --- */
let toastT;
/* Un seul emplacement: le dernier message gagnait, et une invitation pouvait
   effacer « ta progression ne sera pas gardee ». Une erreur reste donc ses
   6 secondes; un message neutre arrive pendant ce temps attend qu'elle parte. */
let toastErreurJusque = 0, toastAttenteT = 0;
function toastLibre(){ return Date.now() >= toastErreurJusque; }
function toastQuandLibre(fn){
  clearTimeout(toastAttenteT);
  if (toastLibre()) return fn();
  toastAttenteT = setTimeout(fn, toastErreurJusque - Date.now() + 80);
}
function toast(msg, kind){
  if (kind !== 'bad' && !toastLibre()) return toastQuandLibre(() => toast(msg, kind));
  toastErreurJusque = kind === 'bad' ? Date.now() + 6000 : 0;
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast on' + (kind ? ' ' + kind : '');
  clearTimeout(toastT);
  // une erreur reste plus longtemps: sur un telephone, 3 secondes passent inapercues
  toastT = setTimeout(() => el.className = 'toast', kind === 'bad' ? 6000 : 3200);

}
/** Message avec un bouton, pour revenir sur un geste qui efface quelque chose
    (ou enregistrer un fichier pret: `duree` le garde plus longtemps). */
function toastAction(msg, label, fn, duree){
  const el = $('#toast');
  el.innerHTML = '';
  el.appendChild(document.createTextNode(msg));
  const b = document.createElement('button');
  b.className = 'tundo';
  b.textContent = label;
  b.addEventListener('click', () => { el.className = 'toast'; clearTimeout(toastT); fn(); });
  toastErreurJusque = 0;
  el.appendChild(b);
  el.className = 'toast on';
  clearTimeout(toastT);
  toastT = setTimeout(() => el.className = 'toast', duree || 6000);
}
