/* 19-annoter.js
 *
 * Annoter les edits: pour chacun, jusqu'a quel episode il montre l'histoire.
 * Le fil des edits s'en sert pour ne montrer que ce qui ne gache rien de ce
 * qu'on n'a pas encore vu (filtrerSpoils, dans 13-fil-edits.js).
 *
 * C'etait une page a part, annoter-edits.html: il fallait l'ouvrir sur le PC,
 * choisir de nouveau le dossier, et elle ne marchait pas depuis le lien de
 * partage. C'est maintenant un ecran de la bibliotheque, ouvert a l'hote seul
 * — celui qui pose aussi les reperes de generique (peutReperer):
 *   - chez lui (dossier ouvert, ou l'app): l'annotation va dans le navigateur
 *     et dans le bibliotheque.json de la serie, comme le reste de la fiche;
 *   - sur un lien de partage, depuis sa machine ou son compte d'hote: le
 *     serveur l'ecrit dans la fiche (/__spoil). Les invites ne voient pas
 *     l'entree, et le serveur refuse de toute facon.
 * Ce qui est ecrit, dans la fiche de chaque serie:
 *   "spoil_edits": { "edits/x.mov": "saison1/serie_5.mp4" | "aucun" | "suite" }
 *
 * On y entre par le bouton « Annoter » du fil d'edits (sur l'edit a l'ecran),
 * par les parametres (section Administration), ou par l'adresse #/annoter.
 *
 * Charge par index.html, apres 18-retour.js. Script classique et non module,
 * comme les autres: une page ouverte en file:// ne charge pas de module.
 */
"use strict";
/* ===================================================== annoter ====== */
const ANN = { serie: null, i: 0, voir: '', src: null, depuisFil: false };
const ANNE = $('#annoter');

function peutAnnoter(){ return peutReperer() && S.animes.some(a => a.edits.length); }
/** Les œuvres qui ont des edits: celles qui ont des episodes d'abord, les
    autres n'ont rien a cacher. */
function annSeries(){
  return S.animes.filter(a => a.edits.length)
    .sort((x, y) => (!x.episodes.length - !y.episodes.length) || naturalCompare(x.title, y.title));
}
function annInitiales(t){ return String(t).split(/\s+/).slice(0, 2).map(w => w[0] || '').join('').toUpperCase(); }
function annCourt(a, x){ return x.rel.slice(a.key.length + 1); }
function annValeur(e){ const v = spoilMap()[e.rel]; return typeof v === 'string' ? v : ''; }
/** Annote sur un episode qui n'est plus sur le disque: a refaire, pas « fait ». */
function annOrphelin(a, e){
  const v = annValeur(e);
  return !!v && v !== 'aucun' && v !== 'suite' && !episodesParCourt(a).has(v);
}
function annFaits(a){ return a.edits.filter(e => annValeur(e) && !annOrphelin(a, e)).length; }
/** Ce qu'il reste a faire dans toute la bibliotheque (les œuvres sans episode ne comptent pas). */
function annRestant(){
  let n = 0;
  for (const a of S.animes) if (a.episodes.length) n += a.edits.length - annFaits(a);
  return n;
}

/** Sur un lien de partage, le serveur dit un peu apres le chargement si
    c'est la machine de l'hote (demanderQuiJeSuis): on l'attend, 6 s au plus. */
function quandHoteConnu(fn){
  if (!S.shared || S.peutNoter) return fn();
  const debut = Date.now();
  const t = setInterval(() => {
    if (S.peutNoter || Date.now() - debut > 6000){ clearInterval(t); fn(); }
  }, 150);
}

/* ------------------------------------------------- ouvrir, fermer ---- */
/** `rel` (facultatif): l'edit sur lequel s'ouvrir; sinon `serie`, sinon le premier a faire. */
function ouvrirAnnoter(serie, rel, depuisFil){
  if (!peutReperer()) return toast('Réservé à l’hôte de la bibliothèque', 'bad');
  ANN.depuisFil = !!depuisFil;
  const l = annSeries();
  if (!l.length) return toast('Aucun edit dans la bibliothèque', 'bad');
  if (typeof fermerReglages === 'function') fermerReglages();
  if (typeof fermerCompte === 'function') fermerCompte();
  ANNE.hidden = false;
  document.body.style.overflow = 'hidden';
  annPeindreSeries();
  let a = rel ? l.find(x => x.edits.some(e => e.rel === rel)) : null;
  if (!a && serie) a = l.find(x => x.key === serie) || null;
  if (!a) a = l.find(x => x.episodes.length && annFaits(x) < x.edits.length) || l[0];
  annChoisirSerie(a.key, rel);
  setTimeout(() => { const b = $('#annClose'); if (b && !ANNE.hidden) b.focus({ preventScroll: true }); }, 0);
}
function fermerAnnoter(){
  if (ANNE.hidden) return;
  const v = $('#annVid');
  v.pause(); v.removeAttribute('src'); v.load();
  annLibererSource();
  ANNE.hidden = true;
  ANN.serie = null;
  document.body.style.overflow = '';
  // ce qui vient d'etre annote change le fil, les compteurs et la page de l'episode
  if (S.animes.length) rafraichirVue();
  // ouvert depuis le fil d'edits: on y retourne, au meme endroit
  if (ANN.depuisFil){ ANN.depuisFil = false; edRestaurer(); }
}
function annLibererSource(){
  if (ANN.src && ANN.src.revoke) ANN.src.revoke();
  ANN.src = null;
}

/* ------------------------------------------------- enregistrer ------- */
/** Pose (ou retire, valeur vide) l'annotation de l'edit a l'ecran. Retirer,
    ou remplacer une annotation, se defait: Retour arriere est un reflexe
    (« page precedente »), et il effacait sans retour possible. */
function annPoser(valeur){
  const a = ANN.serie, e = a && a.edits[ANN.i];
  if (!e || !a.episodes.length || !peutReperer()) return;
  const avant = annValeur(e);
  if (avant === valeur) { if (valeur && $('#annAuto').checked) setTimeout(() => annSuivant(1, true), 220); return; }
  annEcrire(a, e, valeur);
  if (avant){
    toastAction(valeur ? 'Annotation remplacée' : 'Annotation retirée', 'Annuler', () => {
      annEcrire(a, e, avant);
      if (!ANNE.hidden && ANN.serie === a){ ANN.i = a.edits.indexOf(e); annMontrer(); }
    });
  }
  if (valeur && $('#annAuto').checked) setTimeout(() => annSuivant(1, true), 220);
}
/** Ecrit l'annotation d'un edit precis (pas forcement celui a l'ecran). */
function annEcrire(a, e, valeur){
  const avant = annValeur(e);
  if (S.shared){
    // chez l'hote, par le serveur: affiche tout de suite, retire si refuse
    const t = S.host.spoils;
    if (valeur) t[e.rel] = valeur; else delete t[e.rel];
    annEnvoyer(a, e, valeur, avant);
  } else {
    const all = store.get('spoils', {}) || {};
    if (valeur) all[e.rel] = valeur; else delete all[e.rel];
    store.set('spoils', all);
    saveSidecar(a.key);                 // dans le bibliotheque.json de la serie
  }
  annPeindreSerie(a);
  if (!ANNE.hidden && ANN.serie === a) annPeindreEdit();
}
async function annEnvoyer(a, e, valeur, avant){
  let d = null;
  try {
    const r = await fetch('__spoil', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ serie: a.key, edits: { [annCourt(a, e)]: valeur || null } }) });
    d = await r.json();
  } catch(err){}
  if (d && d.ok) return;
  const t = S.host.spoils;
  // une annotation posee depuis, sur le meme edit, ne doit pas etre defaite
  if ((t[e.rel] || '') === (valeur || '')){ if (avant) t[e.rel] = avant; else delete t[e.rel]; }
  if (!ANNE.hidden){ annPeindreSeries(); if (ANN.serie === a) annPeindreEdit(); }
  toast('Annotation non enregistrée : ' + ((d && d.erreur) || 'le partage ne répond pas'), 'bad');
}

/* ------------------------------------------------------ l'ecran ------ */
function annLigneSerie(a){
  const n = a.edits.length, f = annFaits(a), libre = !a.episodes.length;
  return '<button type="button" class="ann-serie' + (ANN.serie === a ? ' on' : '') + (!libre && f === n ? ' fini' : '') +
    '" data-ann-serie="' + esc(a.key) + '"' +
    (libre ? ' disabled title="Pas d’épisode dans la bibliothèque : ses edits ne sont jamais masqués"' : '') + '>' +
    '<span class="ann-vign">' + artTag(a) + '<span class="ph">' + esc(annInitiales(a.title)) + '</span></span>' +
    '<span class="ann-sx"><b>' + esc(a.title) + '</b><small>' +
      (libre ? fmtCount(n, 'edit', 'edits') + ' · rien à cacher' : f + ' / ' + n + ' annotés') + '</small>' +
      (libre ? '' : '<span class="ann-jauge"><i style="width:' + Math.round(100 * f / n) + '%"></i></span>') +
    '</span></button>';
}
function annPeindreTotal(){
  let total = 0, faits = 0;
  for (const a of annSeries()) if (a.episodes.length){ total += a.edits.length; faits += annFaits(a); }
  $('#annTotal').innerHTML = total
    ? '<b>' + faits + '</b> / ' + total + ' annotés' + (faits === total ? ' <span class="ann-tout">✓</span>' : '')
    : '';
}
function annPeindreSeries(){
  $('#annSeries').innerHTML = '<h3 class="ann-h">Séries</h3>' + annSeries().map(annLigneSerie).join('');
  annPeindreTotal();
  hydrate($('#annSeries'));
}
/** Apres un choix: seulement la ligne de cette oeuvre et le total, pas toute la colonne. */
function annPeindreSerie(a){
  const b = $('#annSeries [data-ann-serie="' + CSS.escape(a.key) + '"]');
  if (!b) return annPeindreSeries();
  const n = a.edits.length, f = annFaits(a);
  b.classList.toggle('fini', !!a.episodes.length && f === n);
  const s = b.querySelector('.ann-sx small'), j = b.querySelector('.ann-jauge i');
  if (s && a.episodes.length) s.textContent = f + ' / ' + n + ' annotés';
  if (j) j.style.width = Math.round(100 * f / n) + '%';
  annPeindreTotal();
}
$('#annSeries').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ann-serie]');
  if (b && !b.disabled) annChoisirSerie(b.dataset.annSerie);
});

/* « Voir »: tous les edits, ceux a faire, ou ceux ranges sur un episode
   precis — pour retrouver ce qu'on a mis a S1E14 et le corriger. */
function annFiltre(e){
  const f = ANN.voir || '', v = annValeur(e);
  if (f === '!') return annOrphelin(ANN.serie, e);
  if (f === '×') return annIllisibleConnu(e);
  if (f === '=') return annJumeaux(e).length > 0;
  return !f || (f === '-' ? !v : v === f);
}
/** Les autres copies du meme edit, dans cette oeuvre (outils/mesurer_edits.py). */
function annJumeaux(e){
  const l = S.doublons && S.doublons.get(e.rel);
  if (!l || !ANN.serie) return [];
  return l.map(r => ANN.serie.edits.findIndex(x => x.rel === r)).filter(k => k >= 0);
}
/** Un edit que le navigateur n'a jamais su lire (le fil ne le sert plus). */
function annIllisibleConnu(e){
  const s = edStats()[e.rel];
  return !!(s && s.ko >= 1 && !(s.t > 0) && !(s.c > 0));
}
function annVisibles(){ const a = ANN.serie; return a.edits.map((e, k) => k).filter(k => annFiltre(a.edits[k])); }
function annPeindreVoir(){
  const a = ANN.serie, compte = {};
  for (const e of a.edits){ const v = annValeur(e) || '-'; compte[v] = (compte[v] || 0) + 1; }
  // un filtre qui ne garde plus rien retombe sur « tous »
  if (ANN.voir && !['!', '×', '='].includes(ANN.voir) && !compte[ANN.voir]) ANN.voir = '';
  const opt = (val, txt) => '<option value="' + esc(val) + '"' + ((ANN.voir || '') === val ? ' selected' : '') + '>' + esc(txt) + '</option>';
  const orphelins = a.edits.filter(e => annOrphelin(a, e)).length;
  const illisibles = a.edits.filter(annIllisibleConnu).length;
  const doubles = a.edits.filter(e => annJumeaux(e).length).length;
  if (ANN.voir === '!' && !orphelins) ANN.voir = '';
  if (ANN.voir === '×' && !illisibles) ANN.voir = '';
  if (ANN.voir === '=' && !doubles) ANN.voir = '';
  let html = opt('', 'Tous les edits (' + a.edits.length + ')') + opt('-', 'À faire (' + (compte['-'] || 0) + ')');
  // annotes sur un episode qui n'est plus sur le disque (renomme, supprime): a refaire
  if (orphelins) html += opt('!', 'Épisode disparu (' + orphelins + ')');
  // jamais lus par le navigateur: a convertir avec Convertir-Video.bat
  if (illisibles) html += opt('×', 'Illisibles, à convertir (' + illisibles + ')');
  // le meme edit en plusieurs fichiers (copie, reencodage): a garder une fois
  if (doubles) html += opt('=', 'En double (' + doubles + ')');
  if (compte.aucun) html += opt('aucun', 'Aucun spoil (' + compte.aucun + ')');
  for (const ep of a.episodes){
    const c = annCourt(a, ep);
    if (compte[c]) html += opt(c, annNomEpisode(a, c, true) + ' (' + compte[c] + ')');
  }
  if (compte.suite) html += opt('suite', 'Suite (' + compte.suite + ')');
  $('#annVoir').innerHTML = html;
}
$('#annVoir').addEventListener('change', () => {
  ANN.voir = $('#annVoir').value;
  const l = annVisibles();
  if (l.length && !l.includes(ANN.i)) ANN.i = l[0];
  annMontrer();
});

function annChoisirSerie(key, rel){
  ANN.serie = annSeries().find(a => a.key === key) || null;
  if (!ANN.serie) return;
  ANN.voir = '';
  const a = ANN.serie;
  const k = rel ? a.edits.findIndex(e => e.rel === rel) : -1;
  const premier = a.edits.findIndex(e => !annValeur(e));
  ANN.i = k >= 0 ? k : premier >= 0 ? premier : 0;
  for (const b of $$('#annSeries .ann-serie')) b.classList.toggle('on', b.dataset.annSerie === a.key);
  annPeindreSaisons();
  annMontrer();
  const on = $('#annSeries .on');
  if (on) on.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
function annPeindreSaisons(){
  const a = ANN.serie;
  $('#annSaisons').innerHTML = a.seasonList.map(s =>
    '<div class="ann-saison"><h4>' + esc(s.label || 'Épisodes') + '</h4><div class="ann-grille">' +
    s.eps.map((ep, k) => {
      const n = ep.ep != null ? ep.ep : k + 1;
      return '<button type="button" class="ann-ep" data-ann-ep="' + esc(annCourt(a, ep)) + '" title="' +
        esc((s.label ? s.label + ' · ' : '') + 'Épisode ' + n + (ep.title && !/^épisode/i.test(ep.title) ? ' — ' + ep.title : '')) + '">' +
        n + '<span class="ann-nb" hidden></span></button>';
    }).join('') + '</div></div>').join('');
}
$('#annSaisons').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ann-ep]');
  if (b) annPoser(b.dataset.annEp);
});
$('#annAucun').addEventListener('click', () => annPoser('aucun'));
$('#annSuite').addEventListener('click', () => annPoser('suite'));
$('#annEffacer').addEventListener('click', () => annPoser(''));

/* Le meme nom que dans le fil (nomCourtEpisode): le rang dans la saison, et
   un film par son titre. L'hote voit les titres, meme ceux a venir. */
function annNomEpisode(a, c, court){
  if (c === 'suite') return 'la suite, après le dernier épisode';
  const ep = episodesParCourt(a).get(c);
  if (!ep) return 'un épisode qui n’est plus sur le disque';
  const nom = nomCourtEpisode(ep);
  if (court) return nom;
  return nom + (ep.title && !/^épisode/i.test(ep.title) && !nom.endsWith(ep.title) ? ' — ' + ep.title : '');
}
function annPeindreEdit(){
  const a = ANN.serie, e = a.edits[ANN.i];
  const v = annValeur(e);
  $('#annNom').textContent = e.title;
  $('#annOeuvre').textContent = a.title;
  $('#annFich').textContent = e.name;
  const etat = $('#annEtat');
  const orphelin = annOrphelin(a, e);
  etat.className = 'ann-etat' + (orphelin ? ' perdu' : v === 'aucun' ? ' libre' : v === 'suite' ? ' suite' : v ? ' ok' : '');
  etat.textContent = orphelin ? 'Épisode disparu' : v === 'aucun' ? 'Aucun spoil' : v === 'suite' ? 'Suite' : v ? 'Annoté' : 'À faire';
  $('#annActuel').innerHTML = orphelin ? 'Rangé sur <b>un épisode qui n’est plus sur le disque</b> : il reste masqué. Choisis son épisode à nouveau.'
    : v === 'aucun' ? '<b>Aucun spoil</b> : visible tout de suite.'
    : v === 'suite' ? 'Montre <b>la suite</b>, après le dernier épisode : caché même la série finie.'
    : v ? 'Montre jusqu’à <b>' + esc(annNomEpisode(a, v)) + '</b>.'
    : 'Pas encore annoté : il reste masqué tant que la série n’est pas finie.';
  // le meme edit ailleurs dans la liste: on le dit, avec de quoi y aller
  const jum = annJumeaux(e), boite = $('#annDoublon');
  boite.hidden = !jum.length;
  boite.innerHTML = jum.length
    ? '<span>Même vidéo que</span>' + jum.map(k => '<button type="button" data-ann-i="' + k + '" title="' + esc(a.edits[k].name) + '">Edit ' +
        (a.edits.length - k) + (annValeur(a.edits[k]) ? '' : ' · à faire') + '</button>').join('') +
      '<small>Une copie, ou le même réencodé. Garde celui que tu préfères : les autres peuvent partir du dossier.</small>'
    : '';
  const l = annVisibles(), pos = l.indexOf(ANN.i);
  $('#annPos').textContent = ANN.voir ? (pos + 1) + ' / ' + l.length : (ANN.i + 1) + ' / ' + a.edits.length;
  $('#annPos').title = 'Place dans la liste (le plus récent en premier)';
  $('#annAucun').classList.toggle('on', v === 'aucun');
  $('#annSuite').classList.toggle('on', v === 'suite');
  $('#annAucun').setAttribute('aria-pressed', v === 'aucun' ? 'true' : 'false');
  $('#annSuite').setAttribute('aria-pressed', v === 'suite' ? 'true' : 'false');
  $('#annEffacer').disabled = !v;
  // la place de chaque episode par rapport au choix: avant lui, c'est ce qu'il faut avoir vu
  const parCourt = episodesParCourt(a);
  const rang = v === 'suite' ? a.episodes.length : v && v !== 'aucun' && parCourt.has(v) ? parCourt.get(v).idx : -1;
  const parEp = {};
  for (const x of a.edits){ const w = annValeur(x); if (w) parEp[w] = (parEp[w] || 0) + 1; }
  for (const b of $$('#annSaisons [data-ann-ep]')){
    const ep = parCourt.get(b.dataset.annEp);
    if (!ep) continue;
    const pg = getProgress(ep);
    b.classList.toggle('vu', !!(pg && pg.done));
    b.classList.toggle('on', b.dataset.annEp === v);
    b.setAttribute('aria-pressed', b.dataset.annEp === v ? 'true' : 'false');
    b.classList.toggle('avant', rang >= 0 && ep.idx < rang);
    const nb = b.querySelector('.ann-nb'), n = parEp[b.dataset.annEp] || 0;
    nb.hidden = !n; nb.textContent = n;
  }
  annPeindreVoir();
  // le meme numero que le titre (« Edit 201 »): avant, le bouton « 1 » etait l'edit 201
  $('#annPellicule').innerHTML = l.map(k => { const x = a.edits[k], perdu = annOrphelin(a, x);
    return '<button type="button" data-ann-i="' + k + '" class="' + (perdu ? 'perdu' : annValeur(x) ? 'ok' : '') +
      (k === ANN.i ? ' on' : '') + '" title="' + esc(x.title + (perdu ? ' — épisode disparu' : '')) + '">' +
      (a.edits.length - k) + '</button>'; }).join('');
  const sel = $('#annPellicule .on');
  if (sel) sel.scrollIntoView({ block: 'nearest', inline: 'center' });
}
$('#annPellicule').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ann-i]');
  if (b){ ANN.i = +b.dataset.annI; annMontrer(); }
});
$('#annDoublon').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-ann-i]');
  if (!b) return;
  ANN.i = +b.dataset.annI;
  // hors du filtre en cours: on montre tous les edits, sinon il serait introuvable
  if (!annVisibles().includes(ANN.i)) ANN.voir = '';
  annMontrer();
});

/* ------------------------------------------------------ la video ----- */
async function annMontrer(){
  const a = ANN.serie, e = a.edits[ANN.i];
  annPeindreEdit();
  const vid = $('#annVid');
  vid.pause();
  annLibererSource();
  const bad = $('#annEcran .ann-illisible');
  if (bad) bad.remove();
  const s = await srcOf(e);
  // on a deja change d'edit, ou ferme l'ecran, pendant que le fichier s'ouvrait
  if (ANNE.hidden || ANN.serie !== a || a.edits[ANN.i] !== e){ if (s && s.revoke) s.revoke(); return; }
  if (!s) return annIllisible();
  ANN.src = s;
  // comme le fil: l'adresse du fichier en file:// (super-resolution), le blob: en repli
  edBrancherSource(vid, e, s);
  vid.muted = store.get('annMute', true) !== false;
  edPoserSon(vid, e);
  annPeindreSon();
  vid.play().then(() => $('#annEcran').classList.remove('arret'))
            .catch(() => $('#annEcran').classList.add('arret'));
}
function annIllisible(){
  if ($('#annEcran .ann-illisible')) return;
  $('#annEcran').insertAdjacentHTML('beforeend',
    '<div class="ann-illisible">Cette vidéo ne se lit pas dans le navigateur.<br>Tu peux quand même l’annoter.</div>');
}
$('#annVid').addEventListener('error', () => {
  const v = $('#annVid');
  if (v.dataset.replier){                     // l'adresse directe n'a pas pris: on reprend par le blob:
    const u = v.dataset.replier; v.dataset.replier = '';
    v.src = u; v.load(); v.play().catch(() => {});
    return;
  }
  if (v.getAttribute('src')) annIllisible();
});
// un codec que la machine ne decode pas « charge » sans jamais donner d'image
// (un .mov HEVC): l'ecran restait noir avec le son, sans un mot
$('#annVid').addEventListener('loadedmetadata', () => {
  const v = $('#annVid');
  if (!v.videoWidth || !v.videoHeight) annIllisible();
});
$('#annVid').addEventListener('play', () => edPoserSon($('#annVid'), ANN.serie && ANN.serie.edits[ANN.i]));
$('#annVid').addEventListener('play',  () => $('#annEcran').classList.remove('arret'));
// au bout, il s'arrete un instant avant de repartir: le bouton lecture ne clignote pas
$('#annVid').addEventListener('pause', () => { if (!$('#annVid').ended) $('#annEcran').classList.add('arret'); });
// la boucle qui garde le son (relancerEdit, dans le fil d'edits)
$('#annVid').addEventListener('ended', () => relancerEdit($('#annVid')));
function annBasculer(){ const v = $('#annVid'); if (!v.getAttribute('src')) return; v.paused ? v.play().catch(() => {}) : v.pause(); }
$('#annEcran').addEventListener('click', annBasculer);
/* Un clic sur le son ne descend pas jusqu'a l'ecran. Le haut-parleur change
   d'icone pendant le clic: l'element clique n'est deja plus dans la page quand
   l'ecran le recoit, on ne peut plus savoir d'ou il venait — et allumer le son
   mettait l'edit en pause. */
$('.ann-volwrap').addEventListener('click', (ev) => ev.stopPropagation());

/* Le son: la meme jauge que dans le fil, au meme niveau. Le volume est celui
   du fil (edVol), corrige par edit (ED_GAINS): un edit sonne ici comme il
   sonnera la-bas. Couper reste propre a l'annotation, muette d'office. */
function annPeindreSon(){
  const v = $('#annVid'), b = $('#annSon');
  const m = v.muted || edVolume() === 0;
  b.innerHTML = m ? SVG_MUET : SVG_SON;
  b.setAttribute('aria-label', m ? 'Activer le son' : 'Couper le son');
  peindreJauge($('#annVolBar'), edVolume(), m);
  $('.ann-volwrap').classList.toggle('muet', m);
}
/* Rallumer avec la jauge tout en bas rend le dernier volume: avant, le
   haut-parleur basculait un muet invisible et l'icone restait barree. */
function annBasculerSon(){
  const v = $('#annVid');
  if (edVolume() === 0){ v.muted = false; store.set('annMute', false); return annPoserVolume(edVolumeAvant()); }
  v.muted = !v.muted; store.set('annMute', v.muted); annPeindreSon();
}
$('#annSon').addEventListener('click', annBasculerSon);
/* Poser un volume rallume le son, comme dans le fil. */
function annPoserVolume(n){
  n = Math.max(0, Math.min(1, n));
  store.set('edVol', n);
  if (n > 0) store.set('edVolAvant', n);
  const v = $('#annVid'), e = ANN.serie && ANN.serie.edits[ANN.i];
  if (n > 0 && v.muted){ v.muted = false; store.set('annMute', false); }
  edPoserSon(v, e);
  annPeindreSon();
}
// la meme jauge que le fil (brancherJauge): glisser, clavier, molette
brancherJauge($('#annVolBar'), $('.ann-volwrap'), annPoserVolume, edVolume);
if (!VOLUME_REGLABLE && !(window.AudioContext || window.webkitAudioContext)) $('#annVolBar').hidden = true;

/* Suivant: avec « seulement ceux a faire », on saute ce qui est deja annote.
   Arrive au bout d'une oeuvre complete, on passe a la prochaine qui reste. */
function annSuivant(d, apresChoix){
  const a = ANN.serie;
  if (!a || ANNE.hidden) return;
  const aFaire = $('#annAFaire').checked;
  // en revue d'un episode (« Voir »), on avance dans sa liste, annote ou non
  if (ANN.voir){
    for (let k = ANN.i + d; k >= 0 && k < a.edits.length; k += d)
      if (annFiltre(a.edits[k]) && (!aFaire || !annValeur(a.edits[k]))){ ANN.i = k; return annMontrer(); }
    if (apresChoix) annMontrer();               // l'edit a pu quitter le filtre: on repeint
    return;
  }
  const seulement = aFaire || apresChoix;
  for (let k = ANN.i + d; k >= 0 && k < a.edits.length; k += d){
    if (!seulement || !annValeur(a.edits[k])){ ANN.i = k; return annMontrer(); }
  }
  if (apresChoix){
    const reste = annSeries().find(s => s.episodes.length && annFaits(s) < s.edits.length);
    if (reste && reste !== a){ toast('« ' + a.title + ' » est fini, on passe à « ' + reste.title + ' »'); return annChoisirSerie(reste.key); }
    if (!reste) return toast('Tous les edits sont annotés', 'ok');
    const k = a.edits.findIndex(e => !annValeur(e));
    if (k >= 0){ ANN.i = k; return annMontrer(); }
  }
}
$('#annPrec').addEventListener('click', () => annSuivant(-1));
$('#annSuiv').addEventListener('click', () => annSuivant(1));
$('#annClose').addEventListener('click', fermerAnnoter);
$('#annSon').innerHTML = SVG_MUET;

addEventListener('keydown', (ev) => {
  if (ANNE.hidden || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (ev.key === 'Escape'){ ev.preventDefault(); return fermerAnnoter(); }
  if (ev.target.matches('input,textarea,select') || !ANN.serie) return;
  const k = ev.key.toLowerCase();
  // Espace met en pause, meme quand un bouton vient d'etre clique: sinon il
  // le recliquait — et reposait la meme annotation au lieu d'arreter l'image
  if ((ev.key === ' ' || ev.key === 'Enter') && ev.target.closest('button,[role=button],a') && ANNE.contains(ev.target)) return;
  if (ev.key === ' '){ ev.preventDefault(); annBasculer(); }
  else if (ev.key === 'ArrowRight'){ ev.preventDefault(); annSuivant(1); }
  else if (ev.key === 'ArrowLeft'){ ev.preventDefault(); annSuivant(-1); }
  else if (k === 'm'){ annBasculerSon(); }
  else if (ev.key === 'ArrowUp' || ev.key === 'ArrowDown'){ ev.preventDefault(); annPoserVolume(edVolume() + (ev.key === 'ArrowUp' ? .05 : -.05)); }
  else if (ev.key === '+' || ev.key === '=' || ev.code === 'NumpadAdd'){ ev.preventDefault(); annPoserVolume(edVolume() + .05); }
  else if (ev.key === '-' || ev.key === '_' || ev.code === 'NumpadSubtract'){ ev.preventDefault(); annPoserVolume(edVolume() - .05); }
  else if (ev.key === '0'){ annPoser('aucun'); }
  else if (k === 's'){ annPoser('suite'); }
  else if (ev.key === 'Delete' || ev.key === 'Backspace'){ ev.preventDefault(); annPoser(''); }
});

/* ------------------------------------------------ les entrees -------- */
/* Dans le fil d'edits: « Annoter » ouvre l'ecran sur l'edit a l'ecran. */
$('#edAnnoter').addEventListener('click', () => {
  const e = edCtx && edCtx.list[edCtx.i];
  const serie = edCtx && edCtx.serie;
  edGarder();                                  // fermer l'annotation y ramene, au meme endroit
  closeEdits();
  ouvrirAnnoter(e ? e.anime : serie, e ? e.rel : null, true);
});
function peindreEntreeAnnoter(){
  const b = $('#edAnnoter');
  if (b) b.hidden = !peutAnnoter();
}
// un clic a la souris ne laisse pas le focus sur le bouton: Espace met en pause,
// il ne reclique pas (au clavier, Espace active le bouton choisi, 07.16)
rendreFocusApresClic(ANNE);
