/* 16-compte.js
 *
 * Le compte leger des invites: un pseudo, un mot de passe, et c'est tout.
 *
 * Un lien de partage temporaire est un site neuf a chaque lancement: ce que le
 * navigateur rangeait — progression, edits vus, reglages, identifiant de vote —
 * restait sur l'ancien lien. Connecte, tout cela est garde chez l'hote par le
 * serveur de partage et revient sur n'importe quel lien. Facultatif: sans
 * compte rien n'est refuse, les infos restent seulement dans ce navigateur.
 *
 * La session est un cookie HttpOnly que la page ne voit pas; elle ne connait
 * que le pseudo. Les notes de l'hote, ses categories, ses generiques ne
 * passent jamais par ici: ils viennent de ses fichiers, pas d'un compte.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ====================================================== compte ===== */
/* Ce qui suit le compte: ce qui est a l'invite. Les miniatures (th.) se
   refont toutes seules, et pesent trop pour voyager. */
const COMPTE_PREFIXES = /^(pg|rd|sc|oubli|fav|bilan)\./;
const COMPTE_CLES = new Set(['edvus', 'edstats', 'inviteId', 'sublang', 'subpos', 'vol', 'rate',
                             'edMute', 'edVol', 'edRate', 'svMode', 'svDir', 'rsize', 'reglages', 'avatar']);

function cleDuCompte(k){ return COMPTE_PREFIXES.test(k) || COMPTE_CLES.has(k); }

const COMPTE = { dispo: false, actif: false, pseudo: '', sale: false, minuteur: 0, onglet: 'connexion',
                 machine: false, hote: false,     // la machine de l'hote; un compte declare comme le sien
                 appli: false };                  // dans l'app Netflox: le compte de l'hote, sans serveur

/* L'app Netflox (app/) n'a pas de serveur: elle lit et ecrit elle-meme le
   fichier du compte de l'hote, et le passe a la page par window.netfloxApp.
   Ailleurs (navigateur, lien de partage) il n'existe pas: rien ne change. */
const APPLI = (window.netfloxApp && window.netfloxApp.compte) || null;

/* Toute ecriture d'une cle du compte le marque a sauver. Pas a chaque fois:
   la lecture pose sa position toutes les 4 secondes. Au plus une sauvegarde
   toutes les 5 secondes, et une derniere quand on quitte la page.
   Seules les cles changees depuis le dernier envoi reussi partent: le serveur
   fusionne cle par cle. Avant, tout le compte (souvent plus de 100 Ko)
   traversait le tunnel toutes les 5 s pendant la lecture, et l'envoi de
   sortie depassait les 64 Ko d'un sendBeacon: refuse sans bruit. */
const _storeSet = store.set.bind(store), _storeDel = store.del.bind(store);
let compteSilence = false;                      // pendant une fusion: rien a renvoyer
const compteCles = new Set();                   // changees depuis le dernier envoi reussi
store.set = (k, v) => { _storeSet(k, v); if (cleDuCompte(k)) compteSale(k); };
store.del = (k) => { _storeDel(k); if (cleDuCompte(k)) compteSale(k); };
function compteSale(k){
  if (!COMPTE.actif || compteSilence) return;
  if (k) compteCles.add(k);
  COMPTE.sale = true;
  if (!COMPTE.minuteur) COMPTE.minuteur = setTimeout(() => { COMPTE.minuteur = 0; compteSauver(); }, 5000);
}
function compteInstantane(){
  const d = {};
  for (const k of store.keys()) if (cleDuCompte(k)) d[k] = store.get(k, null);
  return d;
}
/** Des paquets de cles qui tiennent chacun sous `max` octets. */
function paquetsDe(d, max){
  const out = [];
  let cur = {}, taille = 16;
  for (const [k, v] of Object.entries(d)){
    const t = new Blob([JSON.stringify(k) + JSON.stringify(v)]).size + 2;
    if (taille + t > max && Object.keys(cur).length){ out.push(cur); cur = {}; taille = 16; }
    cur[k] = v; taille += t;
  }
  if (Object.keys(cur).length) out.push(cur);
  return out;
}
/* `tout`: tout le compte de ce navigateur (a la connexion: ce qu'il avait en plus). */
async function compteSauver(enPartant, tout){
  if (!COMPTE.actif || (!COMPTE.sale && !tout)) return;
  COMPTE.sale = false;
  // l'app ecrit sur le disque de son cote: l'envoi part meme si la page s'en va.
  // Les cles changees seulement: elle fusionne cle par cle comme le serveur, et
  // tout le compte (~300 Ko) repartait toutes les 5 s pendant la lecture
  if (COMPTE.appli){
    const d = tout ? compteInstantane() : {};
    if (!tout) for (const k of compteCles){ const v = store.get(k, null); if (v != null) d[k] = v; }
    compteCles.clear();
    if (Object.keys(d).length) APPLI.sauver(d);
    return;
  }
  const cles = tout ? store.keys().filter(cleDuCompte) : [...compteCles];
  compteCles.clear();
  const donnees = {};
  for (const k of cles){ const v = store.get(k, null); if (v != null) donnees[k] = v; }
  if (!Object.keys(donnees).length) return;
  const rendre = (ks) => { ks.forEach(k => compteCles.add(k)); COMPTE.sale = true; };
  // en quittant la page, fetch serait coupe: sendBeacon part quand meme, cookie
  // compris. Il refuse au-dela de 64 Ko: les cles partent par paquets, et ce qui
  // est refuse reste a envoyer (au prochain retour sur la page).
  if (enPartant && navigator.sendBeacon){
    for (const paquet of paquetsDe(donnees, 60000)){
      const ok = navigator.sendBeacon('__compte/sauver',
        new Blob([JSON.stringify({ donnees: paquet })], { type: 'application/json' }));
      if (!ok) rendre(Object.keys(paquet));
    }
    return;
  }
  try {
    const r = await fetch('__compte/sauver', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                               body: JSON.stringify({ donnees }) });
    if (r.status === 401){
      COMPTE.actif = false; COMPTE.pseudo = '';
      paintCompte();
      toast('Session terminée : reconnecte-toi pour garder tes infos', 'bad');
    } else if (!r.ok) rendre(cles);
  } catch(e){ rendre(cles); }
}
addEventListener('visibilitychange', () => { if (document.hidden) compteSauver(true); });
addEventListener('pagehide', () => compteSauver(true));

/* Les mesures d'un edit: celles du navigateur. Le coeur, lui, suit la
   decision la plus recente (jt, sinon l'heure du like): avant, une vieille
   fiche de l'edit gardee ici effacait le like pose sur un autre appareil, et
   la renvoyait au compte — les coups de coeur disparaissaient. La meme regle
   que fusionner_edstats (partager.py) et fusionner_edstats (app/src/compte.rs).
   momentDuCoeur vit dans 13-fil-edits.js: l'ecriture du fil s'en sert aussi. */
function fusionnerEdstats(ancien, recent){
  const out = Object.assign({}, ancien, recent);
  for (const [rel, s] of Object.entries(out)){
    const a = ancien[rel], r = recent[rel];
    if (!a || !r || typeof a !== 'object' || typeof r !== 'object') continue;
    const gagnant = momentDuCoeur(a) > momentDuCoeur(r) ? a : r;
    if (gagnant !== s){
      const t = Object.assign({}, s, { j: gagnant.j || 0 });
      if (gagnant.jt) t.jt = gagnant.jt;
      out[rel] = t;
    }
  }
  return out;
}

/* Ce que le compte apporte rejoint ce que le navigateur sait deja. Les
   positions datees: la plus recente. Les edits vus: les deux listes. Les
   reglages et l'identifiant de vote: ceux du compte, pour que les votes
   suivent la personne et non le navigateur. */
function compteFusionner(d, sansReglages){
  compteSilence = true;
  try {
    // les oublis d'abord: une position que la croix de « Reprendre » a
    // retiree ici, le compte la gardait et la rendait au chargement suivant
    for (const [k, v] of Object.entries(d || {}))
      if (k.startsWith('oubli.') && typeof v === 'number' && v > +store.get(k, 0)) store.set(k, v);
    for (const [k, v] of Object.entries(d || {})){
      if (!cleDuCompte(k) || v == null) continue;
      if (/^(pg|rd|sc)\./.test(k)){
        const serie = k.slice(3).split(k[0] === 's' ? '|' : '/')[0];
        if ((+v.at || 0) <= +store.get('oubli.' + serie, 0)) continue;
      }
      const ici = store.get(k, null);
      if (ici == null) store.set(k, v);
      // bilan.<mois>.<appareil>: un seul appareil l'ecrit, la plus recente est la bonne
      else if (/^(pg|rd|sc|fav|bilan)\./.test(k)){ if ((+v.at || 0) > (+ici.at || 0)) store.set(k, v); }
      else if (k.startsWith('oubli.')){ if (+v > +ici) store.set(k, v); }
      else if (k === 'edstats'){
        if (typeof v === 'object' && typeof ici === 'object') store.set(k, fusionnerEdstats(v, ici));
      }
      else if (k === 'edvus'){
        // les deux listes, et pour chaque edit le plus fort: 2 (vu quand il etait permis) ne redescend pas a 1
        if (typeof v === 'object' && typeof ici === 'object'){
          const t = Object.assign({}, v, ici);
          for (const r of Object.keys(v)) if ((+v[r] || 0) > (+t[r] || 0)) t[r] = v[r];
          store.set(k, t);
        }
      }
      // les reglages n'ont pas de date: au retour sur l'onglet, ceux d'ici sont les plus frais
      else if (!sansReglages) store.set(k, v);
    }
  } finally { compteSilence = false; }
  edVusCache = edStatsCache = null;              // relues au prochain fil d'edits
  favCache = null;
}

/* Au chargement, le serveur dit si les comptes existent chez lui et si un
   cookie de session nous connecte deja. */
/* Les votes donnes sans compte dans ce navigateur, sous un autre identifiant,
   rejoignent le compte: sinon la meme personne votait deux fois. */
async function rattacherVotes(ancien){
  if (!ancien || ancien === store.get('inviteId', null)) return;
  try {
    const r = await fetch('__compte/votes', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                              body: JSON.stringify({ ancien }) });
    const d = await r.json();
    // les notes affichees ont change: on recharge, une fois par session pour
    // ces votes-la — un serveur qui repondrait toujours « deplaces » ne fait
    // plus tourner la page en boucle
    if (d && d.deplaces){
      const marque = 'netflox.rattache.' + ancien;
      let deja = false;
      try { deja = sessionStorage.getItem(marque) === '1'; sessionStorage.setItem(marque, '1'); } catch(e){ deja = true; }
      if (!deja) location.reload();
      else majNotes();
    }
  } catch(e){}
}
/* Le compte d'un autre, reste dans ce navigateur sans deconnexion (la tele
   du salon): ses cles ne partent pas dans celui qui se connecte. */
function compteChange(pseudo){
  const dernier = store.get('compteDernier', null);
  store.set('compteDernier', pseudo);
  if (!dernier || dernier === pseudo) return;
  oublierCompteIci();
}
/** Retire du navigateur tout ce qui suit le compte (progression, edits vus,
    reglages, identifiant de vote). Rien n'est perdu: le compte le garde. */
function oublierCompteIci(){
  compteSilence = true;
  try { for (const k of store.keys()) if (cleDuCompte(k)) _storeDel(k); }
  finally { compteSilence = false; }
  compteCles.clear();
  edVusCache = edStatsCache = null;
  favCache = null;
}
/* Appelee au premier chargement, puis a chaque relecture de la bibliotheque
   (retour sur l'onglet): la seconde fois, ni message ni reglages remis. */
let compteDemarre = false;
function compteAuDemarrage(d){
  const premier = !compteDemarre;
  compteDemarre = true;
  COMPTE.dispo = !!(d && d.comptes);
  COMPTE.machine = !!(d && d.machine);
  COMPTE.versionPartage = (d && typeof d.version === 'string') ? d.version : null;
  if (COMPTE.dispo && d.compte && !premier && COMPTE.actif && COMPTE.pseudo === d.compte.pseudo){
    // ce que les autres appareils du compte ont fait entre-temps
    compteFusionner(d.compte.donnees, true);
    paintCompte();
    return;
  }
  if (COMPTE.dispo && d.compte){
    COMPTE.actif = true;
    COMPTE.pseudo = d.compte.pseudo;
    COMPTE.hote = !!d.compte.hote;
    compteChange(COMPTE.pseudo);
    const ancien = store.get('inviteId', null);
    compteFusionner(d.compte.donnees);
    rattacherVotes(ancien);
    if (ancien !== store.get('inviteId', null)) rafraichirMonVote();
    compteSauver(false, true);                   // ce que ce navigateur avait en plus
    if (S.animes.length) render();               // sinon le scan en cours s'en chargera

  } else if (!premier){
    // relecture: les rappels ont deja ete faits au premier chargement
  } else if (COMPTE.dispo && !d.hote && store.keys().some(k => /^pg\./.test(k)) && !store.get('rappelCompte', false)){
    // il a commence a regarder sans compte: une seule fois, on lui dit ce qu'il risque
    COMPTE.inviter = 'inscription';
  } else if (COMPTE.dispo && !d.hote && !store.keys().some(k => /^(pg|rd|sc)\./.test(k))){
    // un navigateur vierge: peut-etre un ami revenu par un nouveau lien
    COMPTE.inviter = 'connexion';
  }
  paintCompte();
}

/* ---------------------------------------------------- le panneau ---- */
const ICO_COMPTE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c1.4-3.6 4.2-5.3 7.5-5.3s6.1 1.7 7.5 5.3"/></svg>';
/* L'avatar: un rond decoupe dans l'affiche d'une serie, au lieu de
   l'initiale. Il suit le compte: { k: la serie, rel: le chemin de son affiche
   (pour comptes.html, qui n'a pas la bibliotheque), y: le cadrage vertical en
   %, 0 en haut }. Une serie disparue ou pas encore chargee: l'initiale. */
const AVATAR_Y = 22;                     // le haut d'une affiche: souvent le visage
function avatarChoisi(){
  const v = store.get('avatar', null);
  if (!v || typeof v !== 'object' || typeof v.k !== 'string') return null;
  const a = S.byKey && S.byKey.get(v.k);
  if (!a || !a.art) return null;
  const y = Number.isFinite(+v.y) ? Math.max(0, Math.min(100, Math.round(+v.y))) : AVATAR_Y;
  return { a, y };
}
function initialeDe(pseudo){
  // Array.from: un pseudo qui commence par un emoji n'est pas coupe en deux
  return esc((Array.from(pseudo || '')[0] || '').toUpperCase());
}
/** Le rond: l'initiale dessous, l'affiche par-dessus une fois chargee. */
function avatarRond(classe, av){
  const lettre = initialeDe(COMPTE.pseudo);
  if (!av) return '<span class="' + classe + '">' + lettre + '</span>';
  const x = cadrageOf(av.a.key);
  return '<span class="' + classe + ' cp-avatar">' + lettre +
    '<img data-art="' + esc(av.a.key) + '" data-mini="400" alt="" decoding="async" style="--ax:' +
    (x != null ? x : 50) + '%;--ay:' + av.y + '%"></span>';
}
let boutonCompteSig = '';
function peindreBoutonCompte(){
  const b = $('#btnCompte');
  if (!b) return;
  const av = COMPTE.actif ? avatarChoisi() : null;
  const sig = [COMPTE.dispo, COMPTE.actif, COMPTE.pseudo, av ? av.a.key + ':' + av.y : ''].join('|');
  if (sig === boutonCompteSig) return;
  boutonCompteSig = sig;
  b.hidden = !COMPTE.dispo;
  b.classList.toggle('connecte', COMPTE.actif);
  b.innerHTML = (COMPTE.actif ? avatarRond('cp-initiale', av) : ICO_COMPTE) +
    '<span class="tip">' + (COMPTE.actif ? esc(COMPTE.pseudo) : 'Compte') + '</span>';
  if (av) hydrate(b);
}
function paintCompte(){
  peindreBoutonCompte();
  const p = $('#comptePanel');
  if (p && !p.hidden) remplirCompte();
}
/* Les affiches proposees: ce que tu regardes (le plus recent d'abord), tes
   favoris, puis le reste de la bibliotheque. */
const AVATAR_CHOIX = 17;
function affichesPourAvatar(){
  const vues = new Map();
  for (const k of store.keys()){
    if (!k.startsWith('pg.')) continue;
    const v = store.get(k, null), key = k.slice(3).split('/')[0];
    if (v && +v.at > (vues.get(key) || 0)) vues.set(key, +v.at);
  }
  const ordre = [...vues.keys()].sort((x, y) => vues.get(y) - vues.get(x));
  for (const a of (typeof favList === 'function' ? favList() : [])) ordre.push(a.key);
  for (const a of S.animes) ordre.push(a.key);
  const out = [], vu = new Set();
  for (const key of ordre){
    if (vu.has(key)) continue;
    vu.add(key);
    const a = S.byKey.get(key);
    if (a && a.art && !a.cache) out.push(a);
    if (out.length >= AVATAR_CHOIX) break;
  }
  return out;
}
function zoneAvatar(){
  if (!S.animes.length) return '';
  const av = avatarChoisi(), ouvert = !!COMPTE.choixAvatar;
  let h = '<div class="cp-av-zone">' +
    '<button type="button" class="cp-av-actuel" data-cp="avatar" aria-expanded="' + ouvert + '">' +
      avatarRond('cp-av-grand', av) +
      '<span><b>Ton avatar</b><small>' + (av ? esc(av.a.title) : 'Ton initiale, ou l’affiche d’une série') + '</small></span>' +
      '<span class="cp-av-modif">' + (ouvert ? 'Fermer' : 'Changer') + '</span></button>';
  if (ouvert){
    h += '<div class="cp-av-choix" role="radiogroup" aria-label="Choisir un avatar">' +
      '<button type="button" role="radio" class="cp-av-opt cp-av-lettre" data-avatar=""' + (av ? '' : ' aria-checked="true"') +
        ' title="Ton initiale">' + initialeDe(COMPTE.pseudo) + '</button>' +
      affichesPourAvatar().map(a => {
        const x = cadrageOf(a.key), on = av && av.a.key === a.key;
        return '<button type="button" role="radio" class="cp-av-opt" data-avatar="' + esc(a.key) + '" aria-checked="' + !!on + '" title="' + esc(a.title) + '">' +
          '<img data-art="' + esc(a.key) + '" data-mini="400" alt="" loading="lazy" decoding="async" style="--ax:' + (x != null ? x : 50) +
          '%;--ay:' + (on ? av.y : AVATAR_Y) + '%"></button>';
      }).join('') + '</div>' +
      (av ? '<label class="cp-av-cadre"><span>Cadrage</span><input type="range" min="0" max="100" step="1" value="' + av.y +
        '" data-cp="avatar-y" aria-label="Cadrage de l’avatar, du haut au bas de l’affiche"></label>' : '');
  }
  return h + '</div>';
}
function choisirAvatar(key){
  const a = key ? S.byKey.get(key) : null;
  if (a && a.art) store.set('avatar', { k: a.key, rel: a.art.rel, y: AVATAR_Y });
  else store.del('avatar');
  paintCompte();
  const opt = $('#comptePanel [data-avatar][aria-checked="true"]');
  if (opt) opt.focus({ preventScroll: true });
}
function remplirCompte(msg){
  const p = $('#comptePanel');
  if (COMPTE.appli){
    p.innerHTML =
      '<h4>Compte : <b>' + esc(COMPTE.pseudo) + '</b></h4>' +
      zoneAvatar() +
      '<p class="cp-aide">Dans l’app, ce que tu regardes est enregistré dans ce compte : ' +
      'progression, edits vus, réglages. Tu les retrouves en te connectant sur un lien de partage, ' +
      'et ce que tu y regardes revient ici.</p>';
    hydrate(p);
    return;
  }
  if (COMPTE.actif && COMPTE.supprimer){
    // supprimer son compte: le mot de passe redemande, dans le panneau
    p.innerHTML =
      '<h4>Supprimer <b>' + esc(COMPTE.pseudo) + '</b> ?</h4>' +
      '<p class="cp-aide">Ta progression et tes réglages gardés chez l’hôte disparaissent. ' +
      'Tes notes déjà données restent comptées.</p>' +
      '<form class="cp-form cp-suppr" autocomplete="on">' +
        '<label class="cp-champ"><span>Ton mot de passe</span>' +
          '<input name="mdp" type="password" autocomplete="current-password" required></label>' +
        '<button class="btn btn-danger" type="submit">Supprimer mon compte</button>' +
        '<button class="btn btn-ghost" type="button" data-cp="garder">Annuler</button>' +
        '<p class="cp-err" role="alert">' + esc(msg || '') + '</p>' +
      '</form>';
    const champ = p.querySelector('input[name=mdp]');
    if (champ) setTimeout(() => champ.focus(), 0);
    return;
  }
  if (COMPTE.actif && COMPTE.sortir){
    p.innerHTML =
      '<h4>Te déconnecter ?</h4>' +
      '<p class="cp-aide">Tes infos restent gardées dans ton compte et quittent ce navigateur. ' +
      'Reconnecte-toi pour les retrouver.</p>' +
      '<div class="cp-sortir-l">' +
        '<button class="btn btn-primary" type="button" data-cp="deconnexion-ok">Se déconnecter</button>' +
        '<button class="btn btn-ghost" type="button" data-cp="garder">Annuler</button>' +
      '</div>';
    const b = p.querySelector('[data-cp="deconnexion-ok"]');
    if (b) setTimeout(() => b.focus(), 0);
    return;
  }
  if (COMPTE.actif){
    p.innerHTML =
      '<h4>Connecté : <b>' + esc(COMPTE.pseudo) + '</b></h4>' +
      zoneAvatar() +
      '<p class="cp-aide">Ta progression, tes edits vus et tes réglages sont gardés chez l’hôte. ' +
      'Sur un nouveau lien, reconnecte-toi pour tout retrouver.</p>' +
      // depuis sa machine seulement: un ami ne peut pas s'en reclamer
      (COMPTE.machine
        ? '<label class="cp-hote"><input type="checkbox" data-cp="hote"' + (COMPTE.hote ? ' checked' : '') + '>' +
          '<span><b>C’est mon compte d’hôte</b><small>Mes notes comptent comme celles de l’hôte, ' +
          'même depuis le lien partagé, et jamais en double.</small></span></label>'
        : COMPTE.hote ? '<p class="cp-note">Compte de l’hôte : tes notes comptent comme les siennes.</p>' : '') +
      (COMPTE.machine ? '<a class="cp-gerer" href="comptes.html" target="_blank" rel="noopener">Gérer les comptes de tes potes →</a>' : '') +
      '<button class="btn btn-ghost cp-sortir" data-cp="deconnexion">Se déconnecter</button>' +
      '<div class="cp-pied"><button class="cp-lien cp-export" type="button" data-cp="exporter">Télécharger mes données</button>' +
      '<button class="cp-lien" type="button" data-cp="supprimer">Supprimer mon compte…</button></div>';
    hydrate(p);
    return;
  }
  const ins = COMPTE.onglet === 'inscription';
  p.innerHTML =
    '<h4>Compte</h4>' +
    '<p class="cp-aide">Facultatif : tout marche sans. Mais sans compte, tes infos restent dans ce navigateur ' +
    'et se perdent avec un nouveau lien.</p>' +
    (COMPTE.machine ? '<a class="cp-gerer" href="comptes.html" target="_blank" rel="noopener">Gérer les comptes de tes potes →</a>' : '') +

    '<div class="cp-onglets">' +
      '<button type="button" data-cp-onglet="connexion"' + (ins ? '' : ' class="on"') + '>Se connecter</button>' +
      '<button type="button" data-cp-onglet="inscription"' + (ins ? ' class="on"' : '') + '>Créer un compte</button>' +
    '</div>' +
    '<form class="cp-form" autocomplete="on">' +
      '<label class="cp-champ"><span>Pseudo</span>' +
        '<input name="pseudo" autocomplete="username" maxlength="24" autocapitalize="off" spellcheck="false" required></label>' +
      '<label class="cp-champ"><span>Mot de passe</span>' +
        '<input name="mdp" type="password" autocomplete="' + (ins ? 'new-password' : 'current-password') + '"' +
          (ins ? ' minlength="8" aria-describedby="cpAideMdp"' : '') + ' required>' +
        (ins ? '<small id="cpAideMdp">8 caractères au moins</small>' : '') + '</label>' +
      '<button class="btn btn-primary" type="submit">' + (ins ? 'Créer mon compte' : 'Se connecter') + '</button>' +
      '<p class="cp-err" role="alert">' + esc(msg || '') + '</p>' +
      (ins ? '<p class="cp-note">Ce que tu as déjà regardé ici sera gardé dans le compte. ' +
             'L’hôte de ce partage peut voir ce que tu regardes et tes notes.</p>' : '') +
    '</form>';
  const champ = p.querySelector('input[name=pseudo]');
  if (champ) setTimeout(() => champ.focus(), 0);
}
async function supprimerMonCompte(f){
  const bouton = f.querySelector('button[type=submit]');
  bouton.disabled = true;
  let r = null;
  try {
    const rep = await fetch('__compte/supprimer', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                   body: JSON.stringify({ mdp: f.mdp.value }) });
    r = await rep.json();
  } catch(e){}
  bouton.disabled = false;
  if (!r || !r.ok) return remplirCompte((r && r.erreur) || 'Le partage ne répond pas');
  COMPTE.actif = false; COMPTE.pseudo = ''; COMPTE.supprimer = false;
  oublierCompteIci();
  store.del('compteDernier');
  paintCompte(); fermerCompte();
  if (S.animes.length) render();
  toast('Compte supprimé');
}
/* L'invitation au compte ne tombe plus au chargement, avant meme qu'on ait vu
   une serie (et par-dessus l'avertissement de navigation privee): elle
   attend le premier geste qui merite d'etre garde — un episode ferme apres
   l'avoir regarde, une note, un ajout a « Ma liste ». Une seule fois. */
function inviterCompte(){
  const quoi = COMPTE.inviter;
  if (!quoi || COMPTE.actif) return;
  COMPTE.inviter = null;
  if (quoi === 'inscription') store.set('rappelCompte', true);
  setTimeout(() => toastQuandLibre(() => quoi === 'inscription'
    ? toastAction('Crée un compte pour retrouver ta progression sur un autre appareil', 'Créer', () => ouvrirCompte('inscription'))
    : toastAction('Déjà un compte ? Retrouve tes infos', 'Se connecter', () => ouvrirCompte('connexion'))), 900);
}
function ouvrirCompte(onglet){
  if (onglet) COMPTE.onglet = onglet;
  const p = $('#comptePanel');
  p.hidden = false;
  remplirCompte();
  setTimeout(() => { if (!p.hidden && !p.contains(document.activeElement)) p.focus({ preventScroll: true }); }, 0);
}
function fermerCompte(){ const p = $('#comptePanel'); if (p) p.hidden = true; COMPTE.supprimer = false; COMPTE.sortir = false; }

$('#btnCompte').addEventListener('click', (ev) => {
  ev.stopPropagation();
  if ($('#comptePanel').hidden) ouvrirCompte(); else fermerCompte();
});
document.addEventListener('pointerdown', (ev) => {
  const p = $('#comptePanel');
  if (p && !p.hidden && !p.contains(ev.target) && !ev.target.closest('#btnCompte')) fermerCompte();
});
addEventListener('keydown', (ev) => {
  if (ev.key !== 'Escape' || $('#comptePanel').hidden) return;
  const dedans = $('#comptePanel').contains(document.activeElement);
  fermerCompte();
  if (dedans) $('#btnCompte').focus({ preventScroll: true });
});
// le cadrage se voit en direct, sur le bouton du haut et dans le panneau
$('#comptePanel').addEventListener('input', (ev) => {
  if (!ev.target.matches('[data-cp="avatar-y"]')) return;
  const v = store.get('avatar', null);
  if (!v || typeof v !== 'object') return;
  const y = Math.max(0, Math.min(100, Math.round(+ev.target.value || 0)));
  store.set('avatar', Object.assign({}, v, { y }));
  for (const img of $$('.cp-avatar img, .cp-av-opt[aria-checked="true"] img')) img.style.setProperty('--ay', y + '%');
  boutonCompteSig = '';                  // le prochain dessin repart du bon cadrage
});
$('#comptePanel').addEventListener('change', async (ev) => {
  const c = ev.target.closest('[data-cp="hote"]');
  if (!c) return;
  c.disabled = true;
  let d = null;
  try {
    const r = await fetch('__compte/hote', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                             body: JSON.stringify({ actif: c.checked }) });
    d = await r.json();
  } catch(e){}
  if (!d || !d.ok){ c.checked = !c.checked; c.disabled = false; return toast('Réglage refusé par le partage', 'bad'); }
  toast(c.checked ? 'Compte de l’hôte' + (d.deplaces ? ' : ' + fmtCount(d.deplaces, 'vote en double rangé', 'votes en double rangés') : '')
                  : 'Ce compte note de nouveau en invité', 'ok');
  setTimeout(() => location.reload(), 900);     // les notes changent de case: on repart propre
});
$('#comptePanel').addEventListener('click', async (ev) => {
  const o = ev.target.closest('[data-cp-onglet]');
  if (o){ COMPTE.onglet = o.dataset.cpOnglet; remplirCompte(); return; }
  if (ev.target.closest('[data-cp="exporter"]')){ telechargerMesDonnees(); return; }
  if (ev.target.closest('[data-cp="avatar"]')){
    COMPTE.choixAvatar = !COMPTE.choixAvatar; remplirCompte();
    const b = $('#comptePanel [data-cp="avatar"]');
    if (b) b.focus({ preventScroll: true });
    return;
  }
  const opt = ev.target.closest('[data-avatar]');
  if (opt){ choisirAvatar(opt.dataset.avatar); return; }
  if (ev.target.closest('[data-cp="supprimer"]')){ COMPTE.supprimer = true; remplirCompte(); return; }
  if (ev.target.closest('[data-cp="garder"]')){ COMPTE.supprimer = false; COMPTE.sortir = false; remplirCompte(); return; }
  if (ev.target.closest('[data-cp="deconnexion"]')){ COMPTE.sortir = true; remplirCompte(); return; }
  if (ev.target.closest('[data-cp="deconnexion-ok"]')){
    COMPTE.sortir = false;
    await compteSauver();

    try { await fetch('__compte/deconnexion', { method: 'POST' }); } catch(e){}
    COMPTE.actif = false; COMPTE.pseudo = '';
    // la personne suivante ne vote plus sous son identifiant et n'herite pas
    // de son historique
    oublierCompteIci();
    store.del('compteDernier');
    paintCompte(); fermerCompte();
    if (S.animes.length) render();
    toast('Déconnecté : tes infos restent dans ton compte');
  }
});
$('#comptePanel').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  if (ev.target.classList.contains('cp-suppr')) return supprimerMonCompte(ev.target);
  const f = ev.target, ins = COMPTE.onglet === 'inscription';
  const pseudo = f.pseudo.value.trim(), mdp = f.mdp.value;
  const bouton = f.querySelector('button[type=submit]');
  bouton.disabled = true;
  let r = null;
  try {
    const rep = await fetch('__compte/' + (ins ? 'inscription' : 'connexion'), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(ins ? { pseudo, mdp, donnees: compteInstantane() } : { pseudo, mdp }) });
    r = await rep.json();
  } catch(e){}
  bouton.disabled = false;
  if (!r || !r.ok) return remplirCompte((r && r.erreur) || 'Le partage ne répond pas');
  COMPTE.actif = true;
  COMPTE.pseudo = r.pseudo;
  if (!ins){
    compteChange(r.pseudo);
    const ancien = store.get('inviteId', null);
    compteFusionner(r.donnees); compteSauver(false, true);
    rattacherVotes(ancien);
    if (ancien !== store.get('inviteId', null)) rafraichirMonVote();

  } else store.set('compteDernier', r.pseudo);

  paintCompte(); fermerCompte();
  if (S.animes.length) render();
  toast(ins
 ? 'Compte créé : bienvenue ' + r.pseudo : 'Content de te revoir, ' + r.pseudo, 'ok');
});

/* ------------------------------------------------- dans l'app ------- */
/* Le compte de l'hote est celui de l'app, d'office: sa progression, ses
   edits vus et ses reglages y arrivent au demarrage, et ce qu'on fait ici y
   repart. Ce que l'app savait en plus (repris de l'ancienne app ou du
   navigateur) le rejoint aussi. */
function compteAppli(){
  const c = APPLI.lire(false);
  if (!c) return;
  COMPTE.appli = COMPTE.dispo = COMPTE.actif = true;
  COMPTE.pseudo = c.pseudo;
  COMPTE.hote = !!c.hote;
  compteFusionner(c.donnees);
  compteSauver(false, true);
  paintCompte();
}
/* Regarde sur le telephone pendant que l'app reste ouverte: en revenant sur
   la fenetre, ce que le compte a appris d'ailleurs la rejoint. */
addEventListener('visibilitychange', () => {
  if (!COMPTE.appli || document.hidden) return;
  const c = APPLI.lire(true);                    // null si rien n'a bouge depuis
  if (!c) return;
  compteFusionner(c.donnees, true);
  if (S.animes.length) render();
});
if (APPLI) compteAppli();
