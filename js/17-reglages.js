/* 17-reglages.js
 *
 * Les parametres: un bouton en haut a droite, un panneau, des interrupteurs.
 * D'abord l'anti-spoiler de la page d'une serie — actif par defaut (voir
 * REGLAGES_DEFAUT), chacun l'eteint s'il veut:
 *   - flouter legerement les miniatures des episodes pas encore vus: on
 *     devine l'image sans la comprendre;
 *   - cacher leurs titres: « Episode 5 » au lieu de ce qu'il raconte.
 *   - cacher leurs notes d'IMDb et des invites: un 9,8 sur l'episode 19
 *     annonce qu'il va s'y passer quelque chose d'enorme.
 * « Pas encore vu »: apres le dernier episode vu de la serie, et pas entame.
 * Puis l'affichage: le noir pur des ecrans OLED.
 * Les reglages suivent le compte (cle « reglages »).
 * Puis, pour l'hote seul, l'administration: annoter les edits, gerer les
 * comptes des invites.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ==================================================== reglages ===== */
const REGLAGES = [
  { cle: 'flouMiniatures', groupe: 'spoil', titre: 'Flouter les miniatures',
    aide: 'Celles des épisodes pas encore vus : on devine l’image sans la comprendre.' },
  { cle: 'cacherTitres', groupe: 'spoil', titre: 'Cacher les titres',
    aide: 'Ceux des épisodes pas encore vus : « Épisode 5 » au lieu de ce qu’il raconte.' },
  { cle: 'cacherNotes', groupe: 'spoil', titre: 'Cacher les notes',
    aide: 'Celles d’IMDb et des invités, sur les épisodes pas encore vus : un 9,8 annonce un épisode énorme.' },
  { cle: 'noirPur', groupe: 'affichage', titre: 'Noir pur',
    aide: 'Un fond tout noir pour les écrans OLED : plus profond, et la batterie du téléphone dure plus.' }
];
/* Par defaut: miniatures floutees, titres et notes caches — une image, un
   titre ou une note d'episode spoile vite. Un reglage jamais touche suit ce
   defaut. Le noir pur est un gout: eteint tant qu'on ne l'allume pas. */
const REGLAGES_DEFAUT = { flouMiniatures: true, cacherTitres: true, cacherNotes: true, noirPur: false };
/* Lu a chaque miniature d'un rendu: on garde la table tant que le texte
   range n'a pas change (le compte peut la remplacer depuis un autre appareil). */
let reglagesBrut = null, reglagesLus = {};
function reglage(k){
  let brut = null;
  try { brut = localStorage.getItem('ad2.reglages'); } catch(e){}
  if (brut === null || brut !== reglagesBrut){
    reglagesBrut = brut;
    reglagesLus = store.get('reglages', {}) || {};
  }
  const r = reglagesLus;
  return typeof r[k] === 'boolean' ? r[k] : !!REGLAGES_DEFAUT[k];
}

function poserReglage(k, v){
  const r = store.get('reglages', {}) || {};
  r[k] = !!v;
  store.set('reglages', r);
}

/* ---------------------------------------------- la suite principale --
 * La liste des episodes range films, OAV et speciaux apres toutes les
 * saisons (seasonRank). « Vu jusqu'ou » se comptait sur cette liste: un film
 * regarde avant la serie — Jujutsu Kaisen 0 est un prequel — passait pour la
 * fin, et tout etait devoile, edits compris. La progression se compte donc
 * sur les saisons seules; un film, un OAV, un special ne devoile que lui-meme.
 * Une oeuvre faite seulement de films est sa propre suite. */
function horsSuite(ep){
  const a = S.byKey.get(ep.anime);
  const s = a && a.seasons && a.seasons.get ? a.seasons.get(ep.seasonKey) : null;
  return (s && s.rank ? s.rank : seasonRank(ep.seasonKey))[0] >= 900;
}
const suites = new WeakMap();            // serie -> ses episodes hors films (refait a chaque scan)
function suitePrincipale(a){
  let l = suites.get(a);
  if (!l){
    const p = a.episodes.filter(e => !horsSuite(e));
    l = p.length ? p : a.episodes;
    suites.set(a, l);
  }
  return l;
}
/** Vrai quand la serie a des saisons: ses films sont alors a part. */
function aUneSuite(a){ const l = suitePrincipale(a); return l.length > 0 && !horsSuite(l[0]); }
/** Le dernier episode de la suite principale vu jusqu'au bout (-1: aucun). */
function calculerDernierVu(a){
  const suite = aUneSuite(a);
  let d = -1;
  for (const x of a.episodes){
    if (suite && horsSuite(x)) continue;
    const q = getProgress(x);
    if (q && q.done && x.idx > d) d = x.idx;
  }
  return d;
}
/* Le dernier episode vu de chaque serie, garde le temps d'un rendu: une page
   de soixante episodes le demanderait sinon soixante fois. */
const dernierVuCache = new Map();
function dernierVu(a){
  if (dernierVuCache.has(a.key)) return dernierVuCache.get(a.key);
  const d = calculerDernierVu(a);
  dernierVuCache.set(a.key, d);
  return d;
}
/** Apres le dernier vu de sa serie, et pas commence. Un film: tant qu'on ne l'a pas vu. */
function aVenir(e){
  const a = S.byKey.get(e.anime);
  if (!a) return false;
  const p = getProgress(e);
  if (p && (p.done || p.t > 20)) return false;
  if (aUneSuite(a) && horsSuite(e)) return true;
  return e.idx > dernierVu(a);
}
/** La note d'un episode pas encore vu se tait (reglage « Cacher les notes »). */
function noteCachee(e){ return !!e && reglage('cacherNotes') && aVenir(e); }
/* Le theme suit le reglage, ici comme sur les autres appareils du compte: la
   barre du telephone (theme-color) prend le meme noir. */
function appliquerTheme(){
  const oled = reglage('noirPur');
  document.documentElement.classList.toggle('oled', oled);
  const tc = document.querySelector('meta[name="theme-color"]');
  if (tc) tc.setAttribute('content', oled ? '#000000' : '#08080c');
}
function titreEpisode(e){
  if (!(reglage('cacherTitres') && aVenir(e))) return e.title;
  const a = S.byKey.get(e.anime);
  return 'Épisode ' + (a ? numeroDans(e, a) : (e.ep != null ? e.ep : e.idx + 1));
}
function classeSpoil(e){ return reglage('flouMiniatures') && aVenir(e) ? ' spoil' : ''; }

/* ------------------------------------------------------- panneau ---- */
const ICO_REGLAGES = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2.2"/><circle cx="10" cy="17" r="2.2"/></svg>';
function remplirReglages(){
  const lignes = (groupe) => REGLAGES.filter(r => r.groupe === groupe).map(r =>
    '<label class="rg-ligne"><span><b>' + esc(r.titre) + '</b><small>' + esc(r.aide) + '</small></span>' +
    '<input type="checkbox" class="rg-switch" data-reglage="' + r.cle + '"' + (reglage(r.cle) ? ' checked' : '') + '></label>').join('');
  $('#reglagesPanel').innerHTML =
    '<h4>Paramètres</h4>' +
    '<div class="rg-groupe"><div class="rg-titre">Anti-spoiler</div>' +
    '<p class="cp-aide">Pour les épisodes après le dernier que tu as vu. Ceux que tu as commencés ne sont pas touchés.</p>' +
    lignes('spoil') + '</div>' +
    '<div class="rg-groupe"><div class="rg-titre">Affichage</div>' + lignes('affichage') + '</div>' +
    blocAdmin() +
    '<div class="rg-groupe"><div class="rg-titre">Tes données</div>' +
      '<button type="button" class="rg-ligne rg-admin" data-bilan="' + anneeDuMoment() + '"><span><b>Ton année ' + anneeDuMoment() + '</b>' +
      '<small>Tes heures devant tes séries, mois par mois, et l’image à partager.</small></span>' +
      '<span class="rg-fleche" aria-hidden="true">→</span></button>' +
      '<button type="button" class="rg-ligne rg-admin" data-donnees><span><b>Télécharger mes données</b>' +
      '<small>Ta progression, tes favoris, tes notes et tes coups de cœur, dans un fichier .json. ' +
      'Il est fait ici même : rien n’est envoyé.</small></span><span class="rg-fleche" aria-hidden="true">' + ICO_TELECHARGER + '</span></button>' +
      (typeof ligneReglagesHorsLigne === 'function' ? ligneReglagesHorsLigne() : '') +
    '</div>' +
    (typeof ligneReglagesApp === 'function' ? ligneReglagesApp() : '') +
    '<p class="rg-version">Netflox ' + esc(NETFLOX_VERSION) +
    (COMPTE.versionPartage && COMPTE.versionPartage !== NETFLOX_VERSION ? ' · partage ' + esc(COMPTE.versionPartage) : '') + '</p>';
}
const ICO_TELECHARGER = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/></svg>';
/* Ce que ce navigateur (et le compte, s'il y en a un) sait de toi, en un
   fichier. Les notes: celles de l'hote sont les siennes; celles d'un invite,
   ses votes, lus dans ce que le partage a envoye. */
function mesNotesPourExport(){
  const titre = (k) => (S.byKey.get(k) || {}).title || k;
  const out = [];
  if (!S.shared || S.estHote){
    for (const [k, v] of Object.entries(noteMap() || {})) if (+v) out.push({ serie: titre(k), episode: null, note: +v });
    for (const [rel, v] of Object.entries(epNoteMap() || {})) if (+v) out.push({ serie: titre(rel.split('/')[0]), episode: epTitreOf(rel) || rel, note: +v });
    return out;
  }
  const moi = S.monVote || inviteId();
  for (const [cible, votes] of Object.entries(S.invites || {})){
    const v = votes && +votes[moi];
    if (!v) continue;
    const id = cible.slice(2), ep = cible.startsWith('e:');
    out.push({ serie: titre(ep ? id.split('/')[0] : id), episode: ep ? (epTitreOf(id) || id) : null, note: v });
  }
  return out;
}
function telechargerMesDonnees(){
  flushProgress();
  const pseudo = COMPTE.actif ? COMPTE.pseudo : '';
  const donnees = exportDonnees(compteInstantane(), { pseudo, titreEpisode: epTitreOf, notes: mesNotesPourExport() });
  telechargerJson(nomExport(pseudo), donnees);
  const r = donnees.resume;
  toast('Fichier prêt : ' + fmtCount(r.episodes_vus, 'épisode vu', 'épisodes vus') + ', ' +
        fmtCount(r.favoris, 'favori', 'favoris') + ', ' + fmtCount(r.notes, 'note', 'notes'), 'ok');
}
/* L'hote — celui qui a ouvert le dossier, ou sa machine et son compte sur un
   lien de partage — range sa bibliotheque d'ici. Les invites ne voient rien. */
function blocAdmin(){
  if (typeof peutReperer !== 'function' || !peutReperer() || !S.animes.length) return '';
  const edits = typeof peutAnnoter === 'function' && peutAnnoter();
  const reste = edits ? annRestant() : 0;
  // la gestion des comptes vit chez le serveur de partage, depuis sa machine
  const comptes = typeof COMPTE !== 'undefined' && COMPTE.machine && /^https?:$/.test(location.protocol);
  if (!edits && !comptes) return '';
  return '<div class="rg-groupe"><div class="rg-titre">Administration</div>' +
    (edits ? '<button type="button" class="rg-ligne rg-admin" data-admin="annoter"><span><b>Annoter les edits</b><small>' +
      (reste ? fmtCount(reste, 'edit attend', 'edits attendent') + ' : jusqu’à quel épisode chacun montre l’histoire.'
             : 'Tous sont annotés. Corrige ou revois ce que montre chacun.') +
      '</small></span><span class="rg-fleche" aria-hidden="true">→</span></button>' : '') +
    (comptes ? '<a class="rg-ligne rg-admin" href="comptes.html" target="_blank" rel="noopener"><span><b>Gérer les comptes</b>' +
      '<small>Ceux de tes potes : mot de passe oublié, pseudo, suppression.</small></span><span class="rg-fleche" aria-hidden="true">↗</span></a>' : '') +
    '</div>';
}
function ouvrirReglages(){
  remplirReglages();
  const p = $('#reglagesPanel');
  p.hidden = false;
  if (typeof fermerCompte === 'function') fermerCompte();
  // le panneau prend le focus: un lecteur d'ecran annonce « Parametres, dialogue »
  setTimeout(() => { if (!p.hidden && !p.contains(document.activeElement)) p.focus({ preventScroll: true }); }, 0);
}
function fermerReglages(){ $('#reglagesPanel').hidden = true; }
$('#btnReglages').innerHTML = ICO_REGLAGES + '<span class="tip">Paramètres</span>';
$('#btnReglages').addEventListener('click', (ev) => {
  ev.stopPropagation();
  if ($('#reglagesPanel').hidden) ouvrirReglages(); else fermerReglages();
});
$('#reglagesPanel').addEventListener('click', (ev) => {
  if (ev.target.closest('[data-admin="annoter"]')){ fermerReglages(); ouvrirAnnoter(); }
  if (ev.target.closest('[data-donnees]')) telechargerMesDonnees();
});
$('#reglagesPanel').addEventListener('change', (ev) => {
  const c = ev.target.closest('[data-reglage]');
  if (!c) return;
  poserReglage(c.dataset.reglage, c.checked);
  appliquerTheme();
  rafraichirVue();
  // le toast est la seule annonce faite au lecteur d'ecran: il nomme le reglage
  const ligne = c.closest('.rg-ligne'), titre = ligne && ligne.querySelector('b');
  toast((c.checked ? 'Activé' : 'Désactivé') + (titre ? ' : ' + titre.textContent : ''), 'ok');
});
document.addEventListener('pointerdown', (ev) => {
  const p = $('#reglagesPanel');
  if (!p.hidden && !p.contains(ev.target) && !ev.target.closest('#btnReglages')) fermerReglages();
});
addEventListener('keydown', (ev) => {
  if (ev.key !== 'Escape' || $('#reglagesPanel').hidden) return;
  const dedans = $('#reglagesPanel').contains(document.activeElement);
  fermerReglages();
  if (dedans) $('#btnReglages').focus({ preventScroll: true });     // le focus revient d'ou il etait parti
});
