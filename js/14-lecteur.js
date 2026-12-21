/* 14-lecteur.js
 *
 * Le lecteur video: pistes, sous-titres, controles, generique, suivant.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ====================================================== lecteur ====== */
const V = $('#vid'), P = $('#player'), A = $('#altAud');

/* ------------------------------------------- langues et sous-titres --
   Chrome n'expose pas les pistes audio d'un MP4: on ne peut pas y changer de
   langue. La video garde donc sa piste d'origine — la VO — et toute autre
   langue arrive dans un fichier a cote, joue par un <audio> qu'on recale sur
   l'image. Les sous-titres, eux, sont de vrais <track> en .vtt. */
const NOM_LANGUE = { fr:'Français', en:'Anglais', de:'Allemand', es:'Espagnol',
                     it:'Italien', ja:'Japonais', pt:'Portugais', nl:'Néerlandais',
                     ru:'Russe', ar:'Arabe', ko:'Coréen', zh:'Chinois',
                     pl:'Polonais', id:'Indonésien', ms:'Malais', th:'Thaï',
                     vi:'Vietnamien', tr:'Turc', hi:'Hindi', he:'Hébreu',
                     sv:'Suédois', da:'Danois', fi:'Finnois', no:'Norvégien',
                     cs:'Tchèque', hu:'Hongrois', ro:'Roumain', el:'Grec',
                     uk:'Ukrainien' };
function nomLangue(code, rang){
  const c = String(code || '').toLowerCase();
  const n = c === 'und' ? 'Sous-titres' : NOM_LANGUE[c.slice(0,2)] || (c ? c.toUpperCase() : 'Piste');
  return rang > 1 ? n + ' (' + rang + ')' : n;
}
/** Deuxieme piste de meme langue: « Français (2) » plutot que deux « Français ». */
function numeroter(liste){
  const vus = {};
  return liste.map(c => {
    const b = String(c.lang).slice(0,2);
    vus[b] = (vus[b] || 0) + 1;
    return { c, label: nomLangue(c.lang, vus[b]) };
  });
}

let altRevoke = null, altLang = null, altT = null, subUrls = [], altN = 0;
/** L'element qui porte reellement le son: la piste a cote si elle joue. */
function sortie(){ return altLang ? A : V; }

function altStop(){
  altN++;                                 // un choix encore en chargement ne demarrera pas
  if (altT){ clearInterval(altT); altT = null; }
  try { A.pause(); } catch(e){}
  A.removeAttribute('src');
  try { A.load(); } catch(e){}
  if (altRevoke){ try { altRevoke(); } catch(e){} altRevoke = null; }
  altLang = null;
  V.muted = false;
}
/** Recale la piste sur l'image. Au-dela d'un quart de seconde, on l'entend.
    Hors calage force, seulement quand l'ecart tient depuis deux releves et que
    la piste a de quoi jouer: chaque deplacement relance une requete et un
    silence, et sur le partage le son hachait a force d'etre recale. */
let altEcarts = 0;
function altCaler(force){
  if (!altLang || !A.src) return;
  const ecart = Math.abs(A.currentTime - V.currentTime) > 0.25;
  altEcarts = ecart ? altEcarts + 1 : 0;
  if (force || (altEcarts >= 2 && A.readyState >= 3)){
    altEcarts = 0;
    try { A.currentTime = V.currentTime; } catch(e){}
  }
}
/* La piste a cote suit l'image: relancee si elle s'est arretee (fin du
   fichier puis retour en arriere, refus passager), rechargee si elle a fini
   — apres la fin, Chromium peut ne plus rendre le son d'un element (voir
   relancerEdit dans 13-fil-edits.js). */
function altSurveiller(){
  /* Une pause « technique » qui ne finit pas (la piste mise en pause entre-temps,
     ou prete sans l'avoir dit): l'image repart; apres 12 s, la piste trop
     lente est abandonnee pour la version originale. */
  if (pauseTechnique && altLang){
    if (A.paused || A.readyState >= 3){ pauseTechnique = false; V.play().catch(() => {}); }
    else if (Date.now() - pauseTechniqueDepuis > 12000){ pauseTechnique = false; altEchec('trop lente'); V.play().catch(() => {}); }
    return;
  }
  altCaler(false);
  if (!altLang || !A.src || V.paused) return;
  if (A.ended && V.currentTime < (A.duration || 0) - 0.5){
    const n = altN;
    A.load();
    A.addEventListener('loadedmetadata', () => { if (n === altN){ altCaler(true); A.play().catch(() => {}); } }, { once:true });
  } else if (A.paused && !A.ended && A.readyState >= 2) A.play().catch(() => {});
}
/* La piste ne vient pas (introuvable, codec que le navigateur ne lit pas, lecture
   refusee): on rend le son de la video et on le dit — avant, la video etait
   coupee d'office et l'on restait dans le silence. */
function altEchec(raison){
  if (!altLang) return;
  const nom = nomLangue(altLang);
  altChoisir(null, true);
  toast('Piste « ' + nom + ' » ' + raison + ' : retour à la version originale', 'bad');
}
A.addEventListener('error', () => { if (altLang && A.getAttribute('src')) altEchec('illisible'); });
/* iPhone: un element audio ne demarre que dans le geste de l'utilisateur.
   Le clic du menu l'« amorce » tout de suite, avant meme que la piste arrive. */
function amorcerAudio(){
  try { const p = A.play(); if (p) p.catch(() => {}); A.pause(); } catch(e){}
}
/* `auto`: la langue retenue reprise a l'ouverture d'un episode (ne change pas
   le choix enregistre). Le choix vaut pour la serie: « aud.<serie> ». */
async function altChoisir(cote, auto){
  const vol = sortie().volume, muet = sortie().muted;
  altStop();
  if (!auto && S.current){
    if (cote) store.set('aud.' + S.current.anime, cote.lang);
    else store.del('aud.' + S.current.anime);
  }
  if (cote){
    const n = altN;
    const s = await srcOf(cote);
    if (n !== altN){ if (s && s.revoke) s.revoke(); return; }   // autre choix entre-temps
    if (!s){ V.volume = vol; V.muted = muet; paintVol(); return toast('Piste audio introuvable : retour à la version originale', 'bad'); }
    altRevoke = s.revoke; altLang = cote.lang;
    A.src = s.url; A.load();
    A.playbackRate = V.playbackRate;
    /* La video ne se tait qu'une fois la piste prete a jouer (et calee): un
       fichier qui ne vient pas ne laisse plus l'image muette. */
    const partir = () => {
      if (n !== altN) return;
      V.muted = true;                     // la video ne fournit plus que l'image
      A.volume = vol; A.muted = muet;
      altCaler(true);
      if (!V.paused) A.play().catch((e) => { if (n === altN && e && e.name !== 'AbortError') altEchec('refusée par le navigateur'); });
      paintVol();
    };
    if (A.readyState >= 3) partir(); else A.addEventListener('canplay', partir, { once:true });
    altT = setInterval(altSurveiller, 1000);
  }
  sortie().volume = vol;
  sortie().muted = muet;
  paintVol();
  $('#pAudio').classList.toggle('marque', !!altLang);
  buildAudMenu();
}
/* Une attente de la piste met l'image en pause « technique », le temps qu'elle
   rattrape: ni icone pause, ni sauvegarde, et l'image repart seule. */
let pauseTechnique = false, pauseTechniqueDepuis = 0;
A.addEventListener('waiting', () => {
  if (!altLang || V.paused || pauseTechnique) return;
  pauseTechnique = true; pauseTechniqueDepuis = Date.now();
  V.pause();
});
A.addEventListener('playing', () => {
  if (pauseTechnique){ pauseTechnique = false; V.play().catch(() => {}); }
});
V.addEventListener('play',       () => { if (altLang){ altCaler(true); A.play().catch(()=>{}); } });
V.addEventListener('pause',      () => { if (altLang && !pauseTechnique) A.pause(); });
V.addEventListener('seeked',     () => altCaler(true));
V.addEventListener('ratechange', () => { if (altLang) A.playbackRate = V.playbackRate; });
// l'image attend: la piste aussi — sauf si c'est elle qu'on attend deja
V.addEventListener('waiting',    () => { if (altLang && !pauseTechnique) A.pause(); });
V.addEventListener('playing',    () => { if (altLang){ altCaler(true); A.play().catch(()=>{}); } });

function buildAudMenu(){
  const e = S.current;
  const pistes = numeroter((e && e.auds) || []);
  $('#audMenu').innerHTML =
    '<h4>Langue</h4>' +
    '<button data-aud="-1"' + (altLang ? '' : ' class="on"') + '>Version originale</button>' +
    pistes.map((p,i) => '<button data-aud="' + i + '"' +
      (altLang === p.c.lang ? ' class="on"' : '') + '>' + esc(p.label) + '</button>').join('');
  $$('[data-aud]', $('#audMenu')).forEach(b => b.addEventListener('click', () => {
    const i = +b.dataset.aud;
    if (i >= 0) amorcerAudio();
    altChoisir(i < 0 ? null : pistes[i].c);
  }));
  $('#pAudio').setAttribute('aria-expanded', String(!$('#audMenu').hidden));
  $$('[data-aud]', $('#audMenu')).forEach(b => { b.setAttribute('role', 'menuitemradio'); b.setAttribute('aria-checked', String(b.classList.contains('on'))); });
}
function buildSubMenu(){
  const pistes = [...V.textTracks];
  const actif = pistes.findIndex(t => t.mode !== 'disabled');
  $('#subMenu').innerHTML =
    '<h4>Sous-titres</h4>' +
    '<button data-sub="-1"' + (actif < 0 ? ' class="on"' : '') + '>Aucun</button>' +
    pistes.map((t,i) => '<button data-sub="' + i + '"' +
      (i === actif ? ' class="on"' : '') + '>' + esc(t.label || nomLangue(t.language)) +
      '</button>').join('') +
    // les sous-titres se deplacent au doigt: le dire, et offrir un retour en bas sans double-clic
    (pistes.length ? '<div class="msep"></div>' + (store.get('subpos', null)
      ? '<button data-subpos="">Remettre les sous-titres en bas</button>'
      : '<p class="mnote">Astuce : glisse les sous-titres pour les déplacer</p>') : '');
  const bas = $('#subMenu [data-subpos]');
  if (bas) bas.addEventListener('click', () => { store.set('subpos', null); placerSousTitres(posDefaut()); buildSubMenu(); });
  $$('[data-sub]', $('#subMenu')).forEach(b => b.addEventListener('click', () => {

    const i = +b.dataset.sub;
    stVoulue = i < 0 ? '' : (pistes[i].language || '');
    pistes.forEach((t,k) => { t.mode = k === i ? modeAllume() : 'disabled'; });
    suivrePiste(i < 0 ? null : pistes[i]);
    retenirSousTitres(stVoulue);
    $('#pSubs').classList.toggle('marque', i >= 0);
    buildSubMenu();
  }));
  $('#pSubs').setAttribute('aria-expanded', String(!$('#subMenu').hidden));
  $$('[data-sub]', $('#subMenu')).forEach(b => { b.setAttribute('role', 'menuitemradio'); b.setAttribute('aria-checked', String(b.classList.contains('on'))); });
}
/* Le choix vaut pour la serie (des sous-titres incrustes d'un cote, de la VO
   de l'autre), et devient la valeur des series qui n'en ont pas encore. */
function retenirSousTitres(l){
  if (S.current) store.set('sublang.' + S.current.anime, l);
  store.set('sublang', l);
}
function sousTitresRetenus(ep){
  const l = store.get('sublang.' + ep.anime, null);
  return l !== null ? l : store.get('sublang', null);
}
/* La touche C: eteint les sous-titres, ou rallume ceux d'avant — a defaut le
   francais complet de l'episode, a defaut la premiere piste. */
let stFrancais = '', stAvant = '';
function basculerSousTitres(){
  const pistes = [...V.textTracks];
  if (!pistes.length){ osd('Pas de sous-titres pour cet épisode'); return; }
  const existe = (l) => l && pistes.some(t => t.language === l);
  if (existe(stVoulue)){ stAvant = stVoulue; stVoulue = ''; }
  else stVoulue = [stAvant, stFrancais, pistes[0].language].find(existe) || '';
  retenirSousTitres(stVoulue);
  appliquerSousTitres();
  const p = pistes.find(t => stVoulue && t.language === stVoulue);
  osd(p ? 'Sous-titres : ' + (p.label || nomLangue(p.language)) : 'Sous-titres désactivés');
  if (!$('#subMenu').hidden) buildSubMenu();
}
/* La langue de sous-titres a afficher pour l'episode en cours. */
let stVoulue = '';
/**
 * Regle l'etat de TOUTES les pistes, pas seulement celle qu'on veut.
 *
 * Chrome active de lui-meme la premiere piste ajoutee a la video. Ne faire
 * qu'allumer la langue retenue laissait donc deux sous-titres a l'ecran — la
 * premiere piste, l'arabe par ordre alphabetique, et le francais — et sans
 * langue retenue, l'arabe seul. Chrome pouvant repasser apres nous, on
 * reapplique aussi quand la video charge et quand elle demarre.
 */
function appliquerSousTitres(){
  const pistes = [...V.textTracks];
  const i = stVoulue ? pistes.findIndex(t => t.language === stVoulue) : -1;
  pistes.forEach((t,k) => {
    const m = k === i ? modeAllume() : 'disabled';
    if (t.mode !== m) t.mode = m;
  });
  suivrePiste(i >= 0 ? pistes[i] : null);
  $('#pSubs').classList.toggle('marque', i >= 0);
}

/* ------------------------------------------ affichage des repliques --
   Chrome dessine les sous-titres sur un pave noir qu'on ne peut ni enlever
   proprement ni deplacer. La piste choisie reste donc en mode « hidden » —
   elle charge et suit le temps, sans rien dessiner — et c'est #pCues qui
   affiche ses repliques. Seule exception, le mini-lecteur: notre calque n'y
   va pas, Chrome reprend la main. */
const CUES = $('#pCues');
let pisteAffichee = null;
/* Le mini-lecteur et le plein ecran de l'iPhone (celui de la video, pas de la
   page): notre calque n'y va pas, Chrome ou Safari dessinent eux-memes. */
function modeAllume(){
  return document.pictureInPictureElement === V || V.webkitDisplayingFullscreen ? 'showing' : 'hidden';
}
/* Les repliques prevues en haut de l'ecran (panneaux, chansons) ont leur
   propre calque: empilees avec les dialogues, les deux devenaient illisibles. */
const CUES_HAUT = document.createElement('div');
CUES_HAUT.className = 'pcues pcues-haut';
CUES_HAUT.setAttribute('aria-hidden', 'true');
CUES.after(CUES_HAUT);
function enHaut(c){
  if (typeof c.line !== 'number') return false;
  return c.snapToLines ? c.line >= 0 && c.line < 4 : c.line <= 20;
}
function rendreReplique(){
  CUES.textContent = '';
  CUES_HAUT.textContent = '';
  const t = pisteAffichee;
  if (!t || !t.activeCues) return;
  for (const c of t.activeCues){
    const l = document.createElement('div');
    l.appendChild(c.getCueAsHTML ? c.getCueAsHTML() : document.createTextNode(c.text));
    (enHaut(c) ? CUES_HAUT : CUES).appendChild(l);
  }
}
V.addEventListener('webkitbeginfullscreen', () => appliquerSousTitres());
V.addEventListener('webkitendfullscreen', () => appliquerSousTitres());
function suivrePiste(t){
  if (pisteAffichee !== t){
    if (pisteAffichee) pisteAffichee.removeEventListener('cuechange', rendreReplique);
    pisteAffichee = t;
    if (t) t.addEventListener('cuechange', rendreReplique);
  }
  rendreReplique();
}
V.addEventListener('enterpictureinpicture', appliquerSousTitres);
V.addEventListener('leavepictureinpicture', appliquerSousTitres);

/* La place des sous-titres: glisser pour les deplacer, double-clic pour les
   remettre en bas. Retenue d'un episode et d'une visite a l'autre, en
   fraction de l'ecran pour tenir en plein ecran comme en fenetre. */
/* Sur telephone — debout, la barre tient sur deux lignes; couche, l'image est
   basse — on part un peu plus haut. Calcule a chaque fois: le telephone tourne. */
function posDefaut(){
  return { x:.5, y: matchMedia('(max-width:560px), (max-height:500px)').matches ? .78 : .88 };
}
function placerSousTitres(pos){
  CUES.style.left = (pos.x * 100) + '%';
  CUES.style.top  = (pos.y * 100) + '%';
}
placerSousTitres(store.get('subpos', null) || posDefaut());
matchMedia('(orientation:landscape)').addEventListener('change', () => {
  if (!store.get('subpos', null)) placerSousTitres(posDefaut());
});
(() => {
  let prise = null;
  CUES.addEventListener('pointerdown', (ev) => {
    if (ev.button) return;
    const r = P.getBoundingClientRect(), b = CUES.getBoundingClientRect();
    // l'ecart entre le doigt et le point d'ancrage (bas, milieu), garde pendant le geste
    prise = { r, dx: (b.left + b.width / 2) - ev.clientX, dy: b.bottom - ev.clientY };
    CUES.setPointerCapture(ev.pointerId);
    CUES.classList.add('prise');
    ev.preventDefault();
  });
  CUES.addEventListener('pointermove', (ev) => {
    if (!prise) return;
    const { r, dx, dy } = prise;
    const x = Math.min(.95, Math.max(.05, (ev.clientX + dx - r.left) / r.width));
    const y = Math.min(.98, Math.max(.08, (ev.clientY + dy - r.top) / r.height));
    prise.pos = { x, y };
    placerSousTitres(prise.pos);
    poke();
  });
  const lacher = () => {
    if (!prise) return;
    if (prise.pos) store.set('subpos', prise.pos);
    prise = null;
    CUES.classList.remove('prise');
  };
  CUES.addEventListener('pointerup', lacher);
  CUES.addEventListener('pointercancel', lacher);
  CUES.addEventListener('dblclick', (ev) => {
    ev.stopPropagation();
    store.set('subpos', null);
    placerSousTitres(posDefaut());
  });
})();
/* Un .srt ou un .ass ne sert que s'il n'y a pas de .vtt de la meme langue
   pour l'episode: le .vtt, fait expres pour le navigateur, passe devant. */
function pistesSousTitres(ep){
  const l = ep.subs || [];
  const vtt = new Set(l.filter(c => extOf(c.name || c.rel) === 'vtt').map(c => c.lang));
  return l.filter(c => extOf(c.name || c.rel) === 'vtt' || !vtt.has(c.lang));
}
/** Le texte d'une piste de sous-titres, lu sur le disque ou par le partage. */
async function texteSousTitres(c){
  if (c.ref && c.ref.kind === 'url'){
    const r = await fetch(c.ref.url);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return decoderSousTitres(await r.arrayBuffer());
  }
  const f = await fileOf(c);
  if (!f) throw new Error('introuvable');
  return decoderSousTitres(await f.arrayBuffer());
}
/** Les <track> d'un episode, avec la langue retenue la derniere fois.
    `force`: la langue a allumer pour cette ouverture (une replique trouvee
    dans les dialogues s'ouvre avec les sous-titres ou on l'a trouvee). */
async function poserSousTitres(ep, force){
  /* Eteindre avant de retirer: Chrome garde a l'ecran la derniere replique
     d'une piste qu'on enleve allumee, et l'episode suivant demarrait avec. */
  [...V.textTracks].forEach(t => { t.mode = 'disabled'; });
  suivrePiste(null);
  $$('track', V).forEach(t => t.remove());
  subUrls.forEach(u => { try { URL.revokeObjectURL(u); } catch(e){} });
  subUrls = [];
  /* Rien de retenu dans le navigateur (null): le francais. Une chaine vide,
     elle, veut dire qu'on a choisi « Aucun », et on la respecte.
     Quand il y a plusieurs pistes francaises, la plus lourde: l'autre ne porte
     que les passages forces (quelques lignes). Selon les episodes de Game of
     Thrones, la complete s'appelle « fr » ou « fr2 », d'ou la taille plutot
     que le nom. */
  const retenue = sousTitresRetenus(ep);
  let francais = '', poids = -1, nb = 0;
  stVoulue = retenue !== null ? retenue : '';
  for (const { c, label } of numeroter(pistesSousTitres(ep))){
    const ext = extOf(c.name || c.rel);
    /* Un .vtt sert par le reseau (bibliotheque partagee) se lit a
       son adresse: meme origine que la page, <track> l'accepte sans
       CORS. fileOf() n'ouvre que des fichiers locaux — sans ce
       detour, aucune piste n'arrivait en partage, et le bouton
       sous-titres restait eteint pour les series dont la video
       n'embarque pas de piste. */
    let url, taille = c.size || 0;
    if (ext !== 'vtt'){
      // converti en memoire: une piste illisible est sautee, les autres restent
      try {
        const vtt = versVtt(await texteSousTitres(c), ext);
        url = URL.createObjectURL(new Blob([vtt], { type: 'text/vtt' }));
        subUrls.push(url);
        taille = taille || vtt.length;
      } catch(e){ console.warn('Sous-titres illisibles :', c.rel || label, e); continue; }
    } else if (c.ref && c.ref.kind === 'url'){
      url = c.ref.url;
    } else {
      const f = await fileOf(c);
      if (!f) continue;
      url = URL.createObjectURL(f);
      subUrls.push(url);
      taille = f.size;
    }
    if (/^fr/i.test(c.lang) && taille > poids){ francais = c.lang; poids = taille; }
    const t = document.createElement('track');
    t.kind = 'subtitles'; t.label = label; t.srclang = c.lang; t.src = url;
    // un .vtt abime ou introuvable ne disait rien: on le dit, s'il est allume
    t.addEventListener('error', () => {
      console.warn('Sous-titres illisibles :', c.rel || label);
      if (S.current === ep && stVoulue === c.lang) osd('Sous-titres « ' + label + ' » illisibles');
    }, { once:true });
    V.appendChild(t);
    nb++;
  }
  if (retenue === null) stVoulue = francais;
  /* La langue retenue manque a cet episode: une piste de la meme langue
     (« en2 » pour « en »), sinon le francais — plutot que rien. Le choix
     retenu ne change pas: l'episode suivant le retrouve s'il l'a. */
  else if (retenue){
    const langs = (ep.subs || []).map(c => c.lang);
    if (!langs.includes(retenue))
      stVoulue = langs.find(l => String(l).slice(0, 2) === String(retenue).slice(0, 2)) || francais || '';
  }
  if (force && (ep.subs || []).some(c => c.lang === force)) stVoulue = force;
  stFrancais = francais;
  $('#pSubs').hidden = !nb;
  appliquerSousTitres();
}
/* Chrome reprend la main apres nous — a l'ajout des pistes, puis de nouveau au
   V.load() qui suit — et rallume la premiere. Plutot que de deviner quand,
   on le laisse faire et on corrige a chaque changement. Le menu met stVoulue
   a jour avant de toucher aux pistes: son choix, lui, n'est pas annule. */
V.textTracks.addEventListener('change', appliquerSousTitres);
V.textTracks.addEventListener('addtrack', () => setTimeout(appliquerSousTitres, 0));
let hideT, saveT, nextT, nextCount = 0;
/* La suite refusee (« Annuler » sur la carte) pour l'episode en cours: la
   carte ne revient plus — elle reapparaissait au timeupdate suivant — et la
   fin de l'episode ne lance plus le suivant toute seule. N ou le bouton
   « episode suivant » le lancent toujours. Oublie a l'ouverture d'un episode. */
let suiteRefusee = false;

/* Chaque ouverture prend un numero; apres chaque attente, celle qui n'est
   plus la derniere s'arrete sans rien poser. Deux ouvertures rapprochees (N
   maintenu, double clic) ou une fermeture pendant le chargement laissaient
   sinon la video d'un episode sous le nom d'un autre — et la progression
   allait a la mauvaise cle. closePlayer prend un numero aussi. */
let ouverturePlayer = 0;
/* `opts.a`: la seconde ou commencer (une replique trouvee dans les
   dialogues), a la place de la reprise. `opts.st`: la langue de sous-titres
   a allumer pour cette fois, sans changer celle retenue. */
async function openPlayer(ep, opts){
  opts = opts || {};
  const jeton = ++ouverturePlayer;
  const perime = () => jeton !== ouverturePlayer;
  const a = S.byKey.get(ep.anime);
  S.current = ep;
  brancherSessionMedia(true);
  majSessionMedia(ep);

  S.queue = a ? a.episodes : [ep];
  const dejaOuvert = !P.hidden;
  P.hidden = false;
  // la tuile cliquee rend le focus: sinon Espace la recliquait derriere le lecteur
  if (!dejaOuvert) prendreFocus(P);
  // d'un episode a l'autre, l'adresse suit (F5 rouvrait l'episode d'avant)
  else if (typeof synchroniser === 'function') synchroniser();
  document.body.style.overflow = 'hidden';
  $('#pErr').hidden = true;
  $('#pTitle').textContent = (a ? a.title : ep.anime);
  $('#pSub').textContent = [seasonLabel(ep.seasonKey), ep.title, fmtSize(ep.size)].filter(Boolean).join(' · ');
  suiteRefusee = false;
  finAtteinte = false;
  segSaute = { intro:false, fin:false };
  arriveeParSaut = null;
  lectureFin = 0; dernierReleve = null; dureeTs = null;
  if (typeof bilanNouvelleSeance === 'function') bilanNouvelleSeance();   // relancer un episode, c'est le revoir
  derniereBonne = 0; reprisesAuto = 0; pauseTechnique = false;
  attenteFin();
  diagnostic.fait = false;
  hideNext();
  hideSkip();
  segInside = { intro:false, fin:false };
  MENUS.forEach(k => { $(k).hidden = true; });
  showCenter(false);

  cleanupSource();
  altStop();
  $('#pAudio').hidden = !(ep.auds && ep.auds.length);
  $('#pAudio').classList.remove('marque');
  await poserSousTitres(ep, opts.st);
  if (perime()) return;
  const src = await srcOf(ep);
  if (perime()){ if (src && src.revoke) src.revoke(); return; }
  if (!src) return estInvite()
    ? playerError('Épisode indisponible', 'Cet épisode n’est pas disponible pour le moment. Préviens la personne qui partage.', actionSuivant())
    : playerError('Fichier introuvable', 'Le fichier a peut-être été déplacé. Relance un scan du dossier.');
  S.srcUrl = src.url;
  S.srcRevoke = src.revoke;

  if (ep.play === 'ts'){
    await playTS(src.url, ep); if (perime()) return;
    // le decodeur des .ts ne sait pas se deplacer dans un fichier: autant le dire
    osd('Fichier .ts : pas de reprise ni de saut', true);
    setTimeout(() => { if (S.current === ep) osd(''); }, 3500);
  }
  else {
    const direct = urlDirecte(ep);
    S.replier = direct ? src.url : null;
    if (direct) S.srcUrl = direct;
    V.src = direct || src.url;
    V.load();
  }
  S.switching = false;

  const p = getProgress(ep);
  // reprendre ou l'on s'etait arrete, meme sur un episode deja vu; arrive au
  // bout (les 15 dernieres secondes), on repart du debut
  const seekTo = isFinite(opts.a) && opts.a > 0 ? opts.a
               : p && p.t > 20 && (!p.d || p.t < p.d - 15) ? p.t : 0;

  const start = () => {
    if (S.current !== ep) return;                 // un autre épisode a été lancé entre-temps
    if (seekTo) { try { V.currentTime = seekTo; } catch(e){} }
    V.play().catch(() => showCenter(true));
  };
  if (V.readyState >= 1) start();
  else V.addEventListener('loadedmetadata', start, { once:true });

  V.volume = store.get('vol', 1);
  A.volume = V.volume;
  // le son coupe reste coupe d'un episode a l'autre (la nuit, il revenait a fond)
  V.muted = !!store.get('muet', false);
  // la langue choisie pour cette serie, si l'episode l'a (« en2 » vaut pour « en »)
  const voulue = store.get('aud.' + ep.anime, null);
  if (voulue && ep.auds && ep.auds.length){
    const piste = ep.auds.find(c => c.lang === voulue) ||
                  ep.auds.find(c => String(c.lang).slice(0, 2) === String(voulue).slice(0, 2));
    if (piste) altChoisir(piste, true);
  }
  V.playbackRate = store.get('rate', 1);
  $('#pRate').textContent = (V.playbackRate + '').replace('.',',') + '×';
  $('#pVol').value = V.volume;
  paintVol();
  poke();
}

function cleanupSource(){
  altStop();
  dropPeek();
  S.switching = true;                 // évite un faux « lecture impossible » pendant le changement
  if (S.tsPlayer){ try { S.tsPlayer.destroy(); } catch(e){} S.tsPlayer = null; }
  try { V.pause(); } catch(e){}
  V.removeAttribute('src');
  try { V.load(); } catch(e){}
  if (S.srcRevoke){ try { S.srcRevoke(); } catch(e){} S.srcRevoke = null; }
  S.srcUrl = null; S.replier = null;
  P.classList.remove('jouant');
}

function closePlayer(){
  ouverturePlayer++;                    // une ouverture encore en route ne posera rien
  finirEpisode(false);

  flushProgress();
  cleanupSource();
  P.hidden = true;
  document.body.style.overflow = '';
  clearTimeout(nextT);
  attenteFin();
  // les touches media du clavier et du casque reviennent au reste de la page
  brancherSessionMedia(false);
  if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
  render();
  // un episode regarde: le moment de proposer un compte (une fois, s'il y a lieu)
  if (store.keys().some(k => /^pg\./.test(k))){
    if (S.shared) protegerStockage();
    if (typeof inviterCompte === 'function') inviterCompte();
  }
  rendreFocus();
}

/* ---- lecture des .ts via mpegts.js (chargé seulement si nécessaire) - */
const TS_SRC = ['assets/mpegts.js'];
/* assets/mpegts.js est dans le depot (1.8.0, licence Apache 2.0 a cote):
   le lecteur n'a pas besoin d'internet pour un .ts. Les copies des CDN ne
   servent plus de repli: un script venu d'ailleurs, sans empreinte, aurait eu
   tous les droits de la page (et la politique du partage le refuse). Une
   source qui ne repond pas en 15 s abandonne, au lieu de laisser le sablier
   tourner. */
function loadScript(src, delai){
  return new Promise((res, rej) => {
    const s = document.createElement('script');
    const t = setTimeout(() => { s.remove(); rej(new Error('délai : ' + src)); }, delai || 15000);
    s.src = src; s.async = true;
    s.onload = () => { clearTimeout(t); res(true); };
    s.onerror = () => { clearTimeout(t); rej(new Error(src)); };
    document.head.appendChild(s);
  });
}
/* Un seul chargement a la fois; un echec n'est pas definitif: la prochaine
   ouverture d'un .ts reessaie (le reseau a pu revenir). */
let tsCharge = null;
function ensureTS(){
  if (S.tsReady === true) return Promise.resolve(true);
  if (!tsCharge) tsCharge = (async () => {
    for (const src of TS_SRC){
      try {
        await loadScript(src);
        if (window.mpegts && window.mpegts.isSupported()){ S.tsReady = true; return true; }
      } catch(e){ /* source suivante */ }
    }
    S.tsReady = false;
    tsCharge = null;
    return false;
  })();
  return tsCharge;
}
async function playTS(url, ep){
  $('#pErr').hidden = false;
  $('#pErrBox').innerHTML = '<div class="spinner"></div><h3>Préparation du flux MPEG-TS…</h3>' +
    '<p>Les fichiers .ts ne sont pas lus nativement par le navigateur : on charge le décodeur.</p>';
  const ok = await ensureTS();
  if (!ok) return tsFallback(ep);
  if (S.current !== ep) return;
  try {
    /* Le demultiplexage dans un worker, sur le partage (en file://, son URL blob:
       peut etre refusee): l'interface ne saccade plus pendant la lecture. */
    const player = window.mpegts.createPlayer(
      { type:'mpegts', isLive:false, url },
      { enableWorker: /^https?:$/.test(location.protocol), lazyLoad:false, autoCleanupSourceBuffer:true, fixAudioTimestampGap:true }
    );
    S.tsPlayer = player;
    S.tsInfo = null;
    // les codecs du fichier: la commande proposee en cas d'echec en depend
    player.on(window.mpegts.Events.MEDIA_INFO, (info) => { S.tsInfo = info || null; });
    player.on(window.mpegts.Events.ERROR, (type, detail) => tsFallback(ep, true, [type, detail].filter(Boolean).join(' · ')));
    player.attachMediaElement(V);
    player.load();
    $('#pErr').hidden = true;
  } catch(e){
    tsFallback(ep, true);
  }
}
/* `decode`: le decodeur est la mais ce fichier lui resiste — ce n'est pas
   une affaire de connexion. */
/* La commande ffmpeg qui rend un fichier lisible: une recopie quand seul le
   conteneur gene, le son seul en AAC quand c'est lui (AC-3, DTS...), l'image
   en H.264 pour du MPEG-2 (enregistrement tele). Entre apostrophes, comme
   PowerShell les lit: rien n'y est interprete — entre guillemets, un nom
   piege ($(...), `) faisait executer du code a qui collait la commande. */
function commandeFfmpeg(ep, codecs){
  const name = ep.rel.split('/').pop();
  const q = (s) => "'" + String(s).replace(/'/g, "''") + "'";
  const v = String((codecs && codecs.video) || '').toLowerCase(), a = String((codecs && codecs.audio) || '').toLowerCase();
  const image = /mpeg-?2|mp2v|h262|vc-?1/.test(v) ? '-c:v libx264 -crf 18' : '-c:v copy';
  const son = !a || /aac|mp4a|opus/.test(a) ? '-c:a copy' : '-c:a aac -b:a 192k';
  const opts = image === '-c:v copy' && son === '-c:a copy' ? '-c copy' : image + ' ' + son;
  return { cmd: 'ffmpeg -i ' + q(ep.rel) + ' ' + opts + ' ' + q(baseOf(name) + '.mp4'), recopie: opts === '-c copy' };
}
/* Ce qu'un invite peut faire d'une erreur: rien sur le fichier, mais passer a
   la suite. Les consignes (scan, conversion, commande) sont pour l'hote. */
/* La premiere fois qu'un episode a ete regarde sur un lien, la page demande au
   navigateur de ne pas effacer son stockage (Safari le fait apres 7 jours sans
   visite, Android quand la place manque): sans compte, c'est toute la
   progression. Chrome repond sans rien montrer, Firefox peut demander. */
function protegerStockage(){
  if (protegerStockage.fait || !/^https?:$/.test(location.protocol)) return;
  protegerStockage.fait = true;
  try {
    if (navigator.storage && navigator.storage.persist)
      navigator.storage.persisted().then(oui => oui || navigator.storage.persist()).catch(() => {});
  } catch(e){}
}
function estInvite(){ return !!S.shared && !S.estHote; }
function actionSuivant(){
  return nextEpisode() ? [['Épisode suivant', () => playNext(true)]] : [];
}
function tsFallback(ep, decode, detail){
  if (S.current !== ep || P.hidden) return;
  if (estInvite()) return playerError('Lecture impossible ici',
    'Ce fichier ne se lit pas dans un navigateur. Préviens la personne qui partage : elle peut le convertir.', actionSuivant());
  const info = S.tsInfo || {};
  const { cmd, recopie } = commandeFfmpeg(ep, { video: info.videoCodec, audio: info.audioCodec });
  $('#pErr').hidden = false;
  $('#pErrBox').innerHTML =
    '<h3>Ce .ts ne peut pas être lu ici</h3>' +
    (decode
      ? '<p>Le décodeur d\'appoint n\'arrive pas à lire ce fichier.<br>'
      : '<p>Le MPEG-TS n\'est pas décodé nativement par les navigateurs, et le décodeur d\'appoint n\'a pas pu être chargé.<br>') +
    (recopie ? 'Convertis-le en .mp4 — c\'est une simple recopie, sans perte de qualité ni ré-encodage :'
             : 'Convertis-le en .mp4 (son codec n\'est pas lu par les navigateurs : il faut le réencoder) :') +
    ' depuis le dossier <code>videos</code>, ou avec <b>Convertir-Video.bat</b>.</p>' +
    '<div class="cmd"><code>' + esc(cmd) + '</code><button class="btn btn-ghost" id="cpCmd">Copier</button></div>' +
    '<p style="font-size:.85rem">Il se lit aussi tel quel dans VLC ou MPV.' +
    (detail ? '<br><span style="opacity:.6">' + esc(detail) + '</span>' : '') + '</p>' +
    '<button class="btn btn-ghost" id="errBack">Retour</button>';
  const cp = $('#cpCmd');
  cp && cp.addEventListener('click', () => {
    navigator.clipboard.writeText(cmd).then(() => toast('Commande copiée', 'ok'), () => toast('Copie impossible', 'bad'));
  });
  const bk = $('#errBack');
  bk && bk.addEventListener('click', closePlayer);
}
/* `actions`: des boutons en plus de « Retour » — [libelle, que faire]. */
function playerError(title, msg, actions){
  $('#pErr').hidden = false;
  $('#pErrBox').innerHTML = '<h3>' + esc(title) + '</h3><p>' + esc(msg) + '</p>' +
    (actions || []).map((a, i) => '<button class="btn btn-primary" data-err="' + i + '">' + esc(a[0]) + '</button> ').join('') +
    '<button class="btn btn-ghost" id="errBack">Retour</button>';
  $('#errBack').addEventListener('click', closePlayer);
  $$('[data-err]', $('#pErrBox')).forEach(b => b.addEventListener('click', () => {
    $('#pErr').hidden = true; actions[+b.dataset.err][1]();
  }));
  const premier = $('#pErrBox button');
  if (premier) premier.focus({ preventScroll: true });
}
/* Reprendre a la meme seconde, sur la meme source: une coupure du reseau, un
   morceau abime qu'on enjambe. */
function reprendreA(t, jouer){
  const ep = S.current;
  if (!ep || !S.srcUrl) return;
  V.src = S.srcUrl; V.load();
  V.addEventListener('loadedmetadata', () => {
    if (S.current !== ep) return;
    try { V.currentTime = Math.min(t, (V.duration || t) - 1); } catch(e){}
    appliquerSousTitres();
    if (jouer) V.play().catch(() => showCenter(true));
  }, { once:true });
}

/* --------------------------------------------------- contrôles ------ */
const ICON_PLAY  = '<svg width="21" height="21" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>';
const ICON_PAUSE = '<svg width="21" height="21" viewBox="0 0 24 24" fill="currentColor"><path d="M6 4h4v16H6zM14 4h4v16h-4z"/></svg>';
const ICON_BIG   = '<svg width="34" height="34" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg>';
const ICON_VOL   = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 8.5a4.5 4.5 0 0 1 0 7"/></svg>';
const ICON_MUTE  = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M4 9h4l5-4v14l-5-4H4z"/><path d="m17 9 5 6m0-6-5 6"/></svg>';
$('#pBig').innerHTML = ICON_BIG;
$('#pPlay').innerHTML = ICON_PLAY;

function showCenter(on){ $('#pBig').classList.toggle('show', !!on); }
/* Lancer la lecture: une pause qui suit tout de suite (Espace tape deux
   fois, la touche media) interrompt la promesse de play(); ce n'est pas une
   erreur, et ce qu'elle refuse vraiment (autoplay) remet le bouton central. */
function lire(){ return V.play().catch((e) => { if (e && e.name !== 'AbortError') showCenter(true); }); }
function poke(){
  P.classList.remove('hide-ui');
  clearTimeout(hideT);
  hideT = setTimeout(() => { if (!V.paused && $('#pErr').hidden) P.classList.add('hide-ui'); }, 2800);
}
/* Jamais les commandes du navigateur par-dessus les notres: Chrome les offre
   au clic droit sur la video (« Afficher les commandes »), une extension peut
   les poser. Un ami voyait ainsi deux barres de lecture superposees. Le menu
   du navigateur ne s'ouvre plus sur la video, et l'attribut est retire des
   qu'il apparait — sur le lecteur comme dans le fil d'edits. */
function sansCommandesNatives(v){
  if (!v || v.dataset.sansNatif) return;
  v.dataset.sansNatif = '1';
  v.controls = false;
  v.addEventListener('contextmenu', (ev) => ev.preventDefault());
  new MutationObserver(() => { if (v.controls) v.controls = false; })
    .observe(v, { attributes: true, attributeFilter: ['controls'] });
}
sansCommandesNatives(V);
new MutationObserver(() => document.querySelectorAll('#edRail video').forEach(sansCommandesNatives))
  .observe(document.getElementById('edRail'), { childList: true, subtree: true });
P.addEventListener('mousemove', poke);

/* Au doigt, les commandes cachees ne se touchent pas a l'aveugle: le premier
   tap les fait seulement revenir. Avant, le tap reveillait l'interface (le
   mousemove emule arrive avant le clic) puis touchait le bouton dessous — la
   croix fermait le lecteur, « suivant » changeait d'episode. Et toucher
   l'image quand l'interface est cachee la montre, comme sur YouTube, au lieu
   de mettre en pause sans rien voir. */
/* Au doigt, sur l'image, les gestes d'une appli video:
 *  - un tap: pause / lecture (ou, interface cachee, la faire revenir);
 *  - un double-tap sur le tiers gauche ou droit: -10 / +10 s, et chaque tap
 *    de plus dans la foulee ajoute 10 s, comme sur YouTube;
 *  - un double-tap au centre: plein ecran.
 * Un tap simple attend un quart de seconde, le temps de savoir s'il est double.
 * A la souris rien ne change: clic = pause, double-clic = plein ecran. */
let toucherReveil = 0, dernierType = 'mouse';
let tapAttente = null, dernierTap = { t: 0, zone: null }, serieSaut = null;
P.addEventListener('pointerdown', (ev) => {
  dernierType = ev.pointerType || 'mouse';
  if (dernierType !== 'mouse' && P.classList.contains('hide-ui')) toucherReveil = Date.now();
}, true);
function zoneTap(x){
  const r = P.getBoundingClientRect();
  return x < r.left + r.width / 3 ? -1 : x > r.right - r.width / 3 ? 1 : 0;
}
P.addEventListener('click', (ev) => {
  if (geste.consomme){ geste.consomme = false; ev.stopPropagation(); ev.preventDefault(); return; }
  if (dernierType === 'mouse') return;
  const cache = Date.now() - toucherReveil < 700;
  const surImage = ev.target === V || ev.target === P;
  if (!surImage){
    // une commande cachee touchee a l'aveugle: on montre l'interface, sans l'activer
    if (cache && !ev.target.closest('.pcues')){ toucherReveil = 0; ev.stopPropagation(); ev.preventDefault(); poke(); }
    return;
  }
  ev.stopPropagation(); ev.preventDefault();
  const zone = zoneTap(ev.clientX), maintenant = Date.now();
  if (zone && serieSaut && serieSaut.zone === zone && maintenant - serieSaut.t < 700){
    serieSaut.t = maintenant; skip(zone * 10); return;
  }
  if (tapAttente && maintenant - dernierTap.t < 300 && zone === dernierTap.zone){
    clearTimeout(tapAttente); tapAttente = null;
    if (zone){ serieSaut = { zone, t: maintenant }; skip(zone * 10); } else toggleFull();
    return;
  }
  dernierTap = { t: maintenant, zone };
  toucherReveil = 0;
  clearTimeout(tapAttente);
  tapAttente = setTimeout(() => {
    tapAttente = null;
    if (cache) poke(); else { V.paused ? lire() : V.pause(); poke(); }
  }, 280);
}, true);
P.addEventListener('click', (ev) => {
  if (ev.target === V || ev.target === P){ V.paused ? lire() : V.pause(); poke(); }
});

P.addEventListener('dblclick', (ev) => {
  if (dernierType !== 'mouse') return;          // au doigt, le double-tap est gere plus haut
  if (ev.target === V || ev.target === P) toggleFull();
});

/* Deux gestes de plus sur l'image, comme dans les applis video:
 *  - rester appuye: lecture en 2x tant que le doigt (ou le bouton) reste pose;
 *  - au doigt, glisser de haut en bas: le volume. Pas sur iPhone, ou une page
 *    ne regle pas le volume: seuls les boutons du telephone le font.
 * Le clic qui suit le geste est avale: lacher l'appui long ne met pas en pause. */
const geste = { id: null, x: 0, y: 0, t: null, rapide: false, vol: null, consomme: false, avant: 1 };
P.addEventListener('pointerdown', (ev) => {
  if (ev.button || (ev.target !== V && ev.target !== P)) return;
  clearTimeout(geste.t);
  Object.assign(geste, { id: ev.pointerId, x: ev.clientX, y: ev.clientY, rapide: false, vol: null, consomme: false });
  geste.t = setTimeout(() => {
    geste.t = null;
    if (V.paused || geste.id === null) return;
    geste.rapide = true; geste.consomme = true; geste.avant = V.playbackRate;
    V.playbackRate = 2;
    osd('2× ▸▸', true);
  }, 450);
});
P.addEventListener('pointermove', (ev) => {
  if (ev.pointerId !== geste.id || geste.rapide) return;
  if (geste.vol === null){
    const dx = ev.clientX - geste.x, dy = ev.clientY - geste.y;
    if (Math.hypot(dx, dy) < 14) return;
    clearTimeout(geste.t); geste.t = null;
    // la souris, un iPhone, ou un balayage de cote: ce n'est pas le volume
    if (ev.pointerType === 'mouse' || !VOLUME_REGLABLE || Math.abs(dy) < Math.abs(dx) * 1.5){ geste.id = null; return; }
    const o = sortie();
    geste.vol = o.muted ? 0 : o.volume; geste.y = ev.clientY; geste.consomme = true;
  }
  const o = sortie();
  o.volume = Math.max(0, Math.min(1, geste.vol - (ev.clientY - geste.y) / (P.clientHeight * .6)));
  o.muted = o.volume === 0;
  $('#pVol').value = o.volume; paintVol();
  osd('Volume ' + Math.round(o.volume * 100) + ' %');
});
function finGeste(ev){
  if (ev.pointerId !== geste.id) return;
  clearTimeout(geste.t); geste.t = null; geste.id = null;
  if (geste.rapide){ geste.rapide = false; V.playbackRate = geste.avant; osd(''); }
  if (geste.vol !== null){ store.set('vol', sortie().volume); geste.vol = null; }
}
P.addEventListener('pointerup', finGeste);
P.addEventListener('pointercancel', finGeste);

/* Ce qu'un raccourci ou un geste vient de changer — vitesse, volume,
   sous-titres — s'affiche un instant au milieu de l'image. */
let osdT = 0;
function osd(texte, tenir){
  const el = $('#pOsd');
  clearTimeout(osdT);
  if (!texte){ el.classList.remove('on'); return; }
  el.textContent = texte;
  el.classList.add('on');
  if (!tenir) osdT = setTimeout(() => el.classList.remove('on'), 900);
}

/* L'ecran ne s'eteint pas pendant qu'on regarde: un telephone se mettait en
   veille au milieu d'un episode. Rendu a la pause, repris au retour. */
let verrouEcran = null;
async function garderEcranAllume(){
  if (!('wakeLock' in navigator) || verrouEcran || V.paused || P.hidden || document.hidden) return;
  try {
    verrouEcran = await navigator.wakeLock.request('screen');
    verrouEcran.addEventListener('release', () => { verrouEcran = null; });
  } catch(e){ verrouEcran = null; }
}
function relacherEcran(){ if (verrouEcran){ verrouEcran.release().catch(() => {}); verrouEcran = null; } }
V.addEventListener('play', garderEcranAllume);
V.addEventListener('pause', relacherEcran);
document.addEventListener('visibilitychange', () => { if (!document.hidden) garderEcranAllume(); });

/* L'ecran verrouille, les notifications, les touches media du clavier et des
   ecouteurs: le titre de l'episode, sa jaquette, et les boutons lecture,
   -10 / +10 s, suivant. */
function majSessionMedia(ep){
  if (!('mediaSession' in navigator) || !ep) return;
  const a = S.byKey.get(ep.anime);
  const jaquette = a && a.art && artUrls.get(a.art.rel);
  try {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: titreEpisode(ep), artist: a ? a.title : '', album: seasonLabel(ep.seasonKey) || 'Netflox',
      artwork: jaquette && !/^blob:/.test(jaquette)
        ? [{ src: new URL(jaquette, location.href).href, sizes: '512x512' }]
        : [{ src: new URL('icones/netflox-512.png', location.href).href, sizes: '512x512', type: 'image/png' }]
    });
  } catch(e){}
}
/* Les gestionnaires valent pour toute la page: branches a l'ouverture du
   lecteur, retires a sa fermeture. Avant, « piste suivante » sur le casque
   rouvrait le lecteur depuis le fil d'edits, et lecture/pause visait une
   video vide. */
const ACTIONS_MEDIA = [['play', () => lire()], ['pause', () => V.pause()],
  ['seekbackward', (d) => skip(-((d && d.seekOffset) || 10))], ['seekforward', (d) => skip((d && d.seekOffset) || 10)],
  ['seekto', (d) => { if (d && isFinite(d.seekTime)) V.currentTime = d.seekTime; }],
  ['nexttrack', () => playNext(true)]];
function brancherSessionMedia(on){
  if (!('mediaSession' in navigator)) return;
  const ms = navigator.mediaSession;
  ACTIONS_MEDIA.forEach(([k, f]) => { try { ms.setActionHandler(k, on ? f : null); } catch(e){} });
  if (!on){ try { ms.metadata = null; ms.playbackState = 'none'; } catch(e){} }
}
if ('mediaSession' in navigator){
  const ms = navigator.mediaSession;
  let positionT = 0;
  V.addEventListener('timeupdate', () => {
    if (Date.now() - positionT < 5000 || !isFinite(V.duration) || !V.duration) return;
    positionT = Date.now();
    try { ms.setPositionState({ duration: V.duration, playbackRate: V.playbackRate || 1, position: Math.min(V.currentTime, V.duration) }); } catch(e){}
  });
}
rendreFocusApresClic(P);
$('#pClose').addEventListener('click', closePlayer);
$('#pPlay').addEventListener('click', () => V.paused ? lire() : V.pause());
$('#pBig').addEventListener('click', () => lire());
$('#pBack').addEventListener('click', () => skip(-10));
$('#pFwd').addEventListener('click', () => skip(10));
$('#pNext').addEventListener('click', () => playNext(true));
$('#pFull').addEventListener('click', toggleFull);
$('#pPip').addEventListener('click', () => {
  if (document.pictureInPictureElement) document.exitPictureInPicture().catch(()=>{});
  else V.requestPictureInPicture && V.requestPictureInPicture().catch(() => toast('Mini-lecteur indisponible', 'bad'));
});
/* le volume agit sur ce qui sonne: la video, ou la piste a cote quand elle
   a pris le relais. La video reste coupee tant qu'une autre langue joue. */
function basculerSon(){ const o = sortie(); o.muted = !o.muted; store.set('muet', o.muted); paintVol(); return o; }
$('#pMute').addEventListener('click', basculerSon);
$('#pVol').addEventListener('input', (ev) => {
  const o = sortie();
  o.volume = parseFloat(ev.target.value); o.muted = o.volume === 0;
  store.set('vol', o.volume); store.set('muet', o.muted); paintVol();
});
function paintVol(){
  const o = sortie();
  const coupe = o.muted || o.volume === 0;
  $('#pMute').innerHTML = coupe ? ICON_MUTE : ICON_VOL;
  $('#pMute').dataset.tip = coupe ? 'Remettre le son (M)' : 'Couper le son (M)';
  $('#pMute').setAttribute('aria-label', coupe ? 'Remettre le son' : 'Couper le son');
}

const RATES = [0.75, 1, 1.25, 1.5, 1.75, 2];
function choisirVitesse(r){
  V.playbackRate = r;
  store.set('rate', r);
  const txt = (r + '').replace('.',',') + '×';
  $('#pRate').textContent = txt;
  osd('Vitesse ' + txt);
}
$('#pRate').addEventListener('click', () => {
  const i = RATES.indexOf(V.playbackRate);
  choisirVitesse(RATES[(i + 1) % RATES.length]);
});
/* < et >: un cran plus lent ou plus rapide, sans faire le tour */
function vitesseDe(sens){
  if (geste.rapide) return;
  const r = V.playbackRate;
  const n = sens > 0 ? RATES.find(x => x > r + 1e-6) : [...RATES].reverse().find(x => x < r - 1e-6);
  if (n) choisirVitesse(n); else osd('Vitesse ' + (r + '').replace('.',',') + '×');
}

/* Duree inconnue (NaN, metadonnees pas encore la) ou infinie (flux .ts en
   cours d'analyse): on saute sans borne haute plutot que de retomber a 0. */
function skip(d){
  const fin = isFinite(V.duration) && V.duration > 0 ? V.duration : Infinity;
  const cible = Math.max(0, Math.min(fin, V.currentTime + d));
  if (isFinite(cible)) V.currentTime = cible;
  const fb = $(d < 0 ? '#fbBack' : '#fbFwd');
  fb.classList.add('on');
  setTimeout(() => fb.classList.remove('on'), 420);
  poke();
}
function toggleFull(){
  if (document.fullscreenElement){ document.exitFullscreen().catch(()=>{}); return; }
  // l'iPhone n'a que le plein ecran de la video elle-meme
  if (!P.requestFullscreen){
    if (V.webkitEnterFullscreen){ try { V.webkitEnterFullscreen(); } catch(e){ toast('Plein écran refusé', 'bad'); } }
    else toast('Plein écran indisponible ici', 'bad');
    return;
  }
  P.requestFullscreen().then(tournerEnPaysage, () => toast('Plein écran refusé', 'bad'));
}
/* Sur telephone, le plein ecran couche aussi l'image, comme une appli video.
   Android le permet; l'iPhone ne laisse pas une page choisir, il suit le
   capteur. Une video plus haute que large (rare) reste debout. */
function tournerEnPaysage(){
  if (!matchMedia('(pointer:coarse)').matches) return;
  if (V.videoWidth && V.videoWidth < V.videoHeight) return;
  try { screen.orientation.lock('landscape').catch(() => {}); } catch(e){}
}
document.addEventListener('fullscreenchange', () => {
  if (!document.fullscreenElement) try { screen.orientation.unlock(); } catch(e){}
});

V.addEventListener('play',  () => {
  $('#pPlay').innerHTML = ICON_PAUSE; $('#pPlay').dataset.tip = 'Pause (K)'; $('#pPlay').setAttribute('aria-label', 'Pause');
  showCenter(false); P.classList.add('jouant'); poke();
  if (carteSuivante()) nextLancer();          // le compte a rebours repart avec la video
});
V.addEventListener('pause', () => {
  if (pauseTechnique) return;                 // la piste a cote rattrape: ce n'est pas une vraie pause
  $('#pPlay').innerHTML = ICON_PLAY; $('#pPlay').dataset.tip = 'Lecture (K)'; $('#pPlay').setAttribute('aria-label', 'Lecture');
  showCenter(true); P.classList.remove('hide-ui', 'jouant'); clearTimeout(hideT);
  clearTimeout(nextT);                        // en pause, la carte attend: rien ne part tout seul
  attenteFin();
  saveNow(); flushProgress();                 // moment calme: on pose la progression sur le disque
});
/* « Vu » se merite: les secondes vraiment jouees au-dela de 90 % (lecture
   continue, sans saut entre deux releves). Jeter un oeil a la fin, ou taper 9
   par erreur, ne marque plus l'episode vu pour toujours. */
let lectureFin = 0, dernierReleve = null;
function compterLectureFin(){
  const t = V.currentTime, d = V.duration;
  if (dernierReleve != null && !V.paused && isFinite(d) && d > 0 && t / d >= SEUIL_VU){
    const pas = t - dernierReleve;
    if (pas > 0 && pas < 1.5 * (V.playbackRate || 1) + 0.5) lectureFin += pas;
  }
  dernierReleve = t;
}
V.addEventListener('timeupdate', () => {
  paintScrub();
  compterLectureFin();
  if (typeof bilanReleve === 'function') bilanReleve();        // « Ton annee »: le temps vraiment regarde
  checkSegs();
  if (!saveT) saveT = setTimeout(() => { saveT = null; saveNow(); }, 4000);
  const d = V.duration;
  if (!d || d <= 120) return;
  if (d - V.currentTime < 22) showNext();
  // revenu en arriere, hors de la fin: la carte s'en va (sans valoir refus) et
  // le compte a rebours avec elle — il lancait la suite au milieu du revisionnage
  else if (carteSuivante()) hideNext();
});
V.addEventListener('progress', paintScrub);
V.addEventListener('loadedmetadata', () => {
  $('#tAll').textContent = fmtTime(V.duration);
  paintScrub(); paintSegZones();
  setTimeout(diagnostic, 3500);
});
/* La video attend le reseau: une roue au milieu (apres 400 ms, pour ne pas
   clignoter a chaque petit trou), et au bout de 15 s, de quoi reprendre. */
let attenteT = 0, attenteLongT = 0;
function attenteFin(){
  clearTimeout(attenteT); clearTimeout(attenteLongT);
  P.classList.remove('attend');
}
V.addEventListener('waiting', () => {
  if (P.hidden || pauseTechnique) return;
  attenteFin();
  attenteT = setTimeout(() => { if (!V.paused) P.classList.add('attend'); }, 400);
  attenteLongT = setTimeout(() => {
    if (P.hidden || V.paused || !P.classList.contains('attend')) return;
    const t = V.currentTime;
    attenteFin();
    playerError('La vidéo n’arrive plus', 'Rien n’est venu depuis 15 secondes' + (S.shared ? ' : le partage est peut-être lent.' : '.'),
      [['Réessayer', () => reprendreA(t, true)]]);
  }, 15000);
});
['playing', 'canplay', 'pause', 'seeked', 'emptied'].forEach(t => V.addEventListener(t, attenteFin));
/* Ce que le navigateur ne dit pas: une piste qu'il ne decode pas, quand
   l'autre passe. Chrome joue alors l'image sans son (AC-3, E-AC-3, DTS dans
   un MP4) ou le son sur un ecran noir (HEVC sans decodeur), sans erreur. */
function diagnostic(){
  const ep = S.current;
  if (!ep || P.hidden || diagnostic.fait || ep.play === 'ts') return;
  if (V.readyState >= 2 && V.videoWidth === 0 && !/\.(m4a|mp3|aac|opus|ogg|wav)$/i.test(ep.name)){
    diagnostic.fait = true;
    playerError('Image non décodée', 'Le son passe, mais pas l’image : son codec (HEVC, AV1 10 bits…) n’est pas pris en charge ' +
      'par ce navigateur ou cette machine. Une copie en H.264 le rend lisible partout ; VLC ou MPV le lisent tel quel.',
      [['Écouter quand même', () => {}]]);
    return;
  }
  if (!V.paused && !V.muted && !altLang && V.currentTime > 2 && typeof V.webkitAudioDecodedByteCount === 'number' &&
      V.webkitAudioDecodedByteCount === 0){
    diagnostic.fait = true;
    const pistes = (ep.auds || []).length;
    toast('Pas de son ? La piste audio de ce fichier (AC-3, E-AC-3, DTS…) n’est sans doute pas lue par ce navigateur' +
          (pistes ? ' : essaie une autre langue (bouton Langue).' : '. Une copie avec le son en AAC la rend lisible.'), 'bad');
  }
}
diagnostic.fait = false;
let finAtteinte = false;
V.addEventListener('ended', () => {
  finAtteinte = true;
  saveNow(true); flushProgress();
  if (suiteRefusee) return;                   // la suite a ete refusee: on s'arrete la
  playNext(false);
});
/* Revoir apres la fin (dernier episode, suite refusee): Chromium peut ne plus
   rendre le son d'un fichier arrive au bout — seul un rechargement le rend
   (voir relancerEdit dans 13-fil-edits.js). On recharge donc, a la position
   demandee. Pas pour les .ts, lus par mpegts. */
V.addEventListener('seeking', () => {
  if (!finAtteinte || !S.current || S.current.play === 'ts') return;
  finAtteinte = false;
  if (V.currentTime < (V.duration || 0) - 0.5) reprendreA(V.currentTime, true);
});
/* La derniere position avant une erreur: c'est la qu'on reprend. */
let derniereBonne = 0, reprisesAuto = 0;
V.addEventListener('timeupdate', () => { if (V.currentTime > 0) derniereBonne = V.currentTime; });
V.addEventListener('error', () => {
  if (P.hidden || S.switching || !S.current) return;
  if (S.replier){                 // l'adresse directe n'a pas pris: on reprend par le blob:
    const u = S.replier; S.replier = null;
    S.srcUrl = u; V.src = u; V.load();
    return;
  }
  // un .ts: mpegts signale deja l'erreur (tsFallback), un seul message suffit
  if (S.current.play === 'ts'){ if (S.tsPlayer) tsFallback(S.current, true); return; }
  const code = V.error && V.error.code, ep = S.current, t = derniereBonne;
  /* Un fichier remplace ou modifie depuis le scan: le File garde en memoire
     n'est plus lisible (NotReadableError), alors que la poignee l'est. On
     redemande le fichier une fois, et l'on reprend ou l'on en etait. */
  if ((code === 2 || code === 4) && ep.play !== 'no' && ep.ref && ep.ref.kind === 'handle' && !ep.refRelu){
    ep.refRelu = true;
    saveNow(); flushProgress();
    openPlayer(ep);
    return;
  }
  /* Le reseau (Wi-Fi qui decroche, tunnel qui hoquette): on retente une fois
     tout seul, puis on propose de reprendre a la meme seconde. Avant, c'etait
     « codec non supporte », et le seul bouton fermait le lecteur. */
  if (code === 2){
    if (reprisesAuto < 1){
      reprisesAuto++;
      osd('Connexion perdue : reprise…', true);
      setTimeout(() => { if (S.current === ep && !P.hidden){ osd(''); reprendreA(t, true); } }, 3000);
      return;
    }
    return playerError('Connexion perdue',
      'La vidéo ne vient plus' + (S.shared ? ' du partage' : '') + '. Vérifie la connexion, puis reprends à ' + fmtTime(t) + '.',
      [['Réessayer', () => { reprisesAuto = 0; reprendreA(t, true); }]]);
  }
  if (code === 3){
    return playerError('Passage illisible',
      'Le fichier est abîmé vers ' + fmtTime(t) + ' : le navigateur ne sait pas décoder ce morceau.',
      [['Sauter 30 s', () => reprendreA(t + 30, true)]]);
  }
  /* .mkv: souvent lisible, pas toujours. .avi/.flv: jamais par un
     navigateur. On dit lequel des deux, et quoi faire. */
  const mode = ep.play;
  const { cmd } = commandeFfmpeg(ep, { audio: 'ac3' });
  if (estInvite()) return playerError('Lecture impossible',
    'Ton navigateur ne sait pas lire ce fichier. Préviens la personne qui partage : une conversion en .mp4 le rend lisible.',
    actionSuivant());
  playerError('Lecture impossible',
    mode === 'no'
      ? 'Les navigateurs ne lisent pas les .' + extOf(ep.name) + '. Convertis « ' + ep.name +
        ' » en .mp4 (Convertir-Video.bat, ffmpeg, HandBrake), ou ouvre-le dans VLC ou MPV.'
      : mode === 'maybe'
      ? 'Ce .mkv contient un codec que le navigateur ne sait pas décoder (souvent le son : AC-3, E-AC-3, DTS, TrueHD). ' +
        'Une recopie en .mp4 avec le son en AAC le rend lisible (depuis le dossier videos) : ' + cmd + ' — VLC ou MPV le lisent tel quel.'
      : 'Le navigateur n\'arrive pas à décoder « ' + ep.name + ' ». Le codec du fichier n\'est probablement pas pris en charge ici.');
});
V.addEventListener('playing', () => { reprisesAuto = 0; if (S.current) S.current.refRelu = false; });
/* `fini`: la fin du fichier atteinte en lisant. Un .ts n'est jamais compte
   tant que sa duree bouge (mpegts la decouvre au fil du chargement): « vu »
   et la carte « suivant » tombaient au milieu de l'episode. */
let dureeTs = null;
function saveNow(fini){
  if (!S.current || !V.duration) return;
  const d = V.duration;
  if (S.current.play === 'ts'){
    if (!isFinite(d) || d !== dureeTs){ dureeTs = d; return; }
  }
  setProgress(S.current, V.currentTime, d, { vu: fini === true || lectureFin >= 20 });
  if (typeof bilanEcrire === 'function') bilanEcrire();
}

/* --------------------------------------------------- barre de temps - */
const scrub = $('#scrub');
scrub.setAttribute('role', 'slider');
scrub.setAttribute('tabindex', '0');
scrub.setAttribute('aria-label', 'Position dans l’épisode');
scrub.setAttribute('aria-valuemin', '0');
let ariaScrubT = 0;
function paintScrub(){
  const d = V.duration || 0;
  const pct = d ? (V.currentTime / d) * 100 : 0;
  $('#sProg').style.width = pct + '%';
  $('#sKnob').style.left  = pct + '%';
  $('#tNow').textContent  = fmtTime(V.currentTime);
  if (Date.now() - ariaScrubT > 1000){             // un lecteur d'ecran n'a pas besoin de 4 valeurs par seconde
    ariaScrubT = Date.now();
    scrub.setAttribute('aria-valuemax', String(Math.round(d)));
    scrub.setAttribute('aria-valuenow', String(Math.round(V.currentTime)));
    scrub.setAttribute('aria-valuetext', fmtTime(V.currentTime) + ' sur ' + fmtTime(d));
  }
  let buf = 0;
  try { if (V.buffered.length) buf = (V.buffered.end(V.buffered.length - 1) / d) * 100; } catch(e){}
  $('#sBuf').style.width = (isFinite(buf) ? buf : 0) + '%';
}
function scrubAt(ev){
  const r = scrub.getBoundingClientRect();
  return Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width));
}
/* ---------------------------------------- aperçu au survol -------- */
/* Une seconde vidéo, muette et jamais lue, sert de décodeur: on la déplace au
   temps survolé et on recopie l'image dans la bulle. Les .ts n'y passent pas,
   le navigateur ne sait pas les décoder hors du lecteur. */
let peekV = null, peekWant = null, peekBusy = false, peekFor = null;
let peekShown = null, peekCible = 0;     // le temps de l'image dans la bulle, et celui sous la souris
/* L'image est-elle assez proche de la souris pour s'y fier? */
function peekJuste(){
  return peekShown != null && Math.abs(peekShown - peekCible) <= Math.max(8, (V.duration || 0) / 150);
}
function peekable(){
  return !!(S.current && S.current.play === 'native' && S.srcUrl && V.duration);
}
function dropPeek(){
  if (peekV){ peekV.removeAttribute('src'); try { peekV.load(); } catch(e){} }
  peekV = null; peekFor = null; peekWant = null; peekBusy = false; peekShown = null;
}
function peekVideo(){
  if (peekV && peekFor === S.srcUrl) return peekV;
  dropPeek();
  peekV = document.createElement('video');
  // les seules metadonnees d'avance: une seconde copie du fichier ne se telecharge plus pour rien
  peekV.muted = true; peekV.playsInline = true; peekV.preload = 'metadata';
  peekFor = S.srcUrl;
  peekV.src = S.srcUrl;
  return peekV;
}
function pumpPeek(){
  if (peekBusy || peekWant == null || !peekable()) return;
  const t = peekWant;                    // relevé avant peekVideo(), qui peut tout remettre à zéro
  const v = peekVideo();
  if (!v.duration){                      // pas encore prêt: on retentera au chargement
    peekWant = t;
    // une seule paire d'ecouteurs par video: pointermove rappelle ici
    // jusqu'a soixante fois par seconde
    if (!v.dataset.attend){
      v.dataset.attend = '1';
      v.addEventListener('loadeddata', () => { delete v.dataset.attend; pumpPeek(); }, { once:true });
      v.addEventListener('error', () => { delete v.dataset.attend; peekWant = null; }, { once:true });
    }
    return;
  }
  peekWant = null;
  peekBusy = true;
  const draw = () => {
    peekBusy = false;
    const c = $('#sThumb'), ctx = c.getContext('2d');
    try { ctx.drawImage(v, 0, 0, c.width, c.height); peekShown = v.currentTime; } catch(e){}
    $('#sBubble').classList.toggle('attente', !peekJuste());
    pumpPeek();
  };
  // un deplacement qui ne revient pas rend la main, et son ecouteur avec lui:
  // reste pose, il dessinait une seconde fois au deplacement suivant
  const fini = () => { clearTimeout(give); draw(); };
  const give = setTimeout(() => { v.removeEventListener('seeked', fini); peekBusy = false; }, 2500);
  v.addEventListener('seeked', fini, { once:true });
  try { v.currentTime = Math.min(t, Math.max(v.duration - 0.2, 0)); }
  catch(e){ clearTimeout(give); v.removeEventListener('seeked', fini); peekBusy = false; }
}
/* Au doigt, ou quand le telephone economise ses donnees: pas d'apercu. */
function apercuPermis(ev){
  return (!ev || ev.pointerType === 'mouse') && !(navigator.connection && navigator.connection.saveData);
}
scrub.addEventListener('pointermove', (ev) => {
  const p = scrubAt(ev), b = $('#sBubble');
  const d = V.duration || 0;
  b.classList.toggle('novid', !peekable());
  // la bulle reste dans le cadre, même tout au bord de la barre
  const r = scrub.getBoundingClientRect();
  const half = (b.offsetWidth || 0) / 2;
  const x = Math.max(half, Math.min(r.width - half, p * r.width));
  b.style.left = x + 'px';
  $('#sTime').textContent = fmtTime(p * d);
  if (peekable() && apercuPermis(ev)){
    // une image a plus de quelques secondes de la souris montre autre chose
    peekCible = p * d;
    b.classList.toggle('attente', !peekJuste());
    peekWant = p * d; pumpPeek();

  }

});
let lacherPeekT = 0;
scrub.addEventListener('pointerleave', () => {
  peekWant = null;
  // la seconde video ne reste pas attachee au fichier: liberee peu apres
  clearTimeout(lacherPeekT);
  lacherPeekT = setTimeout(() => { if (!scrub.matches(':hover')) dropPeek(); }, 4000);
});
scrub.addEventListener('pointerenter', () => clearTimeout(lacherPeekT));
/* A la souris, la video suit le curseur. Au doigt, chaque petit mouvement
   lancait un deplacement (une requete par le tunnel): on montre l'heure visee
   pendant le geste, et on ne deplace qu'au lacher. */
let dragging = false, visee = null;
scrub.addEventListener('pointerdown', (ev) => {
  dragging = true; scrub.classList.add('drag'); scrub.setPointerCapture(ev.pointerId);
  if (!V.duration) return;
  if (ev.pointerType === 'mouse') V.currentTime = scrubAt(ev) * V.duration;
  else viser(scrubAt(ev));
});
function viser(p){
  visee = p;
  $('#sProg').style.width = (p * 100) + '%';
  $('#sKnob').style.left = (p * 100) + '%';
  $('#tNow').textContent = fmtTime(p * V.duration);
  osd(fmtTime(p * V.duration) + ' / ' + fmtTime(V.duration), true);
}
scrub.addEventListener('pointermove', (ev) => {
  if (!dragging || !V.duration) return;
  if (ev.pointerType === 'mouse') V.currentTime = scrubAt(ev) * V.duration;
  else viser(scrubAt(ev));
});
['pointerup','pointercancel'].forEach(t => scrub.addEventListener(t, (ev) => {
  dragging = false; scrub.classList.remove('drag');
  try { scrub.releasePointerCapture(ev.pointerId); } catch(e){}
  if (visee != null){
    if (t === 'pointerup' && V.duration) V.currentTime = visee * V.duration;
    visee = null; osd('');
  }
}));
// au clavier: la barre se prend comme un curseur
scrub.addEventListener('keydown', (ev) => {
  if (ev.key === 'Home'){ ev.preventDefault(); ev.stopPropagation(); V.currentTime = 0; }
  else if (ev.key === 'End' && isFinite(V.duration)){ ev.preventDefault(); ev.stopPropagation(); V.currentTime = Math.max(0, V.duration - 1); }
});

/* ---------------------------------------------------- générique ----- */
/* Un repère par épisode: la longueur du générique varie d'un épisode à l'autre.
   Le menu propose de recopier le repère sur toute la saison quand il ne bouge pas. */
/* Deux repères par épisode: le générique de début et celui de fin. Même
   mécanique pour les deux, seule la clé change. Leur longueur varie d'un
   épisode à l'autre, d'où le menu qui propose de recopier sur la saison. */
const SEGS = {
  intro: { cle:'intro.', auto:'introAuto', titre:'Générique de début', quoi:'le générique' },
  fin:   { cle:'outro.', auto:'outroAuto', titre:'Générique de fin',   quoi:'le générique de fin' }
};
const SEG_KINDS = ['intro', 'fin'];
function segKey(ep, k){ return SEGS[k].cle + ep.rel; }
function getSeg(ep, k){
  if (!ep) return null;
  if (S.shared) return (k === 'fin' ? S.host.outro : S.host.intro)[ep.rel] || null;
  return store.get(segKey(ep, k), null);
}
/* Sur un lien de partage, l'hote — sa machine, ou un compte declare comme le
   sien — pose ses reperes comme chez lui: le serveur les ecrit dans le
   bibliotheque.json de la serie (/__generique). Les invites n'ont que le
   choix de passer automatiquement. */
function peutReperer(){ return !S.shared || S.estHote; }
function courtDe(ep){ return ep.rel.slice(ep.anime.length + 1); }
async function envoyerReperes(k, serie, segs){
  let d = null;
  try {
    const r = await fetch('__generique', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                           body: JSON.stringify({ genre: k, serie, segs }) });
    d = await r.json();
  } catch(e){}
  if (!d || !d.ok) toast('Repère non enregistré : ' + ((d && d.erreur) || 'le partage ne répond pas'), 'bad');
}
function setSeg(k, patch){
  if (!S.current || !peutReperer()) return;
  if (S.shared){
    // un repere a moitie pose (le debut seul) attend sa fin ici: seul un repere
    // complet part sur le disque, comme dans le fichier ecrit par la page
    const t = k === 'fin' ? S.host.outro : S.host.intro;
    const seg = Object.assign({}, t[S.current.rel] || {}, patch);
    t[S.current.rel] = seg;
    if (segReady(seg)) envoyerReperes(k, S.current.anime, { [courtDe(S.current)]: { start: seg.start, end: seg.end } });
  } else {
    const cur = store.get(segKey(S.current, k), null) || {};
    store.set(segKey(S.current, k), Object.assign({}, cur, patch));
    saveSidecar(S.current.anime);
  }
  paintSegZones(); buildIntroMenu(); poke();
}
function clearSeg(k){
  if (!S.current || !peutReperer()) return;
  if (S.shared){
    delete (k === 'fin' ? S.host.outro : S.host.intro)[S.current.rel];
    envoyerReperes(k, S.current.anime, { [courtDe(S.current)]: null });
  } else {
    store.del(segKey(S.current, k));
    saveSidecar(S.current.anime);
  }
  hideSkip(); paintSegZones(); buildIntroMenu();
}
function segReady(seg){
  return !!(seg && seg.start != null && seg.end != null && seg.end > seg.start + 0.5);
}
/** Bandes colorées sur la barre de temps, à l'emplacement des génériques. */
function paintSegZones(){
  const d = V.duration;
  for (const k of SEG_KINDS){
    const seg = getSeg(S.current, k), el = $(k === 'fin' ? '#sOutro' : '#sIntro');
    if (!segReady(seg) || !d || !isFinite(d)){ el.hidden = true; continue; }
    el.hidden = false;
    el.style.left  = (seg.start / d * 100) + '%';
    el.style.width = ((seg.end - seg.start) / d * 100) + '%';
  }
}
/** Recopie un repère sur tous les épisodes de la même saison. */
function spreadSeg(k){
  const seg = getSeg(S.current, k);
  if (!segReady(seg) || !S.current || !peutReperer()) return;
  const a = S.byKey.get(S.current.anime);
  if (!a) return;
  let n = 0;
  const envoi = {};
  for (const e of a.episodes){
    if (e.seasonKey !== S.current.seasonKey || e.rel === S.current.rel) continue;
    if (S.shared){
      (k === 'fin' ? S.host.outro : S.host.intro)[e.rel] = { start: seg.start, end: seg.end };
      envoi[courtDe(e)] = { start: seg.start, end: seg.end };
    } else store.set(segKey(e, k), { start: seg.start, end: seg.end });
    n++;
  }
  if (S.shared){ if (n) envoyerReperes(k, a.key, envoi); }
  else saveSidecar(S.current.anime);
  toast(n ? 'Repère appliqué à ' + fmtCount(n, 'autre épisode', 'autres épisodes') : 'Aucun autre épisode dans la saison', 'ok');
  buildIntroMenu();
}
function buildIntroMenu(){
  const bloc = (k) => {
    const seg = getSeg(S.current, k) || {};
    const auto = store.get(SEGS[k].auto, false);
    const line = (label, val) => label + '<b>' + (val != null ? fmtTime(val) : '—') + '</b>';
    const passer = '<button data-seg="' + k + ':auto" class="' + (auto ? 'on' : '') + '">Passer automatiquement<b>' +
      (auto ? 'oui' : 'non') + '</b></button>';
    // l'invite: le seul choix qui le regarde, passer ou non
    if (!peutReperer()) return '<h4>' + SEGS[k].titre + '</h4>' + passer;
    return '<h4>' + SEGS[k].titre + '</h4>' +
      '<button data-seg="' + k + ':start">' + line('Marquer le début ', seg.start) + '</button>' +
      '<button data-seg="' + k + ':end">' + line('Marquer la fin ', seg.end) + '</button>' +
      (segReady(seg) ? '<button data-seg="' + k + ':spread">Appliquer à la saison</button>' : '') +
      passer +
      (seg.start != null || seg.end != null ? '<button data-seg="' + k + ':clear">Effacer les repères</button>' : '');
  };
  const note = 'font-weight:400;text-transform:none;letter-spacing:0;line-height:1.4;padding-bottom:8px';
  $('#introMenu').innerHTML =
    bloc('intro') + '<div class="msep"></div>' + bloc('fin') +
    (!peutReperer() ? '' :
    '<h4 style="' + note + '">Place-toi au bon moment, puis clique.<br>' +
      (S.shared
        ? 'Enregistré dans <b style="font-weight:600">' + SIDECAR + '</b>, sur la machine de l’hôte.'
        : S.canWrite
          ? 'Enregistré dans <b style="font-weight:600">' + SIDECAR + '</b>, dans le dossier de la série.'
          : 'Enregistré dans ce navigateur seulement.') + '</h4>');
  $$('[data-seg]', $('#introMenu')).forEach(b => b.addEventListener('click', () => {
    const [k, quoi] = b.dataset.seg.split(':');
    if (quoi === 'start')       setSeg(k, { start: V.currentTime });
    else if (quoi === 'end')    setSeg(k, { end: V.currentTime });
    else if (quoi === 'spread') spreadSeg(k);
    else if (quoi === 'auto'){  store.set(SEGS[k].auto, !store.get(SEGS[k].auto, false)); buildIntroMenu(); }
    else                        clearSeg(k);
  }));
}
/* « Passer automatiquement » saute chaque generique une fois par episode, et
   jamais quand on y entre soi-meme (un recul pour reecouter l'opening): la
   carte « Passer » habituelle est alors proposee. */
let segInside = { intro:false, fin:false }, skipT = null, skipKind = null;
let segSaute = { intro:false, fin:false }, arriveeParSaut = null, sautAuto = false;
function checkSegs(){
  const t = V.currentTime;
  for (const k of SEG_KINDS){
    const seg = getSeg(S.current, k);
    if (!segReady(seg)) continue;
    const inside = t >= seg.start && t < seg.end - 0.3;
    if (!inside){
      if (segInside[k]){ segInside[k] = false; if (skipKind === k) hideSkip(); }
      continue;
    }
    if (segInside[k]) continue;                  // déjà proposé pour cette entrée
    segInside[k] = true;
    const parSaut = arriveeParSaut != null && arriveeParSaut >= seg.start - 0.5 && arriveeParSaut < seg.end;
    arriveeParSaut = null;
    if (store.get(SEGS[k].auto, false) && !segSaute[k] && !parSaut){
      segSaute[k] = true; sautAuto = true;
      V.currentTime = seg.end;
      return;
    }
    showSkip(k);
  }
}
function showSkip(k){
  // la carte « épisode suivant » propose déjà la sortie: deux offres au même
  // endroit se recouvriraient
  if ($('#nextCard').classList.contains('on')) return;
  skipKind = k;
  const b = $('#skipIntro');
  $('#skipLabel').textContent = 'Passer ' + SEGS[k].quoi;
  b.hidden = false;
  // a l'image suivante seulement s'il est toujours voulu: la carte « episode
  // suivant », arrivee entre-temps, l'a peut-etre deja retire (hideSkip); il
  // revenait alors par-dessus elle et prenait le clic de « Annuler »
  requestAnimationFrame(() => { if (skipKind === k) b.classList.add('on'); });
  clearTimeout(skipT);
  // 3 secondes réelles: setTimeout ignore la vitesse de lecture
  skipT = setTimeout(hideSkip, 3000);
}
function hideSkip(){
  clearTimeout(skipT);
  skipKind = null;
  const b = $('#skipIntro');
  b.classList.remove('on');
  setTimeout(() => { if (!b.classList.contains('on')) b.hidden = true; }, 260);
}
$('#skipIntro').addEventListener('click', () => {
  const seg = getSeg(S.current, skipKind || 'intro');
  if (segReady(seg)) V.currentTime = seg.end;
  hideSkip();
});
$('#pIntro').addEventListener('click', (ev) => {
  ev.stopPropagation();
  const m = $('#introMenu');
  m.hidden = !m.hidden;
  if (!m.hidden) buildIntroMenu();
});
const MENUS = ['#introMenu', '#audMenu', '#subMenu', '#pAide'];
function ouvrirMenu(id, remplir){
  return (ev) => {
    ev.stopPropagation();
    const m = $(id), ouvert = m.hidden;
    MENUS.forEach(k => { $(k).hidden = true; });   // un seul menu a la fois
    if (ouvert){ remplir(); m.hidden = false; }
  };
}
function basculerAideLecteur(){
  const m = $('#pAide'), ouvert = m.hidden;
  MENUS.forEach(x => { $(x).hidden = true; });
  m.hidden = !ouvert;
  store.set('aideLecteurVue', true);
}
$('#pAideBtn').addEventListener('click', (ev) => { ev.stopPropagation(); basculerAideLecteur(); poke(); });
$('#pAudio').addEventListener('click', ouvrirMenu('#audMenu', buildAudMenu));
$('#pSubs').addEventListener('click',  ouvrirMenu('#subMenu', buildSubMenu));
MENUS.forEach(k => $(k).addEventListener('click', (ev) => ev.stopPropagation()));
P.addEventListener('click', () => { MENUS.forEach(k => { $(k).hidden = true; }); });
V.addEventListener('seeked', () => {
  segInside = { intro:false, fin:false };
  // un deplacement fait a la main: s'il tombe dans un generique, on ne le saute pas
  arriveeParSaut = sautAuto ? null : V.currentTime;
  sautAuto = false;
});
$('#pIntro').setAttribute('aria-haspopup', 'menu');
$('#pAudio').setAttribute('aria-haspopup', 'menu');
$('#pSubs').setAttribute('aria-haspopup', 'menu');

/* ------------------------------------------------- épisode suivant -- */
function nextEpisode(){
  if (!S.current || !S.queue.length) return null;
  const i = S.queue.findIndex(e => e.rel === S.current.rel);
  return i >= 0 && i + 1 < S.queue.length ? S.queue[i + 1] : null;
}
function showNext(){
  const n = nextEpisode();
  if (!n || carteSuivante() || suiteRefusee) return;
  hideSkip();                                    // la carte prend le relais
  const a = S.byKey.get(n.anime);
  $('#nName').textContent = (a ? a.title + ' · ' : '') + titreEpisode(n);
  $('#nImg').parentNode.classList.toggle('spoil', !!classeSpoil(n));

  const th = vignetteConnue(n.rel);
  if (th){ $('#nImg').src = th; $('#nImg').style.display = ''; }
  else   { $('#nImg').removeAttribute('src'); $('#nImg').style.display = 'none'; }
  nextCount = 10;
  $('#nRing').textContent = nextCount;
  $('#nextCard').classList.add('on');
  if (!V.paused) nextLancer();
}
function carteSuivante(){ return $('#nextCard').classList.contains('on'); }
/* Le compte a rebours avance d'une seconde a la fois, et seulement quand la
   video joue: la pause le fige (voir 'pause' / 'play'). */
function nextLancer(){
  clearTimeout(nextT);
  nextT = setTimeout(() => {
    nextCount--;
    $('#nRing').textContent = nextCount;
    if (nextCount <= 0) playNext(true);
    else nextLancer();
  }, 1000);
}
function hideNext(){ clearTimeout(nextT); $('#nextCard').classList.remove('on'); }
/* Quitter un episode dans sa fin le compte comme vu: le generique de fin
   entame, ou — quand on demande la suite — plus des quatre cinquiemes. Sans
   ca, la touche N pendant le generique laissait l'episode « en cours », et
   les edits annotes sur lui restaient caches. */
function finirEpisode(versLaSuite){
  const ep = S.current, d = V.duration, t = V.currentTime;
  if (!ep || !d || !isFinite(d)) return;
  const fin = getSeg(ep, 'fin');
  const dansLaFin = (segReady(fin) && t >= fin.start - 5) || (versLaSuite && t / d >= .8);
  // un .ts dont la duree bouge encore ne se compte pas
  if (ep.play === 'ts' && d !== dureeTs) return;
  setProgress(ep, dansLaFin ? d : t, d, { vu: dansLaFin || lectureFin >= 20 });
  flushProgress();
}
function playNext(force){
  const n = nextEpisode();
  hideNext();
  finirEpisode(true);
  if (!n){
    if (force) return toast('C’est le dernier épisode de la série');
    // la fin du dernier episode: on le dit, et on revient sur la fiche plutot que de disparaitre
    const a = S.current && S.byKey.get(S.current.anime);
    closePlayer();
    if (a){ S.view = 'anime'; S.animeKey = a.key; render(); scrollTo(0, 0); toast('Fin de « ' + a.title + ' » : tu as tout vu', 'ok'); }
    return;
  }

  openPlayer(n);
}
// le bouton clique rend le focus: carte cachee, il restait focalise, et la
// barre d'espace suivante le recliquait au lieu de mettre en pause
$('#nGo').addEventListener('click', (ev) => { ev.currentTarget.blur(); playNext(true); });
$('#nNo').addEventListener('click', (ev) => {
  ev.currentTarget.blur();
  if (!carteSuivante()) return;               // deja partie: le refus viserait l'episode suivant
  suiteRefusee = true;
  hideNext();
  // la carte avait pris la place de « Passer le generique »: en plein dedans,
  // il revient (une scene apres le generique, on veut pouvoir la rejoindre)
  for (const k of SEG_KINDS){
    const seg = getSeg(S.current, k);
    if (segReady(seg) && V.currentTime >= seg.start && V.currentTime < seg.end - 0.3){ showSkip(k); break; }
  }
});

/* --------------------------------------------------- raccourcis ----- */
addEventListener('keydown', (ev) => {
  // Ctrl+F, Ctrl+R, Alt+fleches: au navigateur, pas au lecteur
  if (P.hidden || ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.matches('input,textarea,select')) return;
  // une touche maintenue ne repete que les fleches: N maintenu sautait dix episodes
  if (ev.repeat && !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(ev.key)) return;
  // Espace sur un bouton: c'est lui qui agit, sinon lecture/pause partait deux fois
  if (ev.key === ' ' && ev.target.closest('button,[role=slider]')) return;
  // Echap ferme d'abord un menu ouvert, pas le lecteur
  if (ev.key === 'Escape' && MENUS.some(m => !$(m).hidden)){ MENUS.forEach(m => { $(m).hidden = true; }); return; }
  const k = ev.key.toLowerCase();
  if (k === ' ' || k === 'k'){ ev.preventDefault(); V.paused ? lire() : V.pause(); }
  else if (ev.key === 'ArrowRight'){ ev.preventDefault(); skip(ev.shiftKey ? 60 : 10); }
  else if (ev.key === 'ArrowLeft') { ev.preventDefault(); skip(ev.shiftKey ? -60 : -10); }
  else if (ev.key === 'ArrowUp')   { ev.preventDefault(); const o = sortie(); o.volume = Math.min(1, o.volume + .08); o.muted = false; $('#pVol').value = o.volume; store.set('vol', o.volume); paintVol(); osd('Volume ' + Math.round(o.volume * 100) + ' %'); }
  else if (ev.key === 'ArrowDown') { ev.preventDefault(); const o = sortie(); o.volume = Math.max(0, o.volume - .08); $('#pVol').value = o.volume; store.set('vol', o.volume); paintVol(); osd('Volume ' + Math.round(o.volume * 100) + ' %'); }
  else if (k === 'f'){ toggleFull(); }
  // ce qui sonne, comme le bouton: avec une autre langue, couper la video ne coupait rien
  else if (k === 'm'){ const o = basculerSon(); osd(o.muted ? 'Son coupé' : 'Son remis'); }
  else if (ev.key === '<' || ev.key === '>'){ vitesseDe(ev.key === '>' ? 1 : -1); }
  else if (k === 'c'){ basculerSousTitres(); }
  else if (ev.key === '?') basculerAideLecteur();
  else if (k === 'n'){ playNext(true); }
  else if (k === 'escape'){ if (document.fullscreenElement) document.exitFullscreen().catch(()=>{}); else closePlayer(); }
  // 0-9, ou les memes touches sans Maj en AZERTY (& é " ' ...): ev.code dit lesquelles
  else if (/^(Digit|Numpad)[0-9]$/.test(ev.code) || (k >= '0' && k <= '9')){
    const n = /[0-9]$/.test(ev.code) ? +ev.code.slice(-1) : parseInt(k, 10);
    if (isFinite(V.duration) && V.duration > 0) V.currentTime = V.duration * (n / 10);
  }
  poke();
});
addEventListener('beforeunload', () => { saveNow(); flushProgress(); edDwellFin(); edStatsEcrire(); });
/* Un telephone qu'on quitte par le selecteur d'applis n'envoie pas
   beforeunload: la position est notee quand la page se cache. Ecoute avant
   16-compte.js, qui envoie alors le compte: il part avec la position du moment. */
function noterEnPartant(){ if (!P.hidden){ saveNow(); flushProgress(); } }
document.addEventListener('visibilitychange', () => { if (document.hidden) noterEnPartant(); });
addEventListener('pagehide', noterEnPartant);
