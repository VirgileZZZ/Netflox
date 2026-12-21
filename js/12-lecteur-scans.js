/* 12-lecteur-scans.js
 *
 * Le lecteur de scans, page par page.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ================================================ lecteur de scans === */
const SV = $('#scanview');
const svUrls = new Map();          // rel de page -> URL blob, fenêtre glissante
let svCtx = null, svPage = 0, svHideT = null, svObs = null;
let svZoom = 1, svOx = 0, svOy = 0;          // zoom et décalage de la page courante
const SV_MAX = 6, SV_MIN = 1;

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
/* Defilements doux, sauf pour qui a demande moins de mouvement. */
const douxOuNon = () => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
/* Chaque rendu prend un numero; apres chaque attente, celui qui n'est plus le
   dernier s'arrete sans rien poser — tirer le curseur de 10 a 150 laissait
   sinon la page d'un rendu plus lent sous le compteur « 150 ». closeScan en
   prend un aussi. */
let svRendu = 0, svRenduCle = '';
const svPerime = (n, ctx) => n !== svRendu || svCtx !== ctx || SV.hidden;

/** Applique zoom et décalage à la page affichée, en la gardant dans le cadre. */
function applyZoom(){
  const img = $('#svStage .sv-page img');
  SV.classList.toggle('zoomed', svZoom > 1);
  $('#svLevel').textContent = Math.round(svZoom * 100) + ' %';
  if (scanMode() === 'scroll'){
    $('#svStage').style.setProperty('--svz', svZoom);
    return;
  }
  if (!img) return;
  if (svZoom <= 1){ svOx = svOy = 0; img.style.transform = ''; return; }
  clampPan(img);
  img.style.transform = 'translate(' + svOx + 'px,' + svOy + 'px) scale(' + svZoom + ')';
}
/** Position de la page sans aucune transformation: repère stable pour tout calculer.
    Déduire ce repère du rectangle transformé donnerait un décalage, car la
    transformation appliquée est encore celle du zoom précédent. */
function layoutRect(img){
  const prev = img.style.transform;
  img.style.transform = '';
  const r = img.getBoundingClientRect();
  img.style.transform = prev;
  return r;
}
/** Empêche la page de sortir du cadre: elle le couvre, ou reste centrée. */
function clampPan(img){
  const stage = $('#svStage').getBoundingClientRect();
  const L = layoutRect(img);
  const w = L.width * svZoom, h = L.height * svZoom;
  svOx = w >= stage.width
    ? clamp(svOx, stage.right - w - L.left, stage.left - L.left)
    : stage.left + (stage.width - w) / 2 - L.left;
  svOy = h >= stage.height
    ? clamp(svOy, stage.bottom - h - L.top, stage.top - L.top)
    : stage.top + (stage.height - h) / 2 - L.top;
}
/** Zoome en gardant sous le curseur le point de l'image qui s'y trouvait. */
function zoomAt(clientX, clientY, next){
  const target = clamp(next, SV_MIN, SV_MAX);
  if (scanMode() === 'scroll'){ zoomDefilement(target); return; }
  const img = $('#svStage .sv-page img');
  if (!img){ svZoom = target; return; }
  const r = img.getBoundingClientRect();      // ce qui est affiché maintenant
  const L = layoutRect(img);                  // le même sans transformation
  const fx = r.width  ? (clientX - r.left) / r.width  : 0.5;
  const fy = r.height ? (clientY - r.top)  / r.height : 0.5;
  svZoom = target;
  svOx = clientX - L.left - fx * L.width  * svZoom;
  svOy = clientY - L.top  - fy * L.height * svZoom;
  applyZoom();
}
/* En defilement, le zoom agrandit toute la colonne: la page lue (au tiers haut
   de l'ecran) garde son point sous les yeux, et les cases deja videes suivent
   le rapport — elles gardaient leur hauteur de l'ancien zoom, et tout sautait
   en remontant. */
function zoomDefilement(target){
  const stage = $('#svStage');
  const avant = svZoom;
  const i = pageSousLaVue();
  const slot = i >= 0 ? stage.querySelector('[data-i="' + i + '"]') : null;
  const ligne = stage.getBoundingClientRect().top + stage.clientHeight / 3;
  let frac = 0;
  if (slot){ const r = slot.getBoundingClientRect(); frac = r.height ? (ligne - r.top) / r.height : 0; }
  svZoom = target;
  if (avant !== target){
    const rapport = target / avant;
    $$('.sv-slot', stage).forEach(s => { if (s.style.height) s.style.height = (parseFloat(s.style.height) * rapport) + 'px'; });
  }
  applyZoom();
  if (slot){
    const r = slot.getBoundingClientRect();     // la mise en page refaite au nouveau zoom
    stage.scrollTop += (r.top + frac * r.height) - ligne;
  }
}
function resetZoom(){
  if (scanMode() === 'scroll'){ zoomDefilement(1); return; }
  svZoom = 1; svOx = svOy = 0; applyZoom();
}
/* Le zoom d'un clic: 200 % d'un coup, la ou on vise. Un deuxieme clic rend
   la page entiere. Avant, chaque clic montait d'un cran (200, 300, 450, 600 %)
   et il fallait aller au bout pour revenir. */
const SV_ZOOM_CLIC = 2;
/** Ce que déclenche un clic simple, selon sa position horizontale (0 à 1). */
function clickAction(x, dir){
  const edge = 0.22;
  if (x >= edge && x <= 1 - edge) return 'zoom';
  const forward = dir === 'ltr' ? x > 0.5 : x < 0.5;
  return forward ? 'next' : 'prev';
}
/** Vrai si la page déborde du cadre: la molette doit alors la faire défiler.
    Mesure la page elle-meme, sans son zoom: apres un zoom puis un retour a la
    page entiere, Chrome garde la hauteur de defilement de l'image agrandie,
    et la molette partait faire defiler du vide. */
function pageOverflows(){
  const stage = $('#svStage');
  const img = $('#svStage .sv-page img');
  if (!img) return stage.scrollHeight > stage.clientHeight + 4;
  const L = layoutRect(img);
  return L.height > stage.clientHeight + 4 || L.width > stage.clientWidth + 4;
}

/** URL d'une page, créée à la demande et gardée en mémoire tant qu'elle sert. */
async function pageUrl(img){
  if (svUrls.has(img.rel)) return svUrls.get(img.rel);
  const src = await srcOf(img);
  if (!src) return null;
  svUrls.set(img.rel, src.url);
  return src.url;
}
/** Vrai si une image affichee utilise encore l'URL de cette page. */
function urlEnService(rel){
  for (const im of $$('#svStage img')) if (im.dataset.rel === rel) return true;
  return false;
}
/** Une page arrivee apres coup (lecteur ferme, autre chapitre): rendue tout de suite. */
function rendreSiInutile(rel){
  if (!svCtx || !urlEnService(rel)){
    const i = svCtx ? svCtx.c.pages.findIndex(p => p.rel === rel) : -1;
    if (i < 0 || (scanMode() === 'page' && (i < svPage - 2 || i > svPage + 4))) trimPage(rel);
  }
}
/** Libère une page. */
function trimPage(rel){
  const url = svUrls.get(rel);
  if (url && url.startsWith('blob:')) URL.revokeObjectURL(url);
  svUrls.delete(rel);
}
/** Libère les pages hors de la fenêtre courante: 3066 pages ne tiennent pas en mémoire. */
function trimPages(keep){
  for (const [rel, url] of svUrls){
    if (keep.has(rel)) continue;
    if (url.startsWith('blob:')) URL.revokeObjectURL(url);
    svUrls.delete(rel);
  }
}

async function openScan(spec, startPage){
  const hit = findChapter(spec);
  if (!hit) return toast('Chapitre introuvable', 'bad');
  // le chapitre qu'on quitte garde sa derniere page (la minuterie l'aurait
  // ecrite sous le nouveau)
  if (svCtx){ clearTimeout(svSaveT); saveScanPos(); }
  const etaitCache = SV.hidden;
  svCtx = hit;
  SV.hidden = false;
  if (etaitCache) prendreFocus(SV);
  document.body.style.overflow = 'hidden';
  $('#svEnd').hidden = true;
  $('#svTitle').textContent = hit.c.title;
  $('#svSub').textContent = [hit.a.title, hit.g.label, fmtCount(hit.c.pages.length,'page','pages')].join(' · ');
  $('#svRange').max = hit.c.pages.length - 1;
  const pos = getScanPos(spec);
  const saved = startPage != null ? startPage : (pos ? pos.p : 0);
  svPage = Math.max(0, Math.min(hit.c.pages.length - 1, saved));
  paintScanMode();
  // le sens vient de la categorie, pas d'un choix: on le dit une fois par serie
  if (!sensRetenu(hit.a) && sensParDefaut(hit.a) === 'rtl' && !store.get('svDirDit.' + hit.a.key, false)){
    store.set('svDirDit.' + hit.a.key, true);
    toast('Sens manga : de droite à gauche. Le bouton « Manga » en haut le change.');
  }
  await renderScan();
  svPoke();
}
function scanMode(){ return store.get('svMode', 'page'); }
/* Le sens de lecture, retenu par serie: un manga se lit de droite a gauche,
   une BD ou un webtoon de gauche a droite. Une serie jamais reglee prend le
   sens de sa categorie (« Manga » -> droite a gauche), a defaut le dernier
   sens choisi ailleurs. */
function sensParDefaut(a){
  const cats = a ? catsOf(a.key).map(normaliserTexte) : [];
  if (cats.some(c => /\bmanga\b/.test(c))) return 'rtl';
  if (cats.some(c => /\b(manhwa|webtoon|manhua|comics?|bd)\b/.test(c))) return 'ltr';
  return store.get('svDir', 'ltr') === 'rtl' ? 'rtl' : 'ltr';
}
function sensRetenu(a){
  const s = a ? store.get('svDir.' + a.key, null) : null;
  return s === 'rtl' || s === 'ltr' ? s : null;
}
function scanDir(){
  const a = svCtx && svCtx.a;
  return sensRetenu(a) || sensParDefaut(a);
}
const ICO_SENS = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3.5h6.5A2.5 2.5 0 0 1 12 6v8.5a1.5 1.5 0 0 0-1.5-1.5H3z"/><path d="M21 3.5h-6.5A2.5 2.5 0 0 0 12 6v8.5a1.5 1.5 0 0 1 1.5-1.5H21z"/><path d="M6 19.5h12m-3.2-3 3.2 3-3.2 3"/></svg>';
function paintScanMode(){
  const rtl = scanDir() === 'rtl';
  $('#svMode').textContent = scanMode() === 'page' ? 'Page' : 'Défilement';
  $('#svDir').innerHTML = ICO_SENS + '<span>' + (rtl ? 'Manga' : 'Classique') + '</span>';
  $('#svDir').classList.toggle('rtl', rtl);
  /* En manga, la page suivante est a gauche: le bouton de gauche avance, et
     la reglette se remplit depuis la droite. */
  $('#svRange').dir = rtl ? 'rtl' : 'ltr';
  $('#svPrev').setAttribute('aria-label', rtl ? 'Page suivante' : 'Page précédente');
  $('#svNext').setAttribute('aria-label', rtl ? 'Page précédente' : 'Page suivante');
  // lus a voix haute, « Page » et « flèche droite » ne disaient rien
  $('#svMode').setAttribute('aria-label', 'Mode de lecture : ' + (scanMode() === 'page' ? 'page par page' : 'défilement continu'));
  $('#svDir').setAttribute('aria-label', 'Sens de lecture : ' + (scanDir() === 'ltr' ? 'de gauche à droite' : 'de droite à gauche (manga)'));
  SV.classList.toggle('scroll-mode', scanMode() === 'scroll');
  $('#svPrev').hidden = $('#svNext').hidden = $('#svRange').hidden = scanMode() === 'scroll';
}

async function renderScan(){
  if (!svCtx) return;
  const n = ++svRendu, ctx = svCtx;
  const stage = $('#svStage');
  if (svObs){ svObs.disconnect(); svObs = null; }
  // autre chapitre ou autre mode: les pages de l'ancien rendu sont rendues
  // (en defilement, seules celles sorties de la marge l'etaient)
  const cle = chapSpec(ctx.a, ctx.g, ctx.c) + '#' + scanMode();
  if (cle !== svRenduCle){ trimPages(new Set()); svRenduCle = cle; }

  if (scanMode() === 'scroll'){
    stage.innerHTML = svCtx.c.pages.map((p,i) =>
      '<div class="sv-slot" data-i="' + i + '"><span class="sv-num">' + (i+1) + '</span></div>').join('') +
      // en bas, la suite: avant, il fallait connaitre la touche n
      '<div class="sv-fin" id="svFin">' + finDeChapitreHTML('svFin') + '</div>';
    brancherFinDeChapitre('svFin');
    /* Chargement au fil du defilement, et liberation de ce qui s'eloigne:
       une page sortie de la marge rend son image et son URL. Sa case garde
       la hauteur qu'elle avait, sinon tout ce qui suit remonterait d'un coup
       sous les yeux; elle la rend quand l'image revient. */
    svObs = new IntersectionObserver(async (entries, obs) => {
      for (const en of entries){
        const slot = en.target, i = +slot.dataset.i;
        if (!svCtx || obs !== svObs) return;
        const page = ctx.c.pages[i];
        if (!en.isIntersecting){
          slot.dataset.loin = '1';
          const vieille = slot.querySelector('img');
          if (vieille){
            slot.style.height = slot.offsetHeight + 'px';
            vieille.remove();
            trimPage(page.rel);
          }
          continue;
        }
        delete slot.dataset.loin;
        // la page courante vient du defilement (pageSousLaVue): l'observateur
        // voit aussi celles qu'il prepare, 900 px plus bas
        if (slot.querySelector('img')) continue;
        const url = await pageUrl(page);
        if (!url) continue;
        // lecteur ferme, ou rendu refait pendant le chargement: l'URL ne reste pas
        if (!slot.isConnected || obs !== svObs){ rendreSiInutile(page.rel); continue; }
        if (slot.dataset.loin){ trimPage(page.rel); continue; }   // repartie pendant le chargement
        if (slot.querySelector('img')) continue;
        const im = document.createElement('img');
        im.src = url; im.alt = 'Page ' + (i+1); im.dataset.rel = page.rel;
        im.addEventListener('load', () => { im.classList.add('in'); slot.style.height = ''; }, { once:true });
        slot.appendChild(im);
      }
    }, { root: stage, rootMargin: '900px 0px' });
    $$('.sv-slot', stage).forEach(el => svObs.observe(el));
    applyZoom();
    requestAnimationFrame(() => {
      const target = stage.querySelector('[data-i="' + svPage + '"]');
      if (target) target.scrollIntoView({ block:'start' });
    });
  } else {
    const page = svPage, rel = ctx.c.pages[page].rel;
    const url = await pageUrl(ctx.c.pages[page]);
    if (svPerime(n, ctx)){ if (url) rendreSiInutile(rel); return; }
    stage.innerHTML = '<div class="sv-page">' +
      (url ? '<img src="' + esc(url) + '" alt="Page ' + (page+1) + '">' : '<div class="rload">Page illisible</div>') +
      '</div>';
    const im = stage.querySelector('img');
    if (im){ im.dataset.rel = rel; im.addEventListener('load', () => im.classList.add('in'), { once:true }); }
    svZoom = 1; svOx = svOy = 0;          // chaque page repart ajustee
    applyZoom();
    preloadAround(page, n);
  }
  paintScanCount();
  planifierPosition();
}
/** Garde en mémoire la page visee, deux avant, quatre après. La page est
    passee en parametre: relire svPage a chaque tour suivait un curseur qui
    bougeait encore. */
async function preloadAround(centre, n){
  if (!svCtx) return;
  const ctx = svCtx, pages = ctx.c.pages;
  const keep = new Set();
  for (let i = centre - 2; i <= centre + 4; i++){
    if (i >= 0 && i < pages.length) keep.add(pages[i].rel);
  }
  trimPages(keep);
  for (let i = centre + 1; i <= centre + 4; i++){
    if (i >= 0 && i < pages.length){
      if (svPerime(n, ctx)) return;
      const u = await pageUrl(pages[i]);
      if (svPerime(n, ctx)){ if (u) rendreSiInutile(pages[i].rel); return; }
      if (u){ const im = new Image(); im.src = u; }
    }
  }
}
/* La position une fois la page posee: tirer le curseur ecrivait a chaque pas. */
function planifierPosition(){
  clearTimeout(svSaveT);
  svSaveT = setTimeout(saveScanPos, 300);
}
function paintScanCount(){
  if (!svCtx) return;
  $('#svCount').textContent = (svPage + 1) + ' / ' + svCtx.c.pages.length;
  $('#svRange').value = svPage;
}
function saveScanPos(){
  if (svCtx) setScanPos(chapSpec(svCtx.a, svCtx.g, svCtx.c), svPage, svCtx.a.key);
}
async function goPage(delta){
  if (!svCtx) return;
  // depuis l'ecran de fin, revenir montre la derniere page (pas l'avant-derniere)
  if (delta < 0 && !$('#svEnd').hidden){ $('#svEnd').hidden = true; svPoke(); return; }
  const next = svPage + delta;
  if (next < 0){ return prevChapter(); }
  if (next >= svCtx.c.pages.length){ return showScanEnd(); }
  svPage = next;
  $('#svEnd').hidden = true;
  if (scanMode() === 'scroll'){
    const el = $('#svStage').querySelector('[data-i="' + svPage + '"]');
    if (el) el.scrollIntoView({ behavior: douxOuNon(), block:'start' });
    paintScanCount(); planifierPosition();
  } else {
    await renderScan();
  }
  svPoke();
}
function siblingChapter(step){
  if (!svCtx) return null;
  const i = svCtx.index + step;
  return i >= 0 && i < svCtx.g.chapters.length ? svCtx.g.chapters[i] : null;
}
function prevChapter(){
  const c = siblingChapter(-1);
  if (!c) return toast('Premier chapitre');
  openScan(chapSpec(svCtx.a, svCtx.g, c), c.pages.length - 1);
}
function nextChapter(){
  const c = siblingChapter(1);
  if (!c) return toast('Dernier chapitre de la collection');
  openScan(chapSpec(svCtx.a, svCtx.g, c), 0);
}
/* La fin d'un chapitre: l'ecran par-dessus en mode page, le bloc sous la
   derniere case en defilement. Meme contenu, identifiants prefixes. */
function finDeChapitreHTML(pre){
  const next = siblingChapter(1);
  return '<div class="sv-endbox">' +
    '<b>' + esc(svCtx.c.title) + ' terminé</b>' +
    (next ? '<p>' + esc(next.title) + ' t\'attend.</p>' +
            '<button class="btn btn-light" id="' + pre + 'Next">Chapitre suivant</button>'
          : '<p>C\'était le dernier chapitre de la collection.</p>') +
    '<button class="btn btn-ghost" id="' + pre + 'Back">Retour aux chapitres</button></div>';
}
function brancherFinDeChapitre(pre){
  const g = $('#' + pre + 'Next'); if (g) g.addEventListener('click', nextChapter);
  const b = $('#' + pre + 'Back'); if (b) b.addEventListener('click', closeScan);
}
/* Le chapitre fini: sa derniere page, par setScanPos comme ailleurs (une
   date, et le fichier de la serie prevenu). */
function chapitreLu(){
  if (!svCtx) return;
  svPage = svCtx.c.pages.length - 1;
  paintScanCount();
  clearTimeout(svSaveT);
  setScanPos(chapSpec(svCtx.a, svCtx.g, svCtx.c), svPage, svCtx.a.key);
}
function showScanEnd(){
  $('#svEnd').hidden = false;
  $('#svEnd').innerHTML = finDeChapitreHTML('svEnd');
  brancherFinDeChapitre('svEnd');
  chapitreLu();
  // au clavier, Entree enchaine
  const premier = $('#svEndNext') || $('#svEndBack');
  if (premier) premier.focus({ preventScroll: true });
}
function closeScan(){
  clearTimeout(svSaveT);
  saveScanPos();
  flushProgress();
  svRendu++; svRenduCle = '';           // un rendu encore en route ne posera rien
  if (svObs){ svObs.disconnect(); svObs = null; }
  svCtx = null;
  SV.hidden = true;
  $('#svStage').innerHTML = '';
  trimPages(new Set());
  document.body.style.overflow = '';
  render();
  rendreFocus();
}
function svPoke(){
  SV.classList.remove('hide-ui');
  clearTimeout(svHideT);
  svHideT = setTimeout(() => { if ($('#svAide').hidden) SV.classList.add('hide-ui'); },
                       matchMedia('(pointer:coarse)').matches ? 4000 : 2600);
}
/* Au doigt, il n'y a pas de souris qui bouge pour faire revenir les boutons:
   un tap au centre les montre ou les cache, et le zoom passe au double tap. */
const SV_DOUBLE_TAP = 300;
let svTapT = 0, svDernierTap = null;
function svBasculerUi(){
  if (SV.classList.contains('hide-ui')) svPoke();
  else { clearTimeout(svHideT); SV.classList.add('hide-ui'); }
}
function svTapCentre(ev){
  const maint = performance.now();
  const d = svDernierTap;
  if (d && maint - d.t < SV_DOUBLE_TAP && Math.hypot(ev.clientX - d.x, ev.clientY - d.y) < 40){
    clearTimeout(svTapT); svDernierTap = null;
    if (svZoom > 1) resetZoom(); else zoomAt(ev.clientX, ev.clientY, SV_ZOOM_CLIC);
    return;
  }
  svDernierTap = { t: maint, x: ev.clientX, y: ev.clientY };
  clearTimeout(svTapT);
  svTapT = setTimeout(() => { svDernierTap = null; svBasculerUi(); }, SV_DOUBLE_TAP);
}

$('#svClose').addEventListener('click', closeScan);
$('#svPrev').addEventListener('click', () => goPage(scanDir() === 'rtl' ? 1 : -1));
$('#svNext').addEventListener('click', () => goPage(scanDir() === 'rtl' ? -1 : 1));
let svCurseurRaf = 0;
$('#svRange').addEventListener('input', (ev) => {
  svPage = +ev.target.value;
  $('#svEnd').hidden = true;
  paintScanCount();
  if (scanMode() === 'scroll'){
    const el = $('#svStage').querySelector('[data-i="' + svPage + '"]');
    if (el) el.scrollIntoView({ block:'start' });
    planifierPosition();
  } else if (!svCurseurRaf) svCurseurRaf = requestAnimationFrame(() => { svCurseurRaf = 0; renderScan(); });
});
/** Page par page <-> défilement: le bouton, et le clic droit sur la page.
    Le zoom ne suit pas: une page a 200 % donnerait un défilement a 200 %. */
async function basculerModeScan(){
  store.set('svMode', scanMode() === 'page' ? 'scroll' : 'page');
  svZoom = 1; svOx = svOy = 0;
  paintScanMode(); await renderScan(); svPoke();
}
$('#svMode').addEventListener('click', basculerModeScan);
function basculerAideScans(){
  const m = $('#svAide');
  m.hidden = !m.hidden;
  svPoke();
}
$('#svAideBtn').addEventListener('click', (ev) => { ev.stopPropagation(); basculerAideScans(); });
$('#svAide').addEventListener('pointerup', (ev) => ev.stopPropagation());
$('#svAide').addEventListener('click', () => { $('#svAide').hidden = true; });
$('#svDir').addEventListener('click', () => {
  const neuf = scanDir() === 'ltr' ? 'rtl' : 'ltr';
  if (svCtx && svCtx.a) store.set('svDir.' + svCtx.a.key, neuf);   // pour cette serie
  store.set('svDir', neuf);                                         // et les series jamais reglees
  paintScanMode();
  toast((neuf === 'ltr' ? 'Lecture de gauche à droite' : 'Lecture de droite à gauche (manga)') +
        (svCtx && svCtx.a ? ' pour ' + svCtx.a.title : ''));
  svPoke();
});
SV.addEventListener('mousemove', svPoke);
/** En défilement, la page qu'on lit: celle qui passe au tiers haut de l'écran. */
function pageSousLaVue(){
  const r = $('#svStage').getBoundingClientRect(), y = r.top + r.height / 3;
  for (const slot of $$('#svStage .sv-slot')){
    const b = slot.getBoundingClientRect();
    if (b.top <= y && b.bottom > y) return +slot.dataset.i;
  }
  return -1;
}
/** Tout en bas (ou le bloc de fin sous les yeux): une derniere page courte
    n'atteignait jamais le tiers haut, et le chapitre ne passait jamais « Lu ». */
function auBout(){
  const st = $('#svStage');
  if (st.scrollTop + st.clientHeight >= st.scrollHeight - 2) return true;
  const fin = $('#svFin');
  return !!fin && fin.getBoundingClientRect().top < st.getBoundingClientRect().top + st.clientHeight / 3;
}
// la position une fois le defilement pose, pas a chaque pixel
let svSaveT = 0, svVueRaf = 0;
$('#svStage').addEventListener('scroll', () => {
  svPoke();
  if (scanMode() === 'scroll' && !svVueRaf) svVueRaf = requestAnimationFrame(() => {
    svVueRaf = 0;
    if (!svCtx) return;
    if (auBout()){ if (svPage !== svCtx.c.pages.length - 1 || !svFinNotee){ svFinNotee = true; chapitreLu(); } return; }
    svFinNotee = false;
    const i = pageSousLaVue();
    if (i >= 0 && i !== svPage){ svPage = i; paintScanCount(); }
  });
  planifierPosition();
}, { passive:true });
let svFinNotee = false;
/* Clic: les bords tournent la page, le centre zoome a 200 % sur l'endroit
   vise, ou rend la page entiere si elle est deja zoomee. Un glissement
   deplace la page zoomee sans jamais tourner. */
/* Au doigt, en mode page (la zone ne defile plus d'elle-meme, voir le CSS):
 *  - glisser de cote, page entiere: tourne la page, dans le sens de lecture;
 *  - glisser une page zoomee: la deplace, comme a la souris;
 *  - pincer a deux doigts: zoome autour du milieu des doigts.
 * En defilement, le doigt fait defiler, comme avant. */
let svDrag = null;
const svDoigts = new Map();
let svPince = null;
function distanceDoigts(){
  const [a, b] = [...svDoigts.values()];
  return { d: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}
$('#svStage').addEventListener('pointerdown', (ev) => {
  if (ev.pointerType !== 'mouse' && scanMode() === 'page'){
    svDoigts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (svDoigts.size === 2){
      const m = distanceDoigts();
      svPince = { d: m.d || 1, zoom: svZoom };
      svDrag = null; SV.classList.remove('dragging');
      return;
    }
  }
  if (svPince) return;
  if (ev.button !== 0 || ev.target.closest('.sv-endbox')) return;
  svDrag = { x: ev.clientX, y: ev.clientY, ox: svOx, oy: svOy, moved: false, id: ev.pointerId, type: ev.pointerType };
});
$('#svStage').addEventListener('pointermove', (ev) => {
  if (svDoigts.has(ev.pointerId)) svDoigts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
  if (svPince && svDoigts.size === 2){
    const m = distanceDoigts();
    zoomAt(m.x, m.y, svPince.zoom * m.d / svPince.d);
    svPoke();
    return;
  }
  if (!svDrag || svDrag.id !== ev.pointerId) return;
  const dx = ev.clientX - svDrag.x, dy = ev.clientY - svDrag.y;
  if (!svDrag.moved){
    if (Math.abs(dx) < 5 && Math.abs(dy) < 5) return;
    svDrag.moved = true;
    if (svZoom > 1 && scanMode() === 'page'){
      SV.classList.add('dragging');
      try { $('#svStage').setPointerCapture(ev.pointerId); } catch(e){}
    }
  }
  if (svZoom > 1 && scanMode() === 'page'){
    svOx = svDrag.ox + dx; svOy = svDrag.oy + dy;
    applyZoom();
  }
});
const SV_GLISSE = 50;
const svEndDrag = (ev) => {
  if (ev) svDoigts.delete(ev.pointerId);
  // la fin d'un pincement: rien ne part tant que tous les doigts ne sont pas leves
  if (svPince){ if (!svDoigts.size) svPince = null; return; }
  if (!svDrag) return;
  try { $('#svStage').releasePointerCapture(svDrag.id); } catch(e){}
  SV.classList.remove('dragging');
  const d = svDrag;
  svDrag = null;
  if (d.moved && ev && d.type !== 'mouse' && svZoom <= 1 && scanMode() === 'page'){
    const dx = ev.clientX - d.x, dy = ev.clientY - d.y;
    if (Math.abs(dx) >= SV_GLISSE && Math.abs(dx) > Math.abs(dy) * 1.5){
      // vers la gauche = page suivante en lecture occidentale, l'inverse en manga
      const suivante = scanDir() === 'ltr' ? dx < 0 : dx > 0;
      goPage(suivante ? 1 : -1);
    }
    return;
  }
  if (d.moved || (ev && ev.target && ev.target.closest('.sv-endbox'))) return;
  // en defilement, un tap du doigt montre ou cache les boutons
  if (scanMode() !== 'page'){ if (d.type === 'touch' && ev) svBasculerUi(); return; }

  const action = clickAction((ev ? ev.clientX : 0) / innerWidth, scanDir());
  if (action === 'next' || action === 'prev'){
    goPage(action === 'next' ? 1 : -1);           // marche aussi quand la page est zoomée
    return;
  }
  if (d.type === 'touch' && ev) return svTapCentre(ev);
  if (svZoom > 1) resetZoom();
  else zoomAt(ev.clientX, ev.clientY, SV_ZOOM_CLIC);
  svPoke();
};
$('#svStage').addEventListener('pointerup', svEndDrag);
/* Clic droit sur la page: le mode défilement, et un autre clic droit revient
   page par page. Au doigt, un appui long envoie aussi un clic droit: lui ne
   bascule rien. */
let svPointeur = 'mouse';
$('#svStage').addEventListener('pointerdown', (ev) => { svPointeur = ev.pointerType; }, true);
$('#svStage').addEventListener('contextmenu', (ev) => {
  if ((ev.pointerType || svPointeur) === 'touch' || ev.target.closest('.sv-endbox')) return;
  ev.preventDefault();
  basculerModeScan().then(() => toast(scanMode() === 'scroll' ? 'Mode défilement' : 'Page par page'));
});
$('#svStage').addEventListener('pointercancel', (ev) => {
  svDoigts.delete(ev.pointerId);
  if (!svDoigts.size) svPince = null;
  svDrag = null; SV.classList.remove('dragging');
});
// au doigt, le double tap est deja compte (svTapCentre): le dblclick du navigateur le defaisait
$('#svStage').addEventListener('dblclick', (ev) => { ev.preventDefault(); if (svPointeur !== 'touch') resetZoom(); });

/**
 * Molette, par ordre de priorité:
 *   Ctrl (ou ⌘)          -> zoome (et le pincement d'un pave tactile, que le
 *                           navigateur envoie ainsi)
 *   page zoomée          -> déplace la vue, car le zoom est une transformation:
 *                           la mise en page n'a pas grandi, le navigateur n'a
 *                           rien à faire défiler de lui-même
 *   page qui déborde     -> on laisse le défilement natif faire son travail
 *   page entière visible -> rien à défiler: vers le bas, la page suivante, vers
 *                           le haut, la précédente. Elle zoomait: on voulait
 *                           descendre, on se retrouvait dans l'image.
 * Un tour de molette tourne une page, pas trois: apres une page tournee, la
 * molette ne compte plus tant qu'elle n'a pas marque une pause (un pave
 * tactile continue d'envoyer son elan pendant une seconde).
 */
const SV_ROUE_SEUIL = 40, SV_ROUE_PAUSE = 220;
let svRoue = 0, svRoueBloque = false, svRoueT = 0;
function tournerALaMolette(dy){
  clearTimeout(svRoueT);
  svRoueT = setTimeout(() => { svRoueBloque = false; svRoue = 0; }, SV_ROUE_PAUSE);
  if (svRoueBloque) return 'attente';
  svRoue += dy;
  if (Math.abs(svRoue) < SV_ROUE_SEUIL) return 'attente';
  const sens = svRoue > 0 ? 1 : -1;
  svRoue = 0; svRoueBloque = true;
  goPage(sens);
  return sens > 0 ? 'suivante' : 'precedente';
}
function onScanWheel(ev){
  const step = ev.deltaMode === 1 ? 16 : ev.deltaMode === 2 ? 400 : 1;
  const dy = ev.deltaY * step, dx = ev.deltaX * step;

  if (ev.ctrlKey || ev.metaKey){
    ev.preventDefault();
    zoomAt(ev.clientX, ev.clientY, svZoom * (dy < 0 ? 1.18 : 1 / 1.18));
    svPoke();
    return 'zoom';
  }
  if (svZoom > 1 && scanMode() === 'page'){
    ev.preventDefault();
    if (ev.shiftKey) svOx -= dy;          // molette horizontale au clavier
    else { svOx -= dx; svOy -= dy; }
    applyZoom();
    svPoke();
    return 'pan';
  }
  if (scanMode() === 'scroll' || pageOverflows()) return 'scroll';
  ev.preventDefault();
  if (!dy) return 'rien';
  svPoke();
  return tournerALaMolette(dy);
}
$('#svStage').addEventListener('wheel', onScanWheel, { passive:false });

$('#svIn').addEventListener('click', () => { zoomAt(innerWidth/2, innerHeight/2, svZoom * 1.35); svPoke(); });
$('#svOut').addEventListener('click', () => { zoomAt(innerWidth/2, innerHeight/2, svZoom / 1.35); svPoke(); });
$('#svLevel').addEventListener('click', () => { resetZoom(); svPoke(); });
addEventListener('resize', () => { if (!SV.hidden && svZoom > 1) applyZoom(); });
rendreFocusApresClic(SV);
addEventListener('keydown', (ev) => {
  if (SV.hidden || ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.matches('input,textarea,select')) return;
  if (ev.key === ' ' && ev.target.closest('button')) return;      // au clavier, le bouton agit

  const k = ev.key;
  // maintenues, seules les touches de page se repetent: p ou n sautaient dix chapitres
  if (ev.repeat && !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown',' ','PageDown','PageUp'].includes(k)) return;
  if (k === 'Escape'){ if (!$('#svAide').hidden){ $('#svAide').hidden = true; return; } closeScan(); return; }
  if (k === '?'){ basculerAideScans(); return; }
  const fwd = scanDir() === 'ltr' ? 'ArrowRight' : 'ArrowLeft';
  const bwd = scanDir() === 'ltr' ? 'ArrowLeft' : 'ArrowRight';
  /* En defilement, Espace et Page descendent d'un ecran: une page de webtoon
     fait plusieurs ecrans de haut, et sauter a la suivante en perdait le bas. */
  if (scanMode() === 'scroll' && (k === ' ' || k === 'PageDown' || k === 'PageUp')){
    ev.preventDefault();
    const st = $('#svStage');
    const sens = k === 'PageUp' || (k === ' ' && ev.shiftKey) ? -1 : 1;
    st.scrollBy({ top: sens * st.clientHeight * 0.9, behavior: douxOuNon() });
  }
  else if (k === fwd || k === ' ' || k === 'PageDown'){ ev.preventDefault(); goPage(1); }
  else if (k === bwd || k === 'PageUp'){ ev.preventDefault(); goPage(-1); }
  else if (k === 'n'){ nextChapter(); }
  else if (k === 'p'){ prevChapter(); }
  else if (k === '+' || k === '='){ zoomAt(innerWidth/2, innerHeight/2, svZoom * 1.35); }
  else if (k === '-'){ zoomAt(innerWidth/2, innerHeight/2, svZoom / 1.35); }
  else if (k === '0'){ resetZoom(); }
  svPoke();
});

/* Quitter la page (onglet ferme, appli quittee sur telephone): la page lue
   est notee tout de suite, sans attendre la minuterie. */
function noterScanEnPartant(){ if (svCtx){ clearTimeout(svSaveT); saveScanPos(); flushProgress(); } }
document.addEventListener('visibilitychange', () => { if (document.hidden) noterScanEnPartant(); });
addEventListener('pagehide', noterScanEnPartant);

/** Couvertures de chapitres: première page, chargée à l'approche. */
const coverObs = ('IntersectionObserver' in window) ? new IntersectionObserver(async (entries, obs) => {
  for (const en of entries){
    if (!en.isIntersecting) continue;
    obs.unobserve(en.target);
    en.target.dataset.obs = '2';              // servie: lacherVue n'y touche plus
    const hit = findChapter(en.target.dataset.cover);
    if (!hit || !hit.c.pages.length) continue;
    const src = await srcOf(hit.c.pages[0]);
    if (!src) continue;
    // l'image affichee, son URL blob ne sert plus: elle ne reste plus vivante
    // jusqu'a la fermeture de la page
    const rendre = () => { if (src.revoke) src.revoke(); };
    en.target.addEventListener('load', () => { en.target.classList.add('in'); rendre(); }, { once:true });
    en.target.addEventListener('error', rendre, { once:true });
    // par le lien, une copie reduite (~30 Ko) au lieu de la page entiere
    // (~550 Ko): le serveur ne la fait que pour la premiere page d'un chapitre
    const mini = urlAffiche(src.url, 400);
    en.target.src = mini === src.url ? mini : mini + '&couv=1';
  }
}, { rootMargin:'400px' }) : null;
function hydrateCovers(root){
  if (!coverObs) return;
  $$('img[data-cover]', root).forEach(im => { if (!im.dataset.obs){ im.dataset.obs = '1'; coverObs.observe(im); } });
}
