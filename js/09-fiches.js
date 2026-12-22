/* 09-fiches.js
 *
 * Les fiches: categories, notes en etoiles, page d'une serie, listes,
 * recherche, filtres et interactions.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ------------------------------------------------------ catégories -- */
/* Les catégories sont posées à la main depuis la page d'une série et
   gardées en local: rien n'est déduit du disque, rien n'est écrit en dur. */
const CAT_SUGGEST = ['Isekai','Shonen','Seinen','Fantasy','Action','Aventure','Comédie','Drame',
                     'Thriller','Surnaturel','Psychologique','Science-fiction','Slice of life',
                     'Sport','Horreur','Romance','Animation US','Film'];
function allCats(){ return S.shared ? S.host.cats : (store.get('cats', {}) || {}); }
function catsOf(key){ const l = allCats()[key]; return Array.isArray(l) ? l.slice() : []; }
function setCats(key, list){
  if (lectureSeule()) return;
  const all = allCats();
  if (list.length) all[key] = list; else delete all[key];
  store.set('cats', all);
  saveSidecar(key);
}
function knownCats(){
  const set = new Set(CAT_SUGGEST);
  Object.values(allCats()).forEach(l => (l || []).forEach(c => set.add(c)));
  return [...set].sort(naturalCompare);
}
/** Invitation affichée tant qu'aucune catégorie n'existe. Disparaît à la première. */
function catPromptHTML(){
  if (S.shared) return '';                       // ranger n'est pas de son ressort
  if (!S.animes.length || Object.keys(allCats()).length) return '';
  const first = S.animes[0];
  return '<div class="catprompt">' +
    '<span class="cp-ic">🗂️</span>' +
    '<span class="cp-tx"><b>Range tes séries par catégorie</b>' +
      'Ouvre une série et tape une catégorie — <i>Isekai</i>, <i>Shonen</i>, <i>Thriller</i>… ' +
      'Chaque catégorie devient une rangée ici.</span>' +
    '<button class="btn btn-ghost" data-anime="' + esc(first.key) + '">Commencer par ' + esc(first.title) + '</button>' +
  '</div>';
}

/* Une rangée qui ne contient qu'une seule série n'apporte rien et hache l'accueil:
   on n'affiche une catégorie qu'à partir de deux séries. Celles qui n'apparaissent
   alors nulle part sont regroupées en fin de page. */
const MIN_ROW = 2;

/** Une rangée de séries par catégorie, plus une rangée de repli. */
function categoryRows(){
  const byCat = new Map();
  for (const a of videoSeries()){
    for (const c of catsOf(a.key)){
      if (!byCat.has(c)) byCat.set(c, []);
      byCat.get(c).push(a);
    }
  }
  const rows = [...byCat.entries()]
    .filter(([, items]) => items.length >= MIN_ROW)
    .sort((x,y) => y[1].length - x[1].length || naturalCompare(x[0], y[0]))
    .map(([label, items]) => ({ title: label, sub: fmtCount(items.length,'série','séries'), items, poster:true }));

  const shown = new Set(rows.flatMap(r => r.items.map(a => a.key)));
  const rest = videoSeries().filter(a => !shown.has(a.key));
  if (rest.length){
    rows.push({
      title: rows.length ? 'Autres séries' : 'Toutes les séries',
      sub: rows.length ? null : 'range-les par catégorie depuis leur page',
      items: rest, poster:true
    });
  }
  return rows;
}
/** Puces de catégories sur la page d'une série, avec ajout et retrait. */
function paintCats(a){
  const box = $('#catBox');
  if (!box) return;
  const mine = catsOf(a.key);
  if (S.shared){                                 // celles de l’hôte, sans les retirer
    box.innerHTML = mine.map(c => '<span class="catchip on">' + esc(c) + '</span>').join('');
    return;
  }
  const free = knownCats().filter(c => !mine.includes(c));
  box.innerHTML =
    mine.map(c => '<span class="catchip on">' + esc(c) +
      '<button data-rmcat="' + esc(c) + '" aria-label="Retirer ' + esc(c) + '">×</button></span>').join('') +
    '<span class="catchip add' + (mine.length ? '' : ' wide') + '">' +
      '<input id="catInput" list="catList" autocomplete="off" spellcheck="false" placeholder="' +
      (mine.length ? '+ catégorie' : '+ Ranger dans une catégorie') + '"></span>' +
    '<datalist id="catList">' + free.map(c => '<option value="' + esc(c) + '"></option>').join('') + '</datalist>';

  $$('[data-rmcat]', box).forEach(b => b.addEventListener('click', () => {
    setCats(a.key, catsOf(a.key).filter(c => c !== b.dataset.rmcat));
    paintCats(a);
  }));
  const inp = $('#catInput', box);
  const add = () => {
    const v = inp.value.trim().replace(/\s+/g, ' ');
    if (!v) return;
    const list = catsOf(a.key);
    if (!list.some(c => c.toLowerCase() === v.toLowerCase())){
      const known = knownCats().find(c => c.toLowerCase() === v.toLowerCase());
      list.push(known || v);
      setCats(a.key, list);
    }
    inp.value = '';
    paintCats(a);
    $('#catInput').focus();
  };
  inp.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter'){ ev.preventDefault(); add(); }
    if (ev.key === 'Escape') inp.blur();
  });
  inp.addEventListener('change', add);   // choix dans la liste déroulante
}

function renderHero(a, resumeEp, kicker){
  if (!a){ $('#hero').innerHTML = ''; return; }
  const ep = resumeEp || nextUnwatched(a);
  const p  = ep ? getProgress(ep) : null;
  const label = p && p.t > 20 && !p.done ? 'Reprendre' : 'Lecture';
  $('#hero').innerHTML =
    '<div class="hero-bg">' + artTag(a, true) + '</div>' +
    '<div class="hero-in">' +
      '<div class="hero-kicker">' + esc(resumeEp ? 'On reprend ?' : kicker || 'À la une sur Netflox')

 + '</div>' +
      '<h1>' + esc(a.title) + '</h1>' +
      '<div class="hero-meta">' +
        (a.episodes.length || !a.edits.length
          ? '<span>' + fmtCount(a.seasonList.length,'saison','saisons') + '</span><span class="sep"></span>' +
            '<span>' + fmtCount(a.episodes.length,'épisode','épisodes') + '</span><span class="sep"></span>' +
            '<span>' + fmtSize(a.size) + '</span>'
          : '<span>' + fmtCount(a.edits.length,'edit','edits') + '</span><span class="sep"></span>' +
            '<span>' + fmtSize(a.editSize) + '</span>') +
        metaChips(a) +
        (a.tsCount ? '<span class="chip ts">' + a.tsCount + ' .ts</span>' : '') +
      '</div>' +
      '<div class="hero-actions">' +
        (ep ? '<button class="btn btn-light" data-play="' + esc(ep.rel) + '">' +
              '<svg width="19" height="19" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>' + label + '</button>' : '') +
        '<button class="btn btn-ghost" data-anime="' + esc(a.key) + '">' +
          (a.episodes.length ? 'Voir les épisodes' : 'Voir la fiche') + '</button>' +
      '</div>' +
    '</div>';
}

function rowHTML(row){
  const tiles = row.items.map(it =>
    row.resume ? resumeTileHTML(it) : row.poster ? posterHTML(it) : tileHTML(it)).join('');
  return '<div class="row">' +
    '<div class="row-head"><h2>' + esc(row.title) + '</h2>' +
      (row.sub ? '<span class="cnt">' + esc(row.sub) + '</span>' : '') +
      (row.key ? '<button class="more" data-anime="' + esc(row.key) + '">Tout voir ›</button>' : '') +
    '</div>' +
    '<div class="rail-wrap">' +
      '<button class="rail-btn l" data-rail="-1" aria-label="Précédent">‹</button>' +
      '<div class="rail">' + tiles + '</div>' +
      '<button class="rail-btn r" data-rail="1" aria-label="Suivant">›</button>' +
    '</div></div>';
}

/* Les episodes arrives cette semaine (S.freshSet) dans une serie qu'on suit
   — dans sa liste, ou deja commencee — et pas encore vus. Une serie jamais
   ouverte n'a rien de « nouveau » pour soi: tout y est neuf. */
function nouveauxPourMoi(a){
  if (!S.freshSet || !S.freshSet.size || !a.episodes.length) return 0;
  let neufs = 0, suivie = isFav(a.key);
  for (const e of a.episodes){
    const p = getProgress(e);
    if (p && (p.done || p.t > 20)) suivie = true;
    if (S.freshSet.has(e.rel) && !(p && p.done)) neufs++;
  }
  return suivie ? neufs : 0;
}
function nouveauTagHTML(a){
  const n = nouveauxPourMoi(a);
  if (!n) return '';
  return '<span class="tag new" title="' + esc(fmtCount(n, 'épisode arrivé', 'épisodes arrivés') + ' cette semaine, pas encore vu' + (n > 1 ? 's' : '')) + '">' +
    (n === 1 ? 'Nouvel ép.' : n + ' nouveaux') + '</span>';
}
function posterHTML(a){
  const initials = a.title.split(/\s+/).slice(0,2).map(w => w[0]).join('').toUpperCase();
  const lecture  = !hasVideo(a);          // trouvable par la recherche, lisible seulement
  /* Toute vignette mene a la fiche, meme celle d'une serie sans episode: c'est
     la que se choisit ce qu'on ouvre — le fil des edits ou les scans. Sauter
     droit aux chapitres cachait les edits de Dragon Ball Z. */
  return '<div class="tile poster" tabindex="0" role="link" data-anime="' + esc(a.key) + '">' +
    '<div class="th">' +
      '<div class="ph">' + esc(initials) + '</div>' +
      artTag(a) +
      '<div class="veil"></div><div class="play"><svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg></div>' +
      '<div class="tags">' + nouveauTagHTML(a) +
        (a.quality ? '<span class="tag q">' + esc(a.quality) + '</span>' : '') +
        (a.lang ? '<span class="tag lang">' + esc(a.lang) + '</span>' : '') +
        (a.subs ? '<span class="tag subs">' + esc(a.subs) + '</span>' : '') + '</div>' +
      (isFav(a.key) ? '<span class="favmark" title="Dans ma liste">' + ICON_STAR_ON + '</span>' : '') +
      noteMarkHTML(a) +
    '</div>' +
    '<div class="tbody"><div class="tname">' + esc(a.title) + '</div>' +
      '<div class="tmeta">' + (lecture
        ? compteLectures(a) +
          (a.edits.length ? '<span class="sep"></span>' +
            fmtCount(a.edits.length,'edit','edits') : '')
        : a.episodes.length
          ? fmtCount(a.episodes.length,'ép.','ép.') + '<span class="sep"></span>' + fmtSize(a.size)
          : fmtCount(a.edits.length,'edit','edits') + '<span class="sep"></span>' + fmtSize(a.editSize)) + '</div>' +
    '</div></div>';
}

const ICON_STAR = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
  'stroke-width="1.9" stroke-linejoin="round"><path d="m12 3.6 2.6 5.3 5.8.85-4.2 4.1 1 5.75L12 16.9l-5.2 2.7 1-5.75-4.2-4.1 5.8-.85z"/></svg>';
const ICON_STAR_ON = '<svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor">' +
  '<path d="m12 3.6 2.6 5.3 5.8.85-4.2 4.1 1 5.75L12 16.9l-5.2 2.7 1-5.75-4.2-4.1 5.8-.85z"/></svg>';
/** Bascule favori de la page d'une série. */
function favButtonHTML(key){
  const on = isFav(key);
  return '<button class="btn btn-ghost fav' + (on ? ' on' : '') + '" data-fav="' + esc(key) + '" ' +
    'aria-pressed="' + (on ? 'true' : 'false') + '">' + (on ? ICON_STAR_ON : ICON_STAR) +
    (on ? 'Dans ma liste' : 'Ajouter à ma liste') + '</button>';
}

/* ------------------------------------------------------ les etoiles - */
const STAR_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' +
  '<path d="m12 3.6 2.6 5.3 5.8.85-4.2 4.1 1 5.75L12 16.9l-5.2 2.7 1-5.75-4.2-4.1 5.8-.85z"/></svg>';

/** Une note ecrite avec la virgule francaise: 8, ou 8,7. */
function fmtNote(n){ return String(Math.round(n * 10) / 10).replace('.', ','); }

/** D'ou sort le chiffre affiche: le dire evite de le prendre pour le mien.
    Chez l'invite, l'avis de l'hote reste un avis parmi d'autres: on dit qu'il
    compte, pas ce qu'il vaut. */
function noteDetail(c){
  if (c.auto) return c.note ? 'Moyenne des \u00e9pisodes' : '';
  const hote = !S.shared || S.estHote;
  const bouts = [];
  if (hote && c.mine) bouts.push('Ma note ' + fmtNote(c.mine));
  if (!hote && c.perso) bouts.push('Ta note ' + fmtNote(c.perso));
  if (c.imdb) bouts.push('IMDb ' + fmtNote(c.imdb));
  if (c.inv) bouts.push('Invit\u00e9s ' + fmtNote(c.inv.v) + ' (' + fmtCount(c.inv.n, 'vote', 'votes') +
                        (c.inv.w < .5 ? ', loin des autres : compte peu' : '') + ')');
  if (!hote && c.mine) bouts.push('et l\u2019h\u00f4te');
  if (!bouts.length) return '';
  return bouts.join(' \u00b7 ') + (bouts.length > 1 ? ' \u2192 ' + fmtNote(c.note) : '');
}

/**
 * Les cinq etoiles d'une cible. Chaque etoile porte deux zones de clic — sa
 * moitie gauche vaut le point impair — ce qui donne dix crans sans jamais
 * mesurer une coordonnee. Chez l'invite les zones disparaissent: il reste des
 * etoiles qui se lisent, et rien qui laisse croire qu'il peut noter.
 */
function rateHTML(cible){
  let c = noteCible(cible);
  /* Pas encore vu: l'avis des autres (IMDb, l'hote, les invites) se tait; il
     ne reste que le sien, s'il en a pose un. Les etoiles restent: on peut
     toujours noter, et la ligne ne saute pas quand l'episode est vu. */
  const cachee = c.ep && c.note && !c.perso && noteCachee(findEp(c.id));
  if (cachee) c = Object.assign({}, c, { note: 0, imdb: 0, inv: null, mine: 0 });
  const fige = S.shared && !S.peutNoter;       // un partage d'avant les notes d'invites
  if (fige && !c.note && !cachee) return '';
  let etoiles = '';
  for (let i = 0; i < 5; i++){
    const plein = Math.max(0, Math.min(1, (c.note - i * 2) / 2));
    etoiles += '<span class="st">' + STAR_SVG +
      '<i style="width:' + (plein * 100).toFixed(1) + '%">' + STAR_SVG + '</i>' +
      (fige ? '' :
        '<button class="hz l" data-rate-n="' + (i*2+1) + '" title="' + (i*2+1) + '/10" tabindex="-1" aria-hidden="true"></button>' +
        '<button class="hz r" data-rate-n="' + (i*2+2) + '" title="' + (i*2+2) + '/10" tabindex="-1" aria-hidden="true"></button>') +
      '</span>';
  }
  const detail = cachee ? 'Note cachée tant que tu ne l’as pas vu (Paramètres › Anti-spoiler)' : noteDetail(c);
  /* Au clavier, les dix demi-etoiles faisaient dix arrets de Tab par ligne:
     le groupe est un seul curseur (fleches par demi-etoile). Les demi-boutons
     restent pour la souris et le doigt. */
  const curseur = fige ? '' :
    ' role="slider" tabindex="0" aria-label="' + (cible.startsWith('e:') ? 'Note de l’épisode' : 'Note de la série') + '"' +
    ' aria-valuemin="0" aria-valuemax="10" aria-valuenow="' + (c.perso || 0) + '"' +
    ' aria-valuetext="' + esc(c.perso ? fmtNote(c.perso) + ' sur 10' : 'pas encore noté') + '"';
  return '<span class="rate' + (fige ? '' : ' set') + (c.note ? ' has' : '') +
      (c.note && !c.perso ? ' ext' : '') + (cachee ? ' cachee' : '') + '" data-rate="' + esc(cible) + '"' + curseur +
      (detail ? ' title="' + esc(detail) + '"' : '') + '>' + etoiles +
    (c.note ? '<span class="val">' + fmtNote(c.note) + '<small>/10</small></span>' : '') +
    (cachee ? '<span class="cache">Note cachée</span>' : '') +
  '</span>';
}
/** Bloc de notation d'une serie, sur sa fiche comme sur sa page de lecture. */
function noteBoxHTML(a){
  const c = noteCible('s:' + a.key);
  if (S.shared && !S.peutNoter && !c.note) return '';
  /* A cote des etoiles, trois mots: le detail des voix est long, il reste
     au survol des etoiles (leur title). */
  const peut = !S.shared || S.peutNoter;
  const hote = !S.shared || S.estHote;
  const detail = c.perso ? (hote ? 'Ma note ' : 'Ta note ') + fmtNote(c.perso)
               : peut ? (matchMedia('(pointer:coarse)').matches ? 'Touche pour noter' : 'Clique pour noter')
               : c.auto && c.note ? 'Moyenne des \u00e9pisodes' : '';

  return '<div class="ratebox" data-notebox="' + esc(a.key) + '">' +
    '<span class="lab">Note</span>' +
    rateHTML('s:' + a.key) +
    (detail.trim() ? '<span class="auton">' + esc(detail.trim()) + '</span>' : '') +
  '</div>';
}
/** Ce que raconte la serie, tel que son fichier le dit. */
function descHTML(a){
  const d = descOf(a.key);
  return d ? '<p class="dsyn">' + esc(d) + '</p>' : '';
}
/** Pastille de note sur une vignette: visible de tous, l'hote comme l'invite. */
function noteMarkHTML(a){
  const c = noteCible('s:' + a.key);
  if (!c.note) return '';
  return '<span class="notemark' + (c.perso ? '' : ' ext') + '" title="' +
    esc(noteDetail(c) || 'Note') + '">' + STAR_SVG + fmtNote(c.note) + '</span>';
}
/* Une note posee change aussi la moyenne affichee plus haut: on redessine
   toutes les etoiles de la page, en place, pour ne pas perdre le defilement. */
/* Sans argument, toutes les etoiles de la page. Avec la cible qui vient de
   changer, seulement elle et sa serie (la note d'une serie que personne n'a
   notee est la moyenne de ses episodes): une saison de 90 episodes ne se
   repeint plus entiere pour une etoile, et le survol des autres tient. */
function majNotes(cible){
  let serie = null, cibles = null;
  if (cible){
    const ep = String(cible).startsWith('e:'), id = String(cible).slice(2);
    const e = ep ? findEp(id) : null;
    serie = ep ? (e ? e.anime : null) : id;
    cibles = new Set([cible]);
    if (serie) cibles.add('s:' + serie);
  }
  // les blocs d'abord: ils contiennent leurs propres etoiles, qu'on ne veut
  // pas repeindre une fois detachees de la page
  $$('[data-notebox]').forEach(box => {
    if (serie && box.dataset.notebox !== serie) return;
    const a = S.byKey.get(box.dataset.notebox);
    if (a) box.outerHTML = noteBoxHTML(a);
  });
  $$('[data-rate]').forEach(box => {
    if (cibles && !cibles.has(box.dataset.rate)) return;
    if (box.isConnected) box.outerHTML = rateHTML(box.dataset.rate);
  });
}
/** Clic sur une demi-etoile. Recliquer la meme valeur retire la note. */
function poserNote(btn){
  const box = btn.closest('[data-rate]');
  if (!box) return;
  const c = noteCible(box.dataset.rate);
  const n = normNote(btn.dataset.rateN);
  noterValeur(box.dataset.rate, (n === c.perso) ? 0 : n);   // recliquer sa propre etoile la retire
}
function noterValeur(cible, val){
  const c = noteCible(cible);
  toast(val ? 'Ta note : ' + fmtNote(val) + '/10' : 'Note retirée', 'ok');
  if (val && typeof inviterCompte === 'function') inviterCompte();
  if (S.shared){ envoyerNote(cible, val); return; }
  if (c.ep) setEpNote(c.id, val); else setNote(c.id, val);
  majNotes(cible);
}
/* Le curseur de note: fleches par demi-etoile, Debut retire, Fin met 10.
   Les etoiles sont redessinees: le focus revient sur le nouveau curseur. */
document.addEventListener('keydown', (ev) => {
  const box = ev.target.closest && ev.target.closest('[role=slider][data-rate]');
  if (!box || ev.altKey || ev.ctrlKey || ev.metaKey) return;
  const avant = noteCible(box.dataset.rate).perso || 0;
  const pas = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[ev.key];
  let val = pas ? avant + pas : ev.key === 'Home' ? 0 : ev.key === 'End' ? 10 : null;
  if (val === null) return;
  ev.preventDefault(); ev.stopPropagation();
  val = Math.max(0, Math.min(10, val));
  if (val === avant) return;
  const cible = box.dataset.rate;
  noterValeur(cible, val);
  setTimeout(() => {
    const neuf = document.querySelector('[role=slider][data-rate="' + CSS.escape(cible) + '"]');
    if (neuf && neuf !== document.activeElement) neuf.focus({ preventScroll: true });
  }, 0);
}, true);

/** Tuile de la rangée « Reprendre »: vidéo, chapitre de scan ou tome. */
function resumeTileHTML(c){
  const a = S.byKey.get(c.anime);
  const pct = Math.max(0, Math.min(100, (c.pct || 0) * 100));
  const tgt = resumeTarget(c);
  const broom = '<button class="forget" data-forget="' + esc(resumeId(c)) + '" ' +
    'title="Retirer de « Reprendre »" aria-label="Retirer de « Reprendre »">' +
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg></button>';

  let face, name, meta;
  if (c.kind === 'ep'){
    const season = a && a.seasonList.length > 1 ? seasonLabel(c.ep.seasonKey) + ' · ' : '';
    face = '<div class="th" data-thumb="' + esc(c.ep.rel) + '">' +
             '<div class="ph">' + (c.ep.ep != null ? esc(c.ep.ep) : '▶') + '</div>';
    name = a ? a.title : c.anime;
    meta = esc(season) + (c.ep.ep != null ? 'Ép. ' + c.ep.ep : esc(c.ep.title));
  } else if (c.kind === 'scan'){
    const pos = getScanPos(c.ref);
    face = '<div class="th sc"><div class="ph">📖</div>' +
           '<img data-cover="' + esc(c.ref) + '" alt="">';
    name = c.hit.a.title;
    meta = esc(c.hit.c.title) + '<span class="sep"></span>p. ' +
           ((pos ? pos.p : 0) + 1) + '/' + c.hit.c.pages.length;
  } else {
    const hue = ((c.doc.vol != null ? c.doc.vol : 3) * 47) % 360;
    face = '<div class="th vol" style="--h:' + hue + '">' + artTag(c.a) +
           '<span class="vtint"></span>' +
           '<span class="vlabel">' + (c.doc.vol != null ? 'Tome ' + c.doc.vol : esc(c.doc.title)) + '</span>';
    name = c.a.title;
    meta = (c.doc.vol != null ? esc(c.doc.title) : esc(c.doc.ext.toUpperCase())) +
           '<span class="sep"></span>' + Math.round(pct) + ' %';
  }
  return '<div class="tile resume" tabindex="0" role="button" ' + tgt.attr + '="' + esc(tgt.val) + '">' +
      face +
      '<div class="veil"></div><div class="play"><svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg></div>' +
      '<div class="tags">' +
        (c.kind === 'ep' && c.ep.play === 'ts' ? '<span class="tag ts">.ts</span>' : '') +
        (c.kind === 'scan' ? '<span class="tag kind">Scan</span>' : '') +
        (c.kind === 'doc'  ? '<span class="tag kind">Lecture</span>' : '') +
      '</div>' +
      (pct > 0 ? '<div class="bar"><i style="width:' + pct.toFixed(1) + '%"></i></div>' : '') +
    '</div>' +
    '<div class="tbody">' +
      '<div class="tname">' + esc(name) + '</div>' +
      '<div class="tmeta">' + meta + '</div>' +
    '</div>' + broom + '</div>';
}

function tileHTML(e){
  const a = S.byKey.get(e.anime);
  const p = getProgress(e);
  const pct = p && p.d ? Math.min(100, p.t / p.d * 100) : 0;
  const season = a && a.seasonList.length > 1 ? seasonLabel(e.seasonKey) + ' · ' : '';
  return '<div class="tile" tabindex="0" role="button" data-play="' + esc(e.rel) + '">' +
    '<div class="th' + classeSpoil(e) + '" data-thumb="' + esc(e.rel) + '">' +
      '<div class="ph">' + (e.ep != null ? esc(e.ep) : '▶') + '</div>' +
      '<div class="veil"></div><div class="play"><svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg></div>' +
      '<div class="tags">' +
        (e.play === 'ts' ? '<span class="tag ts">.ts</span>' : '') +
        (S.freshSet && S.freshSet.has(e.rel) ? '<span class="tag new">Nouveau</span>' : '') +
        (p && p.done ? '<span class="tag done">Vu</span>' : '') +
        (hlEstLa(e.rel) ? '<span class="tag hl" title="Téléchargé : lisible sans réseau">Hors ligne</span>' : '') +
      '</div>' +
      (pct > 0 ? '<div class="bar"><i style="width:' + pct.toFixed(1) + '%"></i></div>' : '') +
    '</div>' +
    '<div class="tbody">' +
      '<div class="tname">' + esc(a ? a.title : e.anime) + '</div>' +
      '<div class="tmeta">' + esc(season) + (e.ep != null ? 'Ép. ' + e.ep : esc(titreEpisode(e))) +

        '<span class="sep"></span>' + fmtSize(e.size) + '</div>' +
    '</div></div>';
}

/** Ce que contient une fiche sans episode: des edits, des chapitres, ou les
    deux. Annoncer « 0 edit » sur une serie de scans n'aurait rien voulu dire. */
function statsSansEpisode(a){
  const bouts = [];
  if (a.edits.length) bouts.push(fmtCount(a.edits.length,'edit','edits'), fmtSize(a.editSize));
  if (hasReading(a))  bouts.push(compteLectures(a));
  if (!bouts.length)  bouts.push('vide');
  return bouts.map(b => '<span>' + esc(b) + '</span>').join('<span class="sep"></span>');
}

/* ---------------------------------------------------------- série --- */
function renderAnime(key){
  const a = S.byKey.get(key);
  if (!a){ S.view = 'home'; return renderHome(); }
  const view = $('#view-anime'); view.hidden = false;
  // une oeuvre sans episode garde sa fiche — jaquette, note, categories, et les
  // boutons qui menent au fil des edits et aux scans. Il n'y a simplement ni
  // saison ni liste d'episodes a montrer.
  const sansEp    = !a.seasonList.length;
  const seasonKey = sansEp ? null
    : (S.seasonKey != null && a.seasons.has(S.seasonKey) ? S.seasonKey : saisonEnCours(a));

  const season    = sansEp ? null : a.seasons.get(seasonKey);
  const next = nextUnwatched(a);
  const carte = !sansEp && store.get('carteNotes', false) === true && aUneCarte(a);
  const initials = a.title.split(/\s+/).slice(0,2).map(w => w[0]).join('').toUpperCase();

  view.innerHTML =
    '<div class="dhero">' +
      '<div class="dhero-bg">' + artTag(a, true) + '</div>' +
      '<button class="backbtn" data-retour>‹ ' + esc(libelleRetour()) + '</button>' +
      '<div class="dtop">' +
        '<div class="dposter">' + (a.art ? artTag(a) :
            '<div class="ph ph-initiales">' + esc(initials) + '</div>') + '</div>' +
        '<div class="dinfo">' +
          '<h1>' + esc(a.title) + '</h1>' +
          '<div class="dstats">' +
            (sansEp
              ? statsSansEpisode(a)
              : '<span>' + fmtCount(a.seasonList.length,'saison','saisons') + '</span><span class="sep"></span>' +
                '<span>' + fmtCount(a.episodes.length,'épisode','épisodes') + '</span><span class="sep"></span>' +
                '<span>' + fmtSize(a.size) + '</span>') +
            metaChips(a) +
            (a.tsCount ? '<span class="chip ts">' + a.tsCount + ' fichiers .ts</span>' : '') +
          '</div>' +
          noteBoxHTML(a) +
          descHTML(a) +
          '<div class="cats" id="catBox"></div>' +
          '<div class="dactions">' +
            (next ? '<button class="btn btn-light" data-play="' + esc(next.rel) + '">' +
              '<svg width="19" height="19" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>Lecture</button>' : '') +
            (a.edits.length ? '<button class="btn btn-ghost" data-edits="' + esc(a.key) + '">' +
               '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>' +
               fmtCount(a.edits.length, 'edit', 'edits') + '</button>' : '') +
            (hasReading(a) ? '<button class="btn btn-ghost" data-docs="' + esc(a.key) + '">' +
               '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/><path d="M13 3v5h5"/></svg>' +
               esc(readingLabels(a).join(' · ')) + '</button>' : '') +
            favButtonHTML(a.key) +
          '</div>' +
        '</div>' +
      '</div>' +
    '</div>' +
    (carte ? vueEpisodesHTML(true) + carteNotesHTML(a) :
    (aUneCarte(a) ? vueEpisodesHTML(false) : '') +
    (a.seasonList.length > 1 ? '<div class="seasons">' + a.seasonList.map(s =>
        '<button class="sbtn' + (s.key === seasonKey ? ' on' : '') + '" data-season="' + esc(s.key) + '">' +
        esc(s.label) + '<small>' + s.eps.length + '</small></button>').join('') + '</div>' : '') +
    (sansEp ? '' : '<div class="eplist">' + season.eps.map(epHTML).join('') + '</div>'));

  paintCats(a);
  if (carte) brancherCarteNotes(view);
  // pas de scrollIntoView ici: la navigation remonte déjà la page, et un simple
  // changement de saison doit laisser la vue exactement où elle est
  $$('[data-season]', view).forEach(b => b.addEventListener('click', () => {
    S.seasonKey = b.dataset.season; renderAnime(key); hydrate();
  }));
}

/* ---------------------------------------------- carte des notes -----
 * Les notes IMDb d'une serie d'un coup d'oeil: une ligne par saison, une
 * case par episode, d'autant plus doree que l'episode est bien note. On y
 * voit tout de suite les sommets d'une serie et ses creux.
 * Six paliers d'une seule teinte (l'or des etoiles), du sombre au clair; le
 * chiffre est ecrit dans chaque case: la carte se lit aussi sans les
 * couleurs. Les films, OAV et speciaux n'y sont pas: ils n'ont pas de place
 * dans une saison.
 * Anti-spoiler: un episode pas encore vu reste gris et sans chiffre
 * (reglage « Cacher les notes »), comme dans la liste.
 * Un clic sur une case ouvre la page de l'episode.
 */
const CHALEUR_PALIERS = [7, 7.5, 8, 8.5, 9];
const CHALEUR_LIBELLES = ['moins de 7', '7', '7,5', '8', '8,5', '9 et plus'];
function palierNote(n){ let i = 0; while (i < CHALEUR_PALIERS.length && n >= CHALEUR_PALIERS[i]) i++; return i; }
function saisonsDeLaCarte(a){ return a.seasonList.filter(s => s.eps.length && (s.rank || seasonRank(s.key))[0] < 900); }
/** Assez de notes pour qu'une carte dise quelque chose: trois au moins. */
function aUneCarte(a){
  let n = 0;
  for (const s of saisonsDeLaCarte(a)) for (const e of s.eps) if (epImdbOf(e.rel) && ++n >= 3) return true;
  return false;
}
function vueEpisodesHTML(carte){
  return '<div class="vue-eps" role="tablist" aria-label="Affichage des épisodes">' +
    '<button type="button" role="tab" aria-selected="' + !carte + '" data-vue-eps="liste">Épisodes</button>' +
    '<button type="button" role="tab" aria-selected="' + carte + '" data-vue-eps="carte">Carte des notes</button></div>';
}
function carteNotesHTML(a){
  const saisons = saisonsDeLaCarte(a);
  const cols = Math.max(...saisons.map(s => s.eps.length));
  let cachees = 0, sans = 0;
  const lignes = saisons.map(s => {
    const m = String(s.label).match(/^saison\s*(\d+)$/i);
    const court = m ? 'S' + m[1] : s.label;
    return '<div class="hc-ligne" role="row"><span class="hc-saison" role="rowheader" title="' + esc(s.label) + '">' + esc(court) + '</span>' +
      s.eps.map((e, i) => {
        const n = epImdbOf(e.rel), p = getProgress(e), vu = !!(p && p.done);
        const cache = n && noteCachee(e);
        const classe = !n ? 'vide' : cache ? 'cache' : 'p' + palierNote(n);
        if (cache) cachees++; else if (!n) sans++;
        const titre = titreEpisode(e);
        return '<button type="button" role="gridcell" class="hc ' + classe + (vu ? ' vu' : '') + '" data-ep-page="' + esc(e.rel) + '"' +
          ' data-hc-n="' + (n && !cache ? fmtNote(n) : '') + '" data-hc-ou="' + esc(s.label + ' · Ép. ' + (i + 1)) + '"' +
          ' data-hc-titre="' + esc(titre) + '" data-hc-etat="' + (cache ? 'cache' : !n ? 'vide' : '') + (vu ? ' vu' : '') + '"' +
          ' aria-label="' + esc(s.label + ', épisode ' + (i + 1) + ' : ' +
            (cache ? 'note cachée' : n ? 'IMDb ' + fmtNote(n) : 'pas de note') + (vu ? ', vu' : '')) + '">' +
          (n && !cache ? fmtNote(n) : '') + '</button>';
      }).join('') + '</div>';
  }).join('');
  const entete = '<div class="hc-ligne hc-tete" aria-hidden="true"><span class="hc-saison"></span>' +
    Array.from({ length: cols }, (_, i) => '<span>' + (cols <= 30 || (i + 1) % 5 === 0 || i === 0 ? i + 1 : '') + '</span>').join('') + '</div>';
  return '<section class="carte-notes" aria-label="Carte des notes IMDb">' +
    '<div class="hc-legende" aria-hidden="true"><span class="hc-leg-titre">IMDb</span>' +
      CHALEUR_LIBELLES.map((l, i) => '<span class="hc-leg"><i class="hc p' + i + '"></i>' + esc(l) + '</span>').join('') +
      (cachees ? '<span class="hc-leg"><i class="hc cache"></i>pas encore vu</span>' : '') +
      (sans ? '<span class="hc-leg"><i class="hc vide"></i>pas de note</span>' : '') +
    '</div>' +
    '<div class="hc-defile"><div class="hc-grille" role="grid" style="--hc-cols:' + cols + '">' + entete + lignes + '</div></div>' +
    '<div class="hc-bulle" role="tooltip" hidden></div>' +
  '</section>';
}
/* La bulle d'une case, au survol comme au clavier: la note d'abord, puis ou
   et quoi. Le texte passe par textContent (un titre vient d'un fichier). */
function brancherCarteNotes(view){
  const sec = view.querySelector('.carte-notes');
  if (!sec) return;
  const bulle = sec.querySelector('.hc-bulle');
  const montrer = (c) => {
    bulle.replaceChildren();
    const fort = document.createElement('b');
    const etat = c.dataset.hcEtat || '';
    fort.textContent = etat.startsWith('cache') ? 'Note cachée' : etat.startsWith('vide') ? 'Pas de note' : c.dataset.hcN + ' sur IMDb';
    const ou = document.createElement('span');
    ou.textContent = c.dataset.hcOu + (/\bvu\b/.test(etat) ? ' · vu' : '');
    const titre = document.createElement('span');
    titre.className = 'hc-bulle-titre';
    titre.textContent = c.dataset.hcTitre;
    bulle.append(fort, ou, titre);
    bulle.hidden = false;
    const r = c.getBoundingClientRect(), s = sec.getBoundingClientRect();
    const x = Math.min(Math.max(r.left + r.width / 2 - s.left, 90), s.width - 90);
    bulle.style.left = x + 'px';
    bulle.style.top = (r.top - s.top - 8) + 'px';
  };
  const cacher = () => { bulle.hidden = true; };
  sec.addEventListener('pointerover', (ev) => { const c = ev.target.closest('.hc-grille .hc'); if (c) montrer(c); });
  sec.addEventListener('pointerleave', cacher);
  sec.addEventListener('focusin', (ev) => { const c = ev.target.closest('.hc-grille .hc'); if (c) montrer(c); });
  sec.addEventListener('focusout', cacher);
  sec.querySelector('.hc-defile').addEventListener('scroll', cacher, { passive: true });
}
document.addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-vue-eps]');
  if (!b) return;
  store.set('carteNotes', b.dataset.vueEps === 'carte');
  const y = scrollY;
  renderAnime(S.animeKey); hydrate();
  scrollTo(0, y);
  const neuf = document.querySelector('[data-vue-eps="' + b.dataset.vueEps + '"]');
  if (neuf) neuf.focus({ preventScroll: true });
});

/* ------------------------------------------------- page light novel - */
/** Intitulé global: « Light novel » s'il n'y a qu'un type de collection. */
function readingLabels(a){
  return [...a.docGroups.map(g => g.label), ...a.scanGroups.map(g => g.label)];
}
function docsLabel(){
  const labels = new Set();
  for (const a of S.animes) readingLabels(a).forEach(l => labels.add(l));
  return labels.size === 1 ? [...labels][0] : 'Lectures';
}
function docsTotal(a){
  return a.docGroups.reduce((n,g) => n + g.volumes.length + g.loose.length, 0) +
         a.scanGroups.reduce((n,g) => n + g.chapters.length, 0);
}
function hasReading(a){ return a.docGroups.length > 0 || a.scanGroups.length > 0; }
/* Le meme compteur disait « chapitres » sur l'affiche, « documents » sur la
   fiche et « elements » ailleurs: un seul mot, choisi selon ce qu'il y a. */
function compteLectures(a){
  const ch = a.scanGroups.reduce((n, g) => n + g.chapters.length, 0);
  const vols = a.docGroups.reduce((n, g) => n + g.volumes.length, 0);
  const libres = a.docGroups.reduce((n, g) => n + g.loose.length, 0);
  if (ch && !vols && !libres) return fmtCount(ch, 'chapitre', 'chapitres');
  if (vols && !ch && !libres) return fmtCount(vols, 'tome', 'tomes');
  if (libres && !ch && !vols) return fmtCount(libres, 'document', 'documents');
  return fmtCount(ch + vols + libres, 'lecture', 'lectures');
}
/* Une serie sans le moindre episode ne se regarde pas: elle ne vit que dans
   l'onglet de lecture. L'ecarter des rangees et de la liste des series evite
   une vignette qui promet une video dont il n'existe aucun fichier. */
/* Une oeuvre qui n'a que des edits se regarde quand meme: elle reste dans la
   liste des series. Celle qui a des scans, elle, vit deja dans l'onglet de
   lecture — l'y montrer deux fois n'aiderait personne. */
function hasVideo(a){ return a.episodes.length > 0 || (a.edits.length > 0 && !hasReading(a)); }
function videoSeries(){ return S.animes.filter(hasVideo); }

/** Section d'une collection de scans: grille de chapitres, couverture = 1re page. */
function scanSectionHTML(a, g){
  return '<section class="docsec">' +
    '<div class="row-head"><h2>' + esc(g.label) + '</h2>' +
      '<span class="cnt">' + fmtCount(g.chapters.length,'chapitre','chapitres') +
      ' · ' + fmtCount(g.pageCount,'page','pages') + '</span></div>' +
    '<div class="volgrid">' + g.chapters.map(c => chapCardHTML(a, g, c)).join('') + '</div>' +
  '</section>';
}
function chapSpec(a, g, c){ return a.key + '|' + g.key + '|' + c.key; }
function chapCardHTML(a, g, c){
  const spec = chapSpec(a, g, c);
  const seen = getScanPos(spec);
  const pct  = seen ? Math.min(100, (seen.p + 1) / c.pages.length * 100) : 0;
  const done = pct > 96;
  return '<button class="volc" data-scan="' + esc(spec) + '">' +
    '<span class="vcover scan">' +
      '<img data-cover="' + esc(spec) + '" alt="">' +
      '<span class="vfmt">' + c.pages.length + ' p.</span>' +
      (done ? '<span class="vdone">Lu</span>' : '') +
      (pct > 0 && !done ? '<span class="bar"><i style="width:' + pct.toFixed(1) + '%"></i></span>' : '') +
    '</span>' +
    '<span class="vmeta"><b>' + esc(c.title) + '</b>' +
      '<em>' + (seen != null && !done ? 'page ' + (seen.p + 1) + ' / ' + c.pages.length : fmtCount(c.pages.length,'page','pages')) + '</em>' +
    '</span></button>';
}
function findChapter(spec){
  const [aKey, gKey, cKey] = String(spec).split('|');
  const a = S.byKey.get(aKey);
  if (!a) return null;
  const g = a.scanGroups.find(x => x.key === gKey);
  if (!g) return null;
  const i = g.chapters.findIndex(x => x.key === cKey);
  return i < 0 ? null : { a, g, c: g.chapters[i], index: i };
}
/** Page dédiée: une série précise, ou l'index de toutes celles qui ont des documents. */
function renderDocs(key){
  const view = $('#view-docs'); view.hidden = false;
  const a = key ? S.byKey.get(key) : null;

  if (!a){
    const list = sortReading(S.animes.filter(hasReading), S.filter.docSort);
    view.innerHTML = '<div class="pagehead split">' +
        '<div class="ph-tx"><h1>' + esc(docsLabel()) + '</h1>' +
        '<p>' + fmtCount(list.length, 'série', 'séries') + ' avec des documents à lire</p></div>' +
        (list.length > 1 ? filterBarHTML('docSort', DOC_SORTS) : '') +
      '</div>' +
      (list.length
        ? '<div class="gridview posters">' + list.map(docPosterHTML).join('') + '</div>'
        : '<div class="empty"><div class="big">📚</div><b>Aucun document</b>Range des PDF, EPUB ou Markdown dans un dossier de série.</div>');
    wireFilters(view, () => { renderDocs(null); hydrate(); });
    return;
  }

  const initials = a.title.split(/\s+/).slice(0,2).map(w => w[0]).join('').toUpperCase();
  view.innerHTML =
    '<div class="dhero">' +
      '<div class="dhero-bg">' + artTag(a, true) + '</div>' +
      // toute serie a desormais une fiche, y compris celle qui n'a que des
      // scans: le retour y remonte plutot qu'a l'index des lectures.
      '<button class="backbtn" data-anime="' + esc(a.key) + '">‹ ' + esc(a.title) + '</button>' +
      '<div class="dtop">' +
        '<div class="dposter">' + (a.art ? artTag(a) :
          '<div class="ph ph-initiales">' + esc(initials) + '</div>') + '</div>' +
        '<div class="dinfo">' +
          '<h1>' + esc(readingLabels(a).join(' · ')) + '</h1>' +
          '<div class="dstats"><span>' + esc(a.title) + '</span><span class="sep"></span>' +
            '<span>' + esc(compteLectures(a)) + '</span></div>' +
          descHTML(a) +
          noteBoxHTML(a) +
        '</div>' +
      '</div>' +
    '</div>' +
    a.docGroups.map(g => docSectionHTML(a, g)).join('') +
    a.scanGroups.map(g => scanSectionHTML(a, g)).join('');

  wireFormatSwitches(view, a, key);
  hydratePeeks(view);
  hydrateCovers(view);
}
function docPosterHTML(a){
  const initials = a.title.split(/\s+/).slice(0,2).map(w => w[0]).join('').toUpperCase();
  return '<div class="tile poster" tabindex="0" role="link" data-docs="' + esc(a.key) + '">' +
    '<div class="th"><div class="ph">' + esc(initials) + '</div>' +
      artTag(a) +
      '<div class="veil"></div>' +
      '<div class="tags">' + (a.docGroups[0] ? a.docGroups[0].formats : ['scan'])
          .map(e => '<span class="tag">' + esc(e.toUpperCase()) + '</span>').join('') + '</div>' +
      noteMarkHTML(a) +
    '</div>' +
    '<div class="tbody"><div class="tname">' + esc(a.title) + '</div>' +
      '<div class="tmeta">' + esc(readingLabels(a).join(' · ')) + '<span class="sep"></span>' +
      esc(compteLectures(a)) + '</div></div></div>';
}
/** Le changement de format ne redessine que la page documents, sans bouger la vue. */
function wireFormatSwitches(view, a, key){
  $$('[data-fmt]', view).forEach(b => b.addEventListener('click', () => {
    store.set('fmt.' + a.key + '.' + b.dataset.group, b.dataset.fmt);
    const y = window.scrollY;
    renderDocs(key);
    hydrate();
    window.scrollTo(0, y);
  }));
}

/** Section d'une collection: en-tête, sélecteur de format, grille de tomes. */
function docSectionHTML(a, g){
  const fmt = pickFormat(a, g);
  const cards = g.volumes.map(v => volCardHTML(a, g, v, fmt)).join('');
  const others = g.loose.map(d => looseCardHTML(a, d)).join('');
  const count = g.volumes.length
    ? fmtCount(g.volumes.length, 'tome', 'tomes') + (g.loose.length ? ' + ' + g.loose.length : '')
    : fmtCount(g.loose.length, 'fichier', 'fichiers');

  return '<section class="docsec">' +
    '<div class="row-head">' +
      '<h2>' + esc(g.label) + '</h2><span class="cnt">' + esc(count) + '</span>' +
      (g.formats.length > 1 ? '<div class="fmtsw">' + g.formats.map(e =>
        '<button data-fmt="' + esc(e) + '" data-group="' + esc(g.key) + '"' +
        (e === fmt ? ' class="on"' : '') + '>' + esc(e.toUpperCase()) + '</button>').join('') + '</div>' : '') +
    '</div>' +
    '<div class="volgrid">' + cards + others + '</div>' +
  '</section>';
}
function pickFormat(a, g){
  const saved = store.get('fmt.' + a.key + '.' + g.key, null);
  return g.formats.includes(saved) ? saved : g.formats[0];
}

/** Couverture de tome: jaquette de la série floutée, teintée par numéro de volume. */
function volCardHTML(a, g, v, fmt){
  const doc  = v.byExt[fmt] || v.byExt[g.formats.find(e => v.byExt[e])];
  const has  = !!v.byExt[fmt];
  const peek = v.byExt.md || v.byExt.txt;         // le texte du tome, quel que soit le format affiché
  const hue  = (v.vol * 47) % 360;
  return '<button class="volc" data-doc="' + esc(doc.rel) + '">' +
    '<span class="vcover" style="--h:' + hue + '">' +
      artTag(a) +
      '<span class="vtint"></span>' +
      '<span class="vseries">' + esc(a.title) + '</span>' +
      '<span class="vn">' + v.vol + '</span>' +
      '<span class="vword">Volume</span>' +
      '<span class="vfmt' + (has ? '' : ' alt') + '">' + esc(doc.ext.toUpperCase()) + '</span>' +
    '</span>' +
    '<span class="vmeta"><b>' + esc(v.title) + '</b>' +
      '<em' + (peek ? ' data-peek="' + esc(peek.rel) + '"' : '') + '>' + fmtSize(doc.size) + '</em></span>' +
  '</button>';
}
function looseCardHTML(a, d){
  return '<button class="volc" data-doc="' + esc(d.rel) + '">' +
    '<span class="vcover" style="--h:210">' +
      artTag(a) +
      '<span class="vtint"></span>' +
      '<span class="vseries">' + esc(a.title) + '</span>' +
      '<span class="vn small">' + esc(d.ext.toUpperCase()) + '</span>' +
      '<span class="vfmt">' + fmtSize(d.size) + '</span>' +
    '</span>' +
    '<span class="vmeta"><b>' + esc(d.title) + '</b><em></em></span>' +
  '</button>';
}

/* Aperçu textuel: on ne lit que le début du fichier Markdown du tome. */
function firstProse(text){
  const lines = String(text).replace(/\r\n?/g, '\n').split('\n');
  let head = '';
  for (const raw of lines){
    const l = raw.trim();
    if (!l || /^[-*_=]{3,}$/.test(l)) continue;
    const h = l.match(/^#{1,6}\s+(.*)$/);
    if (h){ head = h[1].replace(/[*_`#]/g, '').trim(); continue; }
    const body = l.replace(/^&gt;\s*|^>\s*/, '').replace(/[*_`]/g, '').trim();
    if (body.length < 25) continue;
    return { head, body: body.slice(0, 160) };
  }
  return { head, body: '' };
}
async function peekDoc(rel){
  const cached = store.get('pk.' + rel, null);
  if (cached) return cached;
  const hit = findDoc(rel);
  if (!hit) return null;
  let text = '';
  try {
    const f = await fileOf(hit.doc);
    if (f) text = await f.slice(0, 6000).text();
    else if (hit.doc.ref && hit.doc.ref.kind === 'url'){
      const r = await fetch(hit.doc.ref.url, { headers:{ Range:'bytes=0-5999' } });
      text = await r.text();
    }
  } catch(e){ return null; }
  if (!text) return null;
  const snip = firstProse(text);
  store.set('pk.' + rel, snip);
  return snip;
}
/** Remplit les aperçus, quatre fichiers à la fois. */
async function hydratePeeks(root){
  const targets = $$('[data-peek]', root).filter(el => !el.dataset.peeked);
  targets.forEach(el => { el.dataset.peeked = '1'; });
  let i = 0;
  const worker = async () => {
    while (i < targets.length){
      const el = targets[i++];
      const snip = await peekDoc(el.dataset.peek);
      if (!snip || (!snip.head && !snip.body)) continue;
      const size = el.textContent;
      if (snip.head) el.innerHTML = '<span class="pkhead">' + esc(snip.head) + '</span> · ' + esc(size);
      if (snip.body) el.closest('.volc').title = snip.body + '…';
    }
  };
  await Promise.all([worker(), worker(), worker(), worker()]);
}

function epHTML(e){
  const p = getProgress(e);
  const pct = p && p.d ? Math.min(100, p.t / p.d * 100) : 0;
  const left = p && p.d && !p.done && p.t > 20 ? ' · ' + fmtTime(p.d - p.t) + ' restantes' : '';
  const nom = (e.ep != null ? 'Épisode ' + e.ep + ', ' : '') + titreEpisode(e) +
              (p && p.done ? ', vu' : pct > 1 ? ', vu à ' + Math.round(pct) + ' %' : '');
  return '<div class="ep' + (p && p.done ? ' fini' : '') + '" role="button" tabindex="0" aria-label="' + esc(nom) + '" data-play="' + esc(e.rel) + '">' +
    '<div class="num">' + (e.ep != null ? esc(e.ep) : '•') + '</div>' +
    '<div class="epth' + classeSpoil(e) + '" data-thumb="' + esc(e.rel) + '">' +
      (pct > 0 ? '<div class="bar" style="z-index:2"><i style="width:' + pct.toFixed(1) + '%"></i></div>' : '') +
    '</div>' +
    '<div class="epinfo"><b>' + esc(titreEpisode(e)) + '</b>' +
      '<div class="sub">' + fmtSize(e.size) + '<span class="sep"></span><span class="mono">.' + esc(e.ext) + '</span>' +
      (e.play === 'ts' ? '<span class="chip ts">MPEG-TS</span>' : '') +
      (S.freshSet && S.freshSet.has(e.rel) && !(p && p.done) ? '<span class="chip new">Nouveau</span>' : '') +
      (p && p.done ? '<span class="chip">Vu</span>' : '') + esc(left) + '</div>' +
    '</div>' +
    rateHTML('e:' + e.rel) +
    '<div class="go"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg></div>' +
    '</div>';
}

/* ------------------------------------------------- listes / recherche */
/**
 * Cherche à la fois dans les catégories et dans les séries.
 * Taper « action » remonte donc la catégorie Action avec tout ce qu'elle contient.
 * Les épisodes ne sont pas cherchés: ils portent tous le même nom.
 */
/* ------------------------------------------------ recherche tolerante
 * Accents et majuscules ignores, fautes de frappe tolerees (une lettre sur un
 * mot court, deux sur un long), debut de mot accepte (« shing »), et l'on
 * cherche aussi dans les categories et la description: « attaque des titans »
 * trouve Shingeki no Kyojin par les « Titans » de son resume. Le titre compte
 * plus que la description; les resultats sont ranges par pertinence.
 */
const MOTS_VIDES = new Set(['de','des','du','la','le','les','l','d','un','une','et','a','au','aux','en',
                            'the','of','an','and','in','on']);
function normaliserTexte(t){
  return String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ').trim();
}
/* Deux lettres inversees (« tnesei ») comptent pour une faute, pas deux:
   c'est la faute de frappe la plus courante (distance de Damerau). */
function distanceEdition(a, b, max){
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let avant = null, prec = Array.from({ length: b.length + 1 }, (_, k) => k);
  for (let i = 1; i <= a.length; i++){
    const cour = [i];
    let mini = i;
    for (let k = 1; k <= b.length; k++){
      let v = Math.min(prec[k] + 1, cour[k - 1] + 1, prec[k - 1] + (a[i - 1] === b[k - 1] ? 0 : 1));
      if (avant && k > 1 && a[i - 1] === b[k - 2] && a[i - 2] === b[k - 1]) v = Math.min(v, avant[k - 2] + 1);
      cour[k] = v;
      if (v < mini) mini = v;
    }
    if (mini > max) return max + 1;
    avant = prec; prec = cour;
  }
  return prec[b.length];
}
/** Ce que vaut un mot cherche face aux mots d'un texte: 1 exact, moins si approche, 0 sinon. */
function accordMot(jeton, mots){
  let meilleur = 0;
  const tol = jeton.length >= 7 ? 2 : jeton.length >= 4 ? 1 : 0;
  for (const m of mots){
    if (m === jeton) return 1;
    if (jeton.length >= 3 && m.startsWith(jeton)) meilleur = Math.max(meilleur, .9);
    else if (jeton.length >= 4 && m.includes(jeton)) meilleur = Math.max(meilleur, .7);
    else if (tol && distanceEdition(jeton, m, tol) <= tol) meilleur = Math.max(meilleur, .75);
  }
  return meilleur;
}
function searchLibrary(q){
  const brut = normaliserTexte(q);
  if (!brut) return { cats: [], series: [] };
  const jetons = brut.split(' ').filter(m => m && !MOTS_VIDES.has(m));
  if (!jetons.length) jetons.push(...brut.split(' '));
  const besoin = Math.ceil(jetons.length / 2);

  const byCat = new Map();
  for (const a of S.animes) for (const c of catsOf(a.key)){
    const nc = normaliserTexte(c), mots = nc.split(' ');
    if (!nc.includes(brut) && !jetons.every(j => accordMot(j, mots) >= .75)) continue;
    if (!byCat.has(c)) byCat.set(c, []);
    byCat.get(c).push(a);
  }
  const cats = [...byCat.entries()]
    .map(([label, items]) => ({ label, items }))
    .sort((x,y) => y.items.length - x.items.length || naturalCompare(x.label, y.label));

  const trouves = [];
  for (const a of S.animes){
    const titre = normaliserTexte(a.title + ' ' + a.key);
    const champs = [
      [3, titre.split(' ')],
      [1.5, normaliserTexte(catsOf(a.key).join(' ') + ' ' + [a.lang, a.subs, a.quality].filter(Boolean).join(' ')).split(' ')],
      [1, normaliserTexte(descOf(a.key)).split(' ')]
    ];
    let score = titre.includes(brut) ? 10 : 0, accordes = 0;
    // les mots colles ou decoupes autrement: « shingekinokyojin », « mushokutensei »
    const colle = brut.replace(/ /g, '');
    if (!score && colle.length >= 5 && titre.replace(/ /g, '').includes(colle)) score = 10;
    for (const j of jetons){
      let mieux = 0;
      for (const [poids, mots] of champs) mieux = Math.max(mieux, poids * accordMot(j, mots));
      if (mieux > 0){ accordes++; score += mieux; }
    }
    if (score >= 10 || accordes >= besoin) trouves.push({ a, score });
  }
  trouves.sort((x, y) => y.score - x.score || naturalCompare(x.a.title, y.a.title));
  return { cats, series: trouves.map(t => t.a), episodes: episodesParTitre(jetons, brut) };
}
/* Les episodes par leur titre (« la lettre de Roxy »), avec la meme
   tolerance. Pas ceux qui n'ont qu'un numero, ni ceux dont l'anti-spoiler
   cache le titre: le resultat le devoilerait. */
const EPISODES_TROUVES_MAX = 24;
function episodesParTitre(jetons, brut){
  if (brut.length < 3) return [];
  const l = [];
  for (const a of S.animes) for (const e of a.episodes){
    if (!e.title || /^Épisode\s/.test(e.title) || titreEpisode(e) !== e.title) continue;
    const t = normaliserTexte(e.title), mots = t.split(' ');
    let score = t.includes(brut) ? 10 : 0, ok = true;
    for (const j of jetons){
      const v = accordMot(j, mots);
      if (v < .75){ ok = false; break; }
      score += v;
    }
    if (ok || score >= 10) l.push({ e, score });
  }
  l.sort((x, y) => y.score - x.score || naturalCompare(x.e.anime, y.e.anime) || x.e.idx - y.e.idx);
  return l.slice(0, EPISODES_TROUVES_MAX).map(x => x.e);
}
/* Rien trouve: le titre le plus proche de ce qui a ete tape, s'il l'est
   assez (une faute sur trois lettres au plus). */
function tuVoulaisDire(q){
  const brut = normaliserTexte(q);
  if (brut.length < 3) return null;
  let best = null;
  for (const a of S.animes){
    for (const nom of [a.title, a.key]){
      const n = normaliserTexte(nom);
      const max = Math.max(1, Math.floor(brut.length / 3));
      const d = Math.min(distanceEdition(brut, n, max), distanceEdition(brut, n.slice(0, brut.length), max));
      if (d <= max && (!best || d < best.d)) best = { a, d };
    }
  }
  return best && best.a;
}

/* ------------------------------------------------- filtres séries --- */
/* Onze séries et cinq cents épisodes: l'ordre alphabétique seul ne suffit plus.
   Les choix vivent en mémoire — ils survivent à la navigation, pas au rechargement. */
const SORTS = [
  ['note',    'Note'],
  ['az',      'A → Z'],
  ['recent',  'Ajout récent'],
  ['watched', 'Vu récemment'],
  ['eps',     'Nombre d’épisodes'],
  ['size',    'Taille']
];
function lastWatched(a){
  let at = 0;
  for (const e of a.episodes){ const p = getProgress(e); if (p && p.at > at) at = p.at; }
  return at;
}
function addedAt(a){
  let at = 0;
  for (const e of a.episodes) if (e.added > at) at = e.added;
  return at;
}
function sortSeries(list, sort, lastOf){
  const l = list.slice();
  if (sort === 'recent')  return l.sort((x,y) => addedAt(y) - addedAt(x) || naturalCompare(x.title,y.title));
  if (sort === 'watched') return l.sort((x,y) => lastOf(y) - lastOf(x) || naturalCompare(x.title,y.title));
  if (sort === 'eps')     return l.sort((x,y) => y.episodes.length - x.episodes.length || naturalCompare(x.title,y.title));
  if (sort === 'size')    return l.sort((x,y) => y.size - x.size || naturalCompare(x.title,y.title));
  if (sort === 'note')    return l.sort((x,y) => noteTri(y) - noteTri(x) || naturalCompare(x.title,y.title));
  return l.sort((x,y) => naturalCompare(x.title, y.title));
}
/* Les lectures se trient elles aussi, et pas selon les memes criteres qu'une
   serie a regarder: ni taille ni nombre d'episodes, mais des chapitres et une
   derniere page ouverte. La barre prend donc son champ et sa liste. */
const DOC_SORTS = [
  ['note',     'Note'],
  ['az',       'A → Z'],
  ['recent',   'Ajout récent'],
  ['read',     'Lu récemment'],
  ['chapters', 'Nombre de chapitres']
];
function lastRead(a){
  let at = 0;
  for (const d of a.docs){ const p = getReadPos(d.rel); if (p && p.at > at) at = p.at; }
  for (const g of a.scanGroups || []) for (const c of g.chapters){
    const p = getScanPos(chapSpec(a, g, c));
    if (p && p.at > at) at = p.at;
  }
  return at;
}
function sortReading(list, sort){
  const l = list.slice();
  if (sort === 'note')     return l.sort((x,y) => noteTri(y) - noteTri(x) || naturalCompare(x.title,y.title));
  if (sort === 'recent')   return l.sort((x,y) => (y.added||0) - (x.added||0) || naturalCompare(x.title,y.title));
  if (sort === 'read')     return l.sort((x,y) => lastRead(y) - lastRead(x) || naturalCompare(x.title,y.title));
  if (sort === 'chapters') return l.sort((x,y) => docsTotal(y) - docsTotal(x) || naturalCompare(x.title,y.title));
  return l.sort((x,y) => naturalCompare(x.title, y.title));
}
function filterBarHTML(champ, sorts){
  const courant = S.filter[champ];
  return '<div class="filters">' +
    '<label class="fsel"><span>Trier par</span><select data-f="' + esc(champ) + '">' +
      sorts.map(([val, txt]) =>
        '<option value="' + esc(val) + '"' + (val === courant ? ' selected' : '') + '>' +
        esc(txt) + '</option>').join('') +
    '</select></label></div>';
}
/* Sans « apres », on repeint la liste qu'on regarde: « Tout » reste « Tout »
   au lieu de retomber sur la liste des séries (S.view dit laquelle). */
function wireFilters(root, apres){
  $$('[data-f]', root).forEach(s => s.addEventListener('change', () => {
    S.filter[s.dataset.f] = s.value;
    if (apres) apres(); else { renderList(S.view === 'tout' ? 'tout' : 'all'); hydrate(); }
  }));
}

/* La page d'un episode: lui en haut, et les edits qui le montrent. On y
   arrive en touchant l'episode affiche sous l'oeuvre dans le fil d'edits. */
function renderEpisode(rel){
  const view = $('#view-list'); view.hidden = false;
  const ep = findEp(rel), a = ep && S.byKey.get(ep.anime);
  if (!ep || !a){ S.view = 'home'; view.hidden = true; return renderHome(); }
  const p = getProgress(ep), edits = editsDeLEpisode(ep);
  const LIRE = '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>';
  view.innerHTML =
    '<div class="pagehead epage">' +
      '<div><button class="backbtn" data-anime="' + esc(a.key) + '">‹ ' + esc(a.title) + '</button></div>' +
      '<div class="epage-haut">' +
        '<div class="epage-th' + classeSpoil(ep) + '" data-thumb="' + esc(ep.rel) + '"></div>' +
        '<div class="epage-info">' +
          '<div class="epage-k">' + esc(a.title + ' · ' + nomCourtEpisode(ep)) + '</div>' +
          '<h1>' + esc(titreEpisode(ep)) + '</h1>' +
          '<div class="epage-meta">' +
            (p && p.done ? '<span class="chip">Vu</span>' : p && p.t > 20 ? '<span class="chip">En cours</span>' : '') +
            rateHTML('e:' + ep.rel) + '</div>' +
          '<div class="hero-actions">' +
            '<button class="btn btn-light" data-play="' + esc(ep.rel) + '">' + LIRE + 'Lecture</button>' +
            (typeof boutonHorsLigneHTML === 'function' ? boutonHorsLigneHTML(ep) : '') +
            (edits.length ? '<button class="btn btn-ghost" data-edits-ep="' + esc(ep.rel) + '">' + '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>' +
              fmtCount(edits.length, 'edit', 'edits') + ' de l’épisode</button>' : '') +
          '</div>' +
        '</div>' +
      '</div>' +
    '</div>' +
    // pas encore vu: le nombre seulement — un titre tire du nom du fichier peut gacher la surprise
    (edits.length && !episodeDebloque(ep)
      ? '<div class="empty"><b>' + fmtCount(edits.length, 'edit attend', 'edits attendent') + ' cet épisode</b>' +
          'Ils racontent l’épisode : regarde-le d’abord, ou ouvre-les quand même avec le bouton du haut.</div>'
      : edits.length
      ? '<section class="searchsec"><div class="row-head"><h2>Edits de cet épisode</h2><span class="cnt">' +
          fmtCount(edits.length, 'edit', 'edits') + '</span></div><div class="ep-edits">' +
          edits.map(x => '<button class="ep-edit" data-edits-ep="' + esc(ep.rel) + '" data-depuis="' + esc(x.rel) + '">' +
            LIRE + esc(x.title) + '</button>').join('') + '</div></section>'
      : '<div class="empty"><b>' + (peutReperer() ? 'Aucun edit rangé sur cet épisode' : 'Pas encore d’edits pour cet épisode') + '</b>' +
          (peutReperer() && a.edits.length ? 'Range les edits par épisode dans Paramètres › Administration.' : '') + '</div>');
}

/* La saison ouverte par defaut sur la fiche d'une serie: celle ou l'on en
   est. Le dernier episode regarde, ou celui qui le suit s'il est fini; la
   premiere saison si l'on n'a rien commence, ou si tout est vu. */
function saisonEnCours(a){
  let dernier = null, at = 0;
  for (const e of a.episodes){ const p = getProgress(e); if (p && p.at > at){ at = p.at; dernier = e; } }
  if (!dernier) return a.seasonList[0].key;
  const p = getProgress(dernier);
  const cible = p.done ? a.episodes.find(e => e.idx > dernier.idx && !(getProgress(e) || {}).done) : dernier;
  return cible ? cible.seasonKey : a.seasonList[0].key;
}

function renderList(kind){

  const view = $('#view-list'); view.hidden = false;

  if (kind === 'search'){
    const { cats, series, episodes } = searchLibrary(S.query);
    const bits = [];
    if (cats.length)   bits.push(fmtCount(cats.length, 'catégorie', 'catégories'));
    if (series.length) bits.push(fmtCount(series.length, 'série', 'séries'));
    if (episodes.length) bits.push(fmtCount(episodes.length, 'épisode', 'épisodes'));
    const rien = !cats.length && !series.length && !episodes.length;
    const proche = rien ? tuVoulaisDire(S.query) : null;

    const section = (head, items) =>
      '<section class="searchsec"><div class="row-head">' + head +
        '<span class="cnt">' + fmtCount(items.length,'série','séries') + '</span></div>' +
        '<div class="gridview posters">' + items.map(a => posterHTML(a)).join('') + '</div></section>';

    view.innerHTML = '<div class="pagehead"><h1>Résultats pour « ' + esc(S.query) + ' »</h1>' +
      '<p>' + esc(bits.join(' · ') || 'aucun titre') + '</p></div>' +
      cats.map(c => section('<span class="catlabel">Catégorie</span><h2>' + esc(c.label) + '</h2>', c.items)).join('') +
      (series.length ? section('<h2>Séries</h2>', series) : '') +
      (episodes.length ? '<section class="searchsec"><div class="row-head"><h2>Épisodes</h2><span class="cnt">' +
          fmtCount(episodes.length, 'épisode', 'épisodes') + '</span></div>' +
          '<div class="gridview">' + episodes.map(tileHTML).join('') + '</div></section>' : '') +
      (rien
        ? '<div class="empty" data-sans-titre>' + LOUPE_VIDE + '<b>Aucun titre pour « ' + esc(S.query) + ' »</b>' +
            (proche ? 'Tu voulais dire <button class="lien-proche" data-anime="' + esc(proche.key) + '">' + esc(proche.title) + '</button> ?'
                    : 'Vérifie l’orthographe, ou essaie un mot plus court, un nom de série ou de catégorie.') +
            '<button class="btn btn-ghost vider" data-vider-recherche>Effacer la recherche</button></div>' : '') +
      // les repliques arrivent apres (lecture des sous-titres, ou reponse du partage)
      '<section class="searchsec" id="replSec" hidden></section>';
    if (typeof remplirRepliques === 'function') remplirRepliques(S.query);
    return;
  }
  /* « Tout » ne trie rien: les séries à regarder, les collections de scans et
     les recueils de documents cohabitent. Chaque vignette sait déjà où elle
     mène — posterHTML pose data-anime sur ce qui se regarde et data-docs sur ce
     qui se lit — donc un clic tombe sur la bonne page sans rien de plus ici. */
  const tout = kind === 'tout';
  const list = sortSeries(tout ? S.animes : videoSeries(), S.filter.sort, lastWatched);
  const nEp   = list.reduce((n,a) => n + a.episodes.length, 0);
  const nLect = tout ? list.filter(hasReading).length : 0;
  const bouts = [fmtCount(list.length,'série','séries')];
  if (nEp)   bouts.push(fmtCount(nEp,'épisode','épisodes'));
  if (nLect) bouts.push(fmtCount(nLect,'à lire','à lire'));
  const sub = bouts.join(' · ');
  view.innerHTML =
    '<div class="pagehead split">' +
      '<div class="ph-tx"><h1>' + (tout ? 'Tout' : 'Toutes les séries') +
        '</h1><p>' + esc(sub) + '</p></div>' +
      filterBarHTML('sort', SORTS) +
    '</div>' +
    (list.length
      ? '<div class="gridview posters">' + list.map(a => posterHTML(a)).join('') + '</div>'
      : '<div class="empty">' + LOUPE_VIDE + '<b>Rien à montrer ici</b>Aucune série dans cette liste pour l’instant.</div>');
  wireFilters(view);
}

/* ------------------------------------------------------ interactions */
/* Le bouton Retour d'une fiche: la liste, la recherche ou le fil d'edits
   d'ou elle a ete ouverte (S.origine, a sa position), sinon l'accueil. */
function libelleRetour(){
  const o = S.origine;
  if (!o) return 'Accueil';
  if (o.fil) return 'Fil des edits';
  if (o.query) return 'Résultats';
  return { all: 'Toutes les séries', tout: 'Tout', docs: docsLabel() }[o.view] || 'Retour';
}
/* L'etat vide: une loupe dessinee comme celle de la recherche (l'emoji
   changeait d'un telephone a l'autre, et se lisait « loupe inclinee »). */
const LOUPE_VIDE = '<div class="big" aria-hidden="true"><svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
  'stroke-width="1.6" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg></div>';
document.addEventListener('click', (ev) => {
  if (!ev.target.closest('[data-vider-recherche]')) return;
  S.query = ''; const q = $('#q'); q.value = ''; render(); q.focus();
});
document.addEventListener('click', (ev) => {
  const t = ev.target.closest('[data-ep-page],[data-edits-ep],[data-rate-n],[data-forget],[data-fav],[data-play],[data-anime],[data-go],[data-retour],[data-rail],[data-doc],[data-docs],[data-scan],[data-edits],[data-edits-tous]');
  if (!t) return;
  if (t.dataset.retour !== undefined){
    // l'historique sait y revenir (18-retour.js), position comprise
    if (S.origine && history.state && history.state.netflox) history.back();
    else { S.view = 'home'; S.query = ''; $('#q').value = ''; render(); scrollTo(0, 0); }
    return;
  }
  // la page d'un episode (depuis le fil d'edits), et le fil des edits d'un episode
  if (t.dataset.epPage){
    const depuisFil = quitterFilPourFiche();
    S.view = 'episode'; S.epRel = t.dataset.epPage; S.query = ''; $('#q').value = '';
    if (depuisFil) S.origine = depuisFil;
    render(); scrollTo(0, 0); return;
  }
  if (t.dataset.editsEp){ openEditsEpisode(t.dataset.editsEp, t.dataset.depuis); return; }

  // les etoiles vivent dans une ligne d'episode, elle-meme cliquable: la note
  // se pose sans lancer la lecture
  if (t.dataset.rateN !== undefined){
    ev.preventDefault(); ev.stopPropagation();
    poserNote(t);
    return;
  }
  if (t.dataset.forget !== undefined){
    ev.preventDefault(); ev.stopPropagation();
    const gone = forgetResume(t.dataset.forget);
    if (gone){
      const a = S.byKey.get(gone.key);
      toastAction('Avancement de ' + (a ? a.title : gone.key) + ' oublié',
                  'Annuler', () => { undoForget(); render(); });
    }
    render();
    return;
  }
  if (t.dataset.fav !== undefined){
    ev.preventDefault(); ev.stopPropagation();
    const key = t.dataset.fav;
    setFav(key, !isFav(key));
    // sur la fiche: seulement le bouton (refaire la fiche, c'etait des milliers d'elements)
    if (S.view === 'anime' && !S.query && t.matches('.fav')){ t.outerHTML = favButtonHTML(key); paintNav(); }
    else render();
    return;
  }
  if (t.dataset.rail){
    const rail = t.parentElement.querySelector('.rail');
    rail.scrollBy({ left: parseInt(t.dataset.rail,10) * (rail.clientWidth * 0.82), behavior:'smooth' });
    return;
  }
  if (t.dataset.play) { const e = findEp(t.dataset.play); if (e) openPlayer(e); return; }
  if (t.dataset.doc)  { openDoc(t.dataset.doc); return; }
  if (t.dataset.scan) { openScan(t.dataset.scan); return; }
  if (t.dataset.edits){ openEdits(t.dataset.edits); return; }
  if (t.dataset.editsTous !== undefined){ openEditsTous(); return; }
  if (t.dataset.docs !== undefined){
    S.view = 'docs'; S.docKey = t.dataset.docs || null;
    S.query = ''; $('#q').value = '';
    render(); window.scrollTo(0, 0); return;
  }
  if (t.dataset.anime){
    const depuisFil = quitterFilPourFiche();   // le nom de l'œuvre, cliqué depuis le fil
    const aller = () => {
      S.view = 'anime'; S.animeKey = t.dataset.anime; S.seasonKey = null;
      S.query = ''; $('#q').value = '';
      if (depuisFil) S.origine = depuisFil;
      render(); window.scrollTo(0,0);
    };
    if (!depuisFil && t.matches('.tile.poster')) versLaFiche(t, aller); else aller();
    return;
  }
  if (t.dataset.go)   { S.view = t.dataset.go; S.query = ''; $('#q').value = ''; render(); window.scrollTo(0,0); }
});
/* L'affiche cliquee grandit et devient celle de la fiche (View Transitions,
   qu'ont Chrome, Edge, Opera et le WebView2 de l'app). Le reste de la page se
   fond de l'une a l'autre. Sans l'API, sans affiche chargee, ou quand le
   systeme demande moins d'animations: la fiche s'affiche tout de suite. */
function versLaFiche(tuile, faire){
  const img = tuile.querySelector('img[data-art]');
  const sobre = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!document.startViewTransition || !img || !img.complete || !img.naturalWidth || sobre || document.hidden){ faire(); return; }
  img.style.viewTransitionName = 'affiche';
  let cible = null;
  const vt = document.startViewTransition(() => {
    img.style.viewTransitionName = '';
    faire();
    cible = document.querySelector('#view-anime .dposter img');
    if (cible) cible.style.viewTransitionName = 'affiche';
  });
  vt.finished.finally(() => { if (cible) cible.style.viewTransitionName = ''; });
}
/* Depuis le fil d'edits, le nom de l'oeuvre ou l'episode mene a sa page; le
   retour du telephone ramene au fil, au meme endroit (edGarder). Renvoie
   l'origine a poser sur la fiche, ou null hors du fil. */
function quitterFilPourFiche(){
  if (ED.hidden) return null;
  edGarder();
  closeEdits();
  return { fil: true, view: S.view, query: S.query, animeKey: S.animeKey, epRel: S.epRel,
           seasonKey: S.seasonKey, docKey: S.docKey, y: scrollY };
}
/* Les tuiles se disent lien (vers une fiche) ou bouton (lecture): Entree
   les ouvre, et Espace aussi pour celles qui se disent bouton. */
document.addEventListener('keydown', (ev) => {
  if (typeof unCalqueOuvert === 'function' && unCalqueOuvert()) return;   // un ecran par-dessus: la page dessous ne repond pas
  const bouton = ev.key === ' ' && ev.target.matches('[role=button]:is(.tile,.ep)');
  if ((ev.key === 'Enter' && ev.target.matches('.tile,.ep')) || bouton){ ev.target.click(); ev.preventDefault(); }
});
function findEp(rel){
  return S.epParRel.get(rel) || null;
}
/**
 * Rangées horizontales.
 * La molette verticale n'est JAMAIS détournée: elle fait monter/descendre la page,
 * même au-dessus d'un épisode. Pour se déplacer dans une rangée: les flèches,
 * un cliqué-glissé, Maj+molette, ou un geste horizontal de pavé tactile.
 */
function wireRows(root){
  $$('.rail', root).forEach(rail => {
    rail.addEventListener('wheel', (ev) => {
      if (!ev.shiftKey) return;                       // sinon: défilement vertical normal
      if (rail.scrollWidth <= rail.clientWidth) return;
      ev.preventDefault();
      rail.scrollBy({ left: (ev.deltaY || ev.deltaX) * 1.2 });
    }, { passive:false });

    // cliqué-glissé horizontal, sans déclencher la lecture au relâchement
    let drag = null;
    rail.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0 || ev.pointerType === 'touch') return;
      drag = { x: ev.clientX, left: rail.scrollLeft, moved: false, id: ev.pointerId };
    });
    rail.addEventListener('pointermove', (ev) => {
      if (!drag || drag.id !== ev.pointerId) return;
      const dx = ev.clientX - drag.x;
      if (!drag.moved){
        if (Math.abs(dx) < 6) return;
        drag.moved = true;
        rail.classList.add('dragging');
        rail.style.scrollBehavior = 'auto';
        try { rail.setPointerCapture(ev.pointerId); } catch(e){}
      }
      rail.scrollLeft = drag.left - dx;
    });
    const endDrag = () => {
      if (!drag) return;
      const moved = drag.moved;
      try { rail.releasePointerCapture(drag.id); } catch(e){}
      drag = null;
      rail.classList.remove('dragging');
      rail.style.scrollBehavior = '';
      if (moved){ rail.dataset.dragged = '1'; setTimeout(() => delete rail.dataset.dragged, 0); }
    };
    rail.addEventListener('pointerup', endDrag);
    rail.addEventListener('pointercancel', endDrag);
    rail.addEventListener('click', (ev) => {
      if (rail.dataset.dragged){ ev.preventDefault(); ev.stopPropagation(); }
    }, true);

    rail.addEventListener('scroll', () => paintArrows(rail), { passive:true });
    paintArrows(rail);
  });
}
/** Masque la flèche d'un côté quand la rangée y est déjà au bout. */
function paintArrows(rail){
  const wrap = rail.parentElement;
  if (!wrap) return;
  const l = wrap.querySelector('.rail-btn.l'), r = wrap.querySelector('.rail-btn.r');
  const max = rail.scrollWidth - rail.clientWidth;
  if (l) l.disabled = rail.scrollLeft <= 2;
  if (r) r.disabled = max <= 2 || rail.scrollLeft >= max - 2;
}
addEventListener('resize', () => $$('.rail').forEach(paintArrows));
/* La recherche attend une courte pause dans la frappe: chaque lettre
   reconstruisait toute la vue sur quelques milliers de videos. Vider le
   champ, lui, ramene tout de suite. Au declenchement on relit le champ: un
   clic entre-temps a pu le vider et changer de page. */
let rechercheT = 0;
$('#q').addEventListener('input', (ev) => {
  clearTimeout(rechercheT);
  const lancer = () => {
    const q = $('#q').value.trim();
    if (q === S.query) return;
    S.query = q;
    if (typeof nouvelleRechercheRepliques === 'function') nouvelleRechercheRepliques();
    render();
  };
  if (!ev.target.value.trim()) lancer();
  else rechercheT = setTimeout(lancer, 180);
});
function refresh(){
  if (S.mode === 'fs')        return scan();
  if (S.mode === 'http')      return autoDetect();
  return pickFolder();
}
$('#btnRefresh').addEventListener('click', refresh);
$('#btnFolder').addEventListener('click', pickFolder);
$('#btnPick').addEventListener('click', pickFolder);
addEventListener('scroll', () => $('#topbar').classList.toggle('solid', scrollY > 40), { passive:true });
addEventListener('keydown', (ev) => {
  // Ctrl+R recharge la page: ce n'est pas un « R » de rescan
  if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.matches('input,textarea,select')) return;
  if ($('#player').hidden && $('#reader').hidden && $('#edits').hidden && $('#annoter').hidden && $('#scanview').hidden){

    if (ev.key === '/' ){ ev.preventDefault(); $('#q').focus(); }
    if (ev.key === 'r' || ev.key === 'R'){ if (S.mode === 'fs' || S.mode === 'http') refresh(); }
  }
});
/* Nouveaux épisodes: on rescanne quand l'onglet revient au premier plan.
   Pas a chaque fois: un scan local parcourt des dizaines de milliers de
   fichiers, et par le lien l'index n'est refait que toutes les 3 minutes.
   Jamais sous un lecteur, le fil, les scans ou l'annotation: l'ecran ouvert
   ramerait, ou sa video serait coupee. */
const RESCAN_RETOUR = 3 * 60e3;
let lastScan = Date.now();
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible') return;
  if (S.mode !== 'fs' && S.mode !== 'http') return;
  if (Date.now() - lastScan < RESCAN_RETOUR || unCalqueOuvert()) return;
  lastScan = Date.now();
  refresh();
});

/* « / » met le curseur dans la recherche: la barre le dit, avec une souris */
if (matchMedia('(hover:hover) and (pointer:fine)').matches){
  const q = $('#q'); if (q) { q.placeholder = 'Rechercher… (/)'; q.setAttribute('aria-keyshortcuts', '/'); }
}
/* drag & drop d'un dossier */
const drop = $('#drop');
/* Seulement des fichiers (pas un texte ou une image tiree de la page), jamais
   sur un lien de partage, et une bibliotheque deja chargee n'est remplacee
   qu'apres confirmation. */
const glisseDesFichiers = (ev) => !!(ev.dataTransfer && [...ev.dataTransfer.types].includes('Files')) && !S.shared;
['dragenter','dragover'].forEach(t => addEventListener(t, (ev) => {
  if (!glisseDesFichiers(ev)) return;
  ev.preventDefault(); drop && drop.classList.add('hot');
}));
['dragleave','drop'].forEach(t => addEventListener(t, (ev) => {
  if (!glisseDesFichiers(ev)) return;
  ev.preventDefault(); if (ev.type === 'dragleave' && ev.relatedTarget) return; drop && drop.classList.remove('hot');
}));
addEventListener('drop', async (ev) => {
  if (!glisseDesFichiers(ev)) return;
  ev.preventDefault();
  const entries = [...ev.dataTransfer.items].map(it => it.webkitGetAsEntry && it.webkitGetAsEntry()).filter(Boolean);
  if (!entries.length) return;
  const lire = async () => {
    const out = [];
    bar(20);
    for (const entry of entries){ S.rootName = entry.name; await readEntry(entry, [], out); }
    if (!out.length) return bar(0);
    S.mode = 'input'; S.pendingFiles = out.map(f => ({ ...f, path: f.path }));
    await scan();
  };
  if (S.animes.length) toastAction('Remplacer la bibliothèque par « ' + entries[0].name + ' » ?', 'Remplacer', lire);
  else lire();
});

$('#dirInput').addEventListener('change', async (ev) => {
  const list = [...ev.target.files];
  if (!list.length) return;
  S.mode = 'input';
  S.rootName = (list[0].webkitRelativePath || '').split('/')[0] || 'videos';
  S.pendingFiles = list.map(f => ({
    path: (f.webkitRelativePath || f.name).split('/').slice(1),
    size: f.size, lastModified: f.lastModified, ref: { kind:'file', file: f }
  }));
  await scan();
  toast('Astuce : utilise Chrome ou Edge pour que le dossier soit retrouvé tout seul au prochain lancement');
});

/* ------------------------------------------ vu / pas vu, a la main ---
 * Clic droit sur un episode (appui long sur un telephone): le marquer vu ou
 * non vu, ou tout marquer vu jusqu'a lui. C'est aussi ce qui libere les edits
 * annotes sur un episode regarde ailleurs, ou quitte avant la fin.
 *
 * « Non vu » n'efface pas la position: il en pose une neuve, a zero. Effacee,
 * bibliotheque.json la rendrait au rechargement suivant; datee de maintenant,
 * c'est elle qui gagne la fusion, et le fichier la perd a sa reecriture.
 */
function marquerVu(eps, vu){
  const avant = eps.map(e => [e, getProgress(e)]);
  const at = Date.now();
  for (const e of eps){
    const p = getProgress(e);
    const d = p && p.d ? p.d : 1;      // jamais lance: la duree est inconnue, seule la fraction compte
    store.set(progressKey(e), vu ? { t: d, d, done: true, at } : { t: 0, d, done: false, at });
    touched(e.anime);
  }
  flushProgress();
  return avant;
}
function retablirVu(avant){
  const at = Date.now();
  for (const [e, p] of avant)
    store.set(progressKey(e), p ? Object.assign({}, p, { at }) : { t: 0, d: 1, done: false, at });
  avant.forEach(([e]) => touched(e.anime));
  flushProgress();
  rafraichirVue();
}
function rafraichirVue(){
  const y = scrollY;
  render();
  scrollTo(0, y);
}
const CTX = document.createElement('div');
CTX.className = 'ctx'; CTX.id = 'ctxMenu'; CTX.hidden = true; CTX.setAttribute('role', 'menu');
document.body.appendChild(CTX);
let ctxEp = null, ctxOuvert = 0;
function fermerCtx(){ CTX.hidden = true; ctxEp = null; }
const ICO_VU = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
const ICO_PASVU = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8.5"/><path d="M8.5 8.5l7 7"/></svg>';
const ICO_JUSQUE = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="m4 12.5 3.5 3.5L14 9.5"/><path d="m10.5 16 1 1L20 8.5"/></svg>';
const ICO_LIRE = '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>';
// Les marges de l'encoche et de la barre d'accueil (0 hors iPhone), lues sur
// une sonde: env() ne se lit pas directement en JS.
let sondeEncoche = null;
function margesSures(){
  if (!sondeEncoche){
    sondeEncoche = document.createElement('div');
    sondeEncoche.className = 'sonde-encoche';
    sondeEncoche.setAttribute('aria-hidden', 'true');
    document.body.appendChild(sondeEncoche);
  }
  const cs = getComputedStyle(sondeEncoche);
  return { t: parseFloat(cs.paddingTop) || 0, r: parseFloat(cs.paddingRight) || 0,
           b: parseFloat(cs.paddingBottom) || 0, l: parseFloat(cs.paddingLeft) || 0 };
}
function ouvrirCtx(e, x, y){
  const a = S.byKey.get(e.anime);
  const p = getProgress(e);
  const vu = !!(p && p.done);
  const avant = a ? a.episodes.filter(x => x.idx <= e.idx) : [e];
  const reste = avant.filter(x => { const q = getProgress(x); return !(q && q.done); }).length;
  const season = a && a.seasonList.length > 1 ? seasonLabel(e.seasonKey) + ' · ' : '';
  // ses edits, seulement s'il est vu: le menu ne contourne pas l'anti-spoiler
  const nEdits = episodeDebloque(e) ? editsDeLEpisode(e).length : 0;
  ctxEp = e;
  ctxOuvert = performance.now();
  CTX.innerHTML =
    '<h5>' + esc((a ? a.title + ' · ' : '') + season + (e.ep != null ? 'Ép. ' + e.ep : e.title)) + '</h5>' +
    '<button role="menuitem" data-ctx="lire">' + ICO_LIRE + 'Lire</button>' +
    '<div class="ctx-trait"></div>' +
    (vu ? '<button role="menuitem" data-ctx="pasvu">' + ICO_PASVU + 'Marquer comme non vu</button>'
        : '<button role="menuitem" data-ctx="vu">' + ICO_VU + 'Marquer comme vu</button>') +
    // les edits qui montrent cet episode: seulement s'il y en a
    (nEdits ? '<button role="menuitem" data-ctx="edits">' +
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M13 3 5 13.5h6L10 21l9-11h-6z"/></svg>' +
      'Voir les edits de l’épisode<small>' + nEdits + '</small></button>' : '') +
    (avant.length > 1 && reste > (vu ? 0 : 1)
      ? '<button role="menuitem" data-ctx="jusque">' + ICO_JUSQUE + 'Marquer vu jusqu\'ici<small>' +
        fmtCount(reste, 'épisode', 'épisodes') + '</small></button>' : '') +
    // le fichier MP4, sous-titres ranges dedans: par le partage seulement
    (typeof fichierDispo === 'function' && fichierDispo(e)
      ? '<div class="ctx-trait"></div><button role="menuitem" data-ctx="fichier">' + ICO_HL + 'Télécharger l’épisode' +
        (libelleFichier(e) ? '<small>' + esc(libelleFichier(e)) + '</small>' : '') + '</button>' : '');
  CTX.hidden = false;
  const w = CTX.offsetWidth, h = CTX.offsetHeight, m = margesSures();
  CTX.style.left = Math.max(8 + m.l, Math.min(x, innerWidth - w - 8 - m.r)) + 'px';
  CTX.style.top  = Math.max(8 + m.t, Math.min(y, innerHeight - h - 8 - m.b)) + 'px';
  const premier = CTX.querySelector('button');
  if (premier) premier.focus({ preventScroll: true });
}
let appuiLongT = 0, appuiLongDepart = null, appuiLongFait = 0, appuiDebut = 0, appuiLongLeve = 0;
document.addEventListener('pointerdown', (ev) => {
  if (ev.pointerType !== 'touch') return;
  appuiDebut = performance.now();
  const t = ev.target.closest('[data-play]');
  if (!t || t.tagName === 'BUTTON' || t.closest('#player') || ev.target.closest('.rate')) return;
  const x = ev.clientX, y = ev.clientY;
  appuiLongDepart = { x, y };
  clearTimeout(appuiLongT);
  appuiLongT = setTimeout(() => {
    appuiLongDepart = null;
    const e = findEp(t.dataset.play);
    if (!e || !CTX.hidden) return;                 // Android l'a deja ouvert (contextmenu)
    appuiLongFait = performance.now();
    ouvrirCtx(e, x, y);
  }, 500);
}, true);
const annulerAppuiLong = (ev) => {
  if (!appuiLongDepart) return;
  if (ev.type === 'pointermove' && Math.hypot(ev.clientX - appuiLongDepart.x, ev.clientY - appuiLongDepart.y) < 10) return;
  clearTimeout(appuiLongT); appuiLongDepart = null;
};
['pointermove', 'pointerup', 'pointercancel'].forEach(t => document.addEventListener(t, annulerAppuiLong, true));
// le doigt qui se leve apres l'appui long ne lance pas l'episode — ni, sur
// iPhone, l'option du menu qui vient de s'ouvrir sous lui (Safari envoie un
// clic au lacher, la ou le doigt etait: « Lire », ou « Télécharger »)
document.addEventListener('pointerup', (ev) => {
  if (ev.pointerType === 'touch' && appuiLongFait > appuiDebut) appuiLongLeve = performance.now();
}, true);
document.addEventListener('click', (ev) => {
  if (appuiLongLeve && performance.now() - appuiLongLeve < 350){
    appuiLongLeve = 0; ev.preventDefault(); ev.stopPropagation(); return;
  }
  // (appuiLongFait a 0: aucun appui long encore; sans ce test, les clics des
  // 800 premieres ms apres l'ouverture de la page etaient avales)
  if (appuiLongFait && performance.now() - appuiLongFait < 800 && ev.target.closest('[data-play]')){ ev.preventDefault(); ev.stopPropagation(); }
}, true);
document.addEventListener('contextmenu', (ev) => {
  const t = ev.target.closest('[data-play]');
  if (!t || t.tagName === 'BUTTON' || t.closest('#player')) return;
  const e = findEp(t.dataset.play);
  if (!e) return;
  ev.preventDefault();
  if (!CTX.hidden && appuiLongFait && performance.now() - appuiLongFait < 800) return;   // deja ouvert par l'appui long
  let x = ev.clientX, y = ev.clientY;
  if (!x && !y){ const r = t.getBoundingClientRect(); x = r.left + 24; y = r.top + r.height / 2; }   // touche Menu du clavier
  ouvrirCtx(e, x, y);
});
CTX.addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ctx]');
  if (!b || !ctxEp) return;
  const e = ctxEp, a = S.byKey.get(e.anime), quoi = b.dataset.ctx;
  fermerCtx();
  if (quoi === 'lire'){ openPlayer(e); return; }
  if (quoi === 'edits'){ openEditsEpisode(e.rel); return; }
  if (quoi === 'fichier'){ telechargerFichier(e); return; }

  let eps = [e];
  if (quoi === 'jusque' && a) eps = a.episodes.filter(x => x.idx <= e.idx && !(getProgress(x) || {}).done);
  const avant = marquerVu(eps, quoi !== 'pasvu');
  rafraichirVue();
  const msg = quoi === 'pasvu' ? 'Marqué comme non vu'
            : quoi === 'jusque' ? fmtCount(eps.length, 'épisode marqué vu', 'épisodes marqués vus')
            : 'Marqué comme vu';
  toastAction(msg, 'Annuler', () => retablirVu(avant));
});
document.addEventListener('pointerdown', (ev) => { if (!CTX.hidden && !CTX.contains(ev.target)) fermerCtx(); }, true);
// un defilement fait juste avant le clic droit arrive un instant apres: il ne ferme rien
addEventListener('scroll', () => { if (!CTX.hidden && performance.now() - ctxOuvert > 150) fermerCtx(); }, true);

addEventListener('resize', () => { if (!CTX.hidden) fermerCtx(); });
addEventListener('keydown', (ev) => {
  if (CTX.hidden) return;
  if (ev.key === 'Escape'){ ev.preventDefault(); ev.stopPropagation(); fermerCtx(); return; }
  if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp'){
    ev.preventDefault();
    const l = [...CTX.querySelectorAll('button')], i = l.indexOf(document.activeElement);
    l[(i + (ev.key === 'ArrowDown' ? 1 : -1) + l.length) % l.length].focus();
  }
}, true);
