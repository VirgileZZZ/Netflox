/* 11-documents.js
 *
 * Les documents: PDF, EPUB, CBZ, textes.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ==================================================== documents ====== */
/* Rendu Markdown minimal: on échappe d'abord, on transforme ensuite —
   aucun HTML du fichier n'est interprété. */
/** Seuls les liens web ou relatifs sont conservés: pas de javascript:, data:, etc.
    Ni « //serveur/partage » ou « \\serveur »: sous Windows, ils font contacter
    un partage reseau distant (et lui envoient l'identite de la session). */
function safeHref(h){
  if (/[\\\u0000-\u001f]/.test(h) || h.startsWith('//')) return false;
  return /^(https?:\/\/|mailto:|#)/i.test(h) || !h.includes(':');
}
function inlineMd(s){
  return s
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[([^\]]+)\]\(([^)\s]+)[^)]*\)/g, (m, txt, href) =>
      safeHref(href) ? '<a href="' + href + '" target="_blank" rel="noopener noreferrer">' + txt + '</a>' : txt)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*\*([^*]+)\*\*\*/g, '<strong><em>$1</em></strong>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
    .replace(/(^|[\s(])_([^_\n]+)_(?=[\s.,;:!?)]|$)/g, '$1<em>$2</em>');
}
function renderMarkdown(src){
  const lines = esc(src).replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let para = [], quote = [], list = null, fence = null;
  const flushPara = () => { if (para.length){ out.push('<p>' + inlineMd(para.join(' ')) + '</p>'); para = []; } };
  const flushQuote = () => { if (quote.length){ out.push('<blockquote>' + inlineMd(quote.join(' ')) + '</blockquote>'); quote = []; } };
  const flushList  = () => { if (list){ out.push('<' + list.tag + '>' + list.items.map(i => '<li>' + inlineMd(i) + '</li>').join('') + '</' + list.tag + '>'); list = null; } };
  const flushAll   = () => { flushPara(); flushQuote(); flushList(); };

  for (const raw of lines){
    const line = raw.replace(/\s+$/, '');
    if (fence !== null){
      if (/^\s*```/.test(line)){ out.push('<pre><code>' + fence.join('\n') + '</code></pre>'); fence = null; }
      else fence.push(line);
      continue;
    }
    if (/^\s*```/.test(line)){ flushAll(); fence = []; continue; }
    if (!line.trim()){ flushAll(); continue; }

    let m = line.match(/^(#{1,6})\s+(.*)$/);
    if (m){ flushAll(); const h = m[1].length; out.push('<h' + h + '>' + inlineMd(m[2]) + '</h' + h + '>'); continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)){ flushAll(); out.push('<hr>'); continue; }
    m = line.match(/^\s*&gt;\s?(.*)$/);
    if (m){ flushPara(); flushList(); quote.push(m[1]); continue; }
    m = line.match(/^\s*[-*+]\s+(.*)$/);
    if (m){ flushPara(); flushQuote(); if (!list || list.tag !== 'ul') { flushList(); list = { tag:'ul', items:[] }; } list.items.push(m[1]); continue; }
    m = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (m){ flushPara(); flushQuote(); if (!list || list.tag !== 'ol') { flushList(); list = { tag:'ol', items:[] }; } list.items.push(m[1]); continue; }
    flushQuote(); flushList();
    para.push(line.trim());
  }
  flushAll();
  if (fence) out.push('<pre><code>' + fence.join('\n') + '</code></pre>');
  return out.join('\n');
}

function findDoc(rel){
  for (const a of S.animes) for (const d of a.docs) if (d.rel === rel) return { doc: d, anime: a };
  return null;
}
const R = $('#reader');
let readerSrc = null, readerDoc = null, readerSaveT = null;

async function openDoc(rel){
  const hit = findDoc(rel);
  if (!hit) return toast('Fichier introuvable', 'bad');
  const { doc, anime } = hit;
  // le document qu'on quitte (changement de format) garde sa position, sous son nom
  if (readerDoc) noterLecture();
  closeReaderSource();
  readerDoc = doc;
  const etaitCache = R.hidden;
  R.hidden = false;
  if (etaitCache) prendreFocus(R);
  $('#rPageBox').hidden = true;
  document.body.style.overflow = 'hidden';
  $('#rTitle').textContent = doc.vol != null ? 'Tome ' + doc.vol : doc.title;
  $('#rSub').textContent = [anime.title, doc.ext.toUpperCase(), fmtSize(doc.size)].join(' · ');
  $('#rBody').innerHTML = '<div class="rload"><div class="spinner"></div>Ouverture…</div>';
  $('#rToc').hidden = true;
  $('#rTocBtn').hidden = true;
  $('#rSize').hidden = doc.ext !== 'md' && doc.ext !== 'txt';
  buildFormatSwitch(anime, doc);

  const src = await srcOf(doc);
  // un autre document ouvert (ou le lecteur ferme) pendant l'attente: celui-ci
  // ne pose rien, et ne laisse pas son URL vivante
  if (readerDoc !== doc){ if (src && src.revoke) src.revoke(); return; }
  if (!src) { $('#rBody').innerHTML = '<div class="rload">Fichier illisible.</div>'; return; }
  readerSrc = src;

  if (doc.ext === 'md' || doc.ext === 'txt'){
    let text = '';
    try {
      const file = await fileOf(doc);
      text = file ? await file.text() : await (await fetch(src.url)).text();
    } catch(e){
      $('#rBody').innerHTML = '<div class="rload">Lecture impossible : ' + esc(e.message) + '</div>';
      return;
    }
    if (readerDoc !== doc) return;
    const html = doc.ext === 'md' ? renderMarkdown(text) : '<pre>' + esc(text) + '</pre>';
    $('#rBody').innerHTML = '<article class="prose" id="rProse">' + html + '</article>';
    applyReaderSize();
    buildToc();
    restoreReadPos(doc);
    // les fleches et Debut/Fin font defiler tout de suite, sans cliquer dans le texte
    $('#rBody').focus({ preventScroll: true });
  } else if (doc.ext === 'pdf'){
    /* Le PDF defile dans le lecteur de Chrome, dont la page ne voit rien: il
       rouvre a la page notee (#page=N, que ce lecteur comprend), et entre dans
       « Reprendre » des son ouverture. */
    const pos = getReadPos(doc.rel);
    const page = pos && pos.page > 0 ? pos.page : 0;
    $('#rBody').innerHTML = '<iframe class="rframe" src="' + esc(src.url) + '#' + (page ? 'page=' + page + '&' : '') +
      'view=FitH" title="' + esc($('#rTitle').textContent) + '"></iframe>';
    setReadPos(doc.rel, Math.max(pos ? pos.p : 0, 0.02), anime.key);
    $('#rPage').value = page || '';
    $('#rPageBox').hidden = false;
  } else {
    /* EPUB, CBZ, CBR: aucun navigateur ne les affiche, et une iframe restait
       blanche sans un mot. On le dit, et on propose le fichier. */
    $('#rBody').innerHTML = '<div class="rload rformat">' +
      '<b>Ce format ne s\'affiche pas dans le navigateur</b>' +
      '<p>Les .' + esc(doc.ext) + ' s\'ouvrent avec une liseuse : Calibre, SumatraPDF, ou celle de ton téléphone.' +
      (doc.ext === 'epub' ? '' : ' Un .' + esc(doc.ext) + ' est une archive d\'images : décompressée dans un dossier de la série, elle se lit ici comme un scan.') +
      '</p><button class="btn btn-ghost" id="rTelecharger">Ouvrir le fichier</button></div>';
    $('#rTelecharger').addEventListener('click', () => {
      if (window.netfloxApp && typeof urlDirecte === 'function' && urlDirecte(doc)) return ouvrirAPart(doc, src);
      const a = document.createElement('a');
      a.href = src.url; a.download = doc.name || ''; a.target = '_blank';
      document.body.appendChild(a); a.click(); a.remove();
    });
  }
}
function buildFormatSwitch(anime, doc){
  const g = anime.docGroups.find(x => x.key === doc.group);
  const box = $('#rFmt');
  if (!g || g.formats.length < 2 || doc.vol == null){ box.innerHTML = ''; return; }
  const vol = g.volumes.find(v => v.vol === doc.vol);
  box.innerHTML = g.formats.map(e => {
    const alt = vol && vol.byExt[e];
    if (!alt) return '';
    return '<button data-swap="' + esc(alt.rel) + '"' + (e === doc.ext ? ' class="on"' : '') + '>' + esc(e.toUpperCase()) + '</button>';
  }).join('');
  $$('[data-swap]', box).forEach(b => b.addEventListener('click', () => {
    store.set('fmt.' + anime.key + '.' + g.key, extOf(b.dataset.swap));
    openDoc(b.dataset.swap);
  }));
}
function buildToc(){
  const heads = $$('#rProse h1,#rProse h2,#rProse h3');
  if (heads.length < 3) return;
  heads.forEach((h,i) => { h.id = 'h' + i; });
  $('#rToc').innerHTML = '<h4>Chapitres</h4>' + heads.map((h,i) =>
    '<button data-toc="h' + i + '" class="lvl' + h.tagName[1] + '">' + esc(h.textContent) + '</button>').join('');
  $('#rTocBtn').hidden = false;
  $$('[data-toc]', $('#rToc')).forEach(b => b.addEventListener('click', () => {
    const el = document.getElementById(b.dataset.toc);
    if (el) el.scrollIntoView({ behavior: douxOuNon(), block:'start' });
    $('#rToc').hidden = true;
    $('#rBody').focus({ preventScroll: true });
  }));
}
const R_SIZES = [17, 19, 21, 23];
function applyReaderSize(){
  const i = Math.min(R_SIZES.length - 1, Math.max(0, store.get('rsize', 1)));
  const p = $('#rProse');
  if (p) p.style.fontSize = R_SIZES[i] + 'px';
}
function restoreReadPos(doc){
  const saved = getReadPos(doc.rel);
  const pos = saved ? saved.p : 0;
  const body = $('#rBody');
  requestAnimationFrame(() => {
    body.style.scrollBehavior = 'auto';          // pas d'animation au retour dans un tome
    body.scrollTop = pos * (body.scrollHeight - body.clientHeight);
    body.style.scrollBehavior = '';
    paintReadBar();
  });
}
/** La position du moment (0 a 1), ou null si rien ne defile (PDF, chargement). */
function positionLue(){
  const body = $('#rBody');
  const max = body.scrollHeight - body.clientHeight;
  return max > 0 ? body.scrollTop / max : null;
}
/* La minuterie retient le document pour lequel elle part, et relit la position
   quand elle se declenche: elle ecrivait celle du premier evenement, en
   retard, et sous le document ouvert entre-temps. */
function paintReadBar(){
  const pct = positionLue() || 0;
  $('#rBar').style.width = (pct * 100) + '%';
  $('#rPct').textContent = Math.round(pct * 100) + ' %';
  if (readerDoc && !readerSaveT){
    const rel = readerDoc.rel;
    readerSaveT = setTimeout(() => {
      readerSaveT = null;
      const p = positionLue();
      if (readerDoc && readerDoc.rel === rel && p != null) setReadPos(rel, p);
    }, 700);
  }
}
/** Note tout de suite la position du document ouvert. */
function noterLecture(){
  clearTimeout(readerSaveT); readerSaveT = null;
  const p = positionLue();
  if (readerDoc && p != null) setReadPos(readerDoc.rel, p);
}
function closeReaderSource(){
  if (readerSrc && readerSrc.revoke){ try { readerSrc.revoke(); } catch(e){} }
  readerSrc = null;
}
function closeReader(){
  noterLecture();
  readerDoc = null;
  closeReaderSource();
  flushProgress();
  R.hidden = true;
  $('#rToc').hidden = true;
  $('#rBody').innerHTML = '';
  document.body.style.overflow = '';
  render();                               // « Reprendre » suit le document refermé
  rendreFocus();
}
/* Un telephone qu'on quitte par le selecteur d'applis n'envoie pas beforeunload. */
function noterEnQuittant(){ if (!R.hidden) { noterLecture(); flushProgress(); } }
document.addEventListener('visibilitychange', () => { if (document.hidden) noterEnQuittant(); });
addEventListener('pagehide', noterEnQuittant);
addEventListener('beforeunload', noterEnQuittant);
/* La page d'un PDF, notee a la main: il y rouvrira. */
$('#rPage').addEventListener('change', (ev) => {
  if (!readerDoc) return;
  const n = Math.floor(+ev.target.value);
  const pos = getReadPos(readerDoc.rel);
  setReadPos(readerDoc.rel, Math.max(pos ? pos.p : 0, 0.02), null, n > 0 ? n : 0);
  if (n > 0) toast('Page ' + n + ' notée : le PDF y rouvrira', 'ok');
});
$('#rClose').addEventListener('click', closeReader);
$('#rBody').addEventListener('scroll', paintReadBar, { passive:true });
$('#rBody').setAttribute('tabindex', '-1');
$('#rTocBtn').addEventListener('click', () => {
  $('#rToc').hidden = !$('#rToc').hidden;
  $('#rTocBtn').setAttribute('aria-expanded', String(!$('#rToc').hidden));
});
const R_NOMS = ['petit', 'moyen', 'grand', 'très grand'];
$('#rSize').addEventListener('click', () => {
  store.set('rsize', (store.get('rsize', 1) + 1) % R_SIZES.length);
  applyReaderSize();
  // le bouton tourne en boucle: il dit ou il en est, sinon le retour au petit surprend
  const i = Math.min(R_SIZES.length - 1, Math.max(0, store.get('rsize', 1)));
  $('#rSize').setAttribute('aria-label', 'Taille du texte : ' + R_NOMS[i]);
  toast('Texte ' + R_NOMS[i] + (i === R_SIZES.length - 1 ? ' (encore une fois : petit)' : ''));
});
/* Dans l'app, une fenetre a part n'existe pas (elle echapperait a ses
   garde-fous): l'adresse directe du fichier part dans son programme
   (lecteur PDF, liseuse), choisi par Windows. Un blob: n'a pas de fichier. */
function ouvrirAPart(doc, src){
  const directe = window.netfloxApp && typeof urlDirecte === 'function' ? urlDirecte(doc) : null;
  window.open(directe || src.url, '_blank');
}
$('#rOpen').addEventListener('click', () => {
  if (readerSrc) ouvrirAPart(readerDoc, readerSrc);
});
rendreFocusApresClic(R);
addEventListener('keydown', (ev) => {
  if (R.hidden || ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.matches('input,textarea,select')) return;
  // Espace sur un bouton atteint au clavier: c'est lui qui agit, pas le defilement
  if (ev.key === ' ' && ev.target.closest('button')) return;

  // Echap ferme d'abord la table des matieres, pas tout le lecteur
  if (ev.key === 'Escape'){
    if (!$('#rToc').hidden){ $('#rToc').hidden = true; $('#rTocBtn').setAttribute('aria-expanded', 'false'); return; }
    closeReader(); return;
  }
  const body = $('#rBody');
  const doux = douxOuNon();
  if (ev.key === 'PageDown' || (ev.key === ' ' && !ev.shiftKey)){ ev.preventDefault(); body.scrollBy({ top: body.clientHeight * 0.9, behavior: doux }); }
  if (ev.key === 'PageUp' || (ev.key === ' ' && ev.shiftKey)){ ev.preventDefault(); body.scrollBy({ top: -body.clientHeight * 0.9, behavior: doux }); }
});
