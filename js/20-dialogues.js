/* 20-dialogues.js
 *
 * La recherche dans les dialogues: tape une replique, tu tombes sur la scene
 * a la seconde pres. Elle s'ajoute aux resultats de la recherche (series,
 * categories, episodes), sous « Dans les dialogues ».
 *
 * Ou chercher: les sous-titres poses a cote des episodes (.vtt, .srt, .ass),
 * dans une langue a la fois — celle qu'on lit d'habitude, a changer d'un clic.
 *  - Dossier ouvert ici (l'app, Chrome): la page lit elle-meme les fichiers
 *    de cette langue a la premiere recherche, puis les garde en memoire.
 *  - Par le lien de partage: le serveur cherche pour elle (/__repliques,
 *    outils/repliques.py) — telecharger tous les .vtt a travers le tunnel
 *    couterait des dizaines de Mo.
 * Memes regles des deux cotes: accents et majuscules ignores, chaque mot
 * cherche au debut d'un mot de la replique, la phrase exacte d'abord.
 *
 * Anti-spoiler: une replique d'un episode pas encore vu (reglage « Cacher les
 * titres ») ne se montre pas d'office; un bouton les devoile.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ==================================================== dialogues ===== */
const REPL_MIN = 3;                        // en dessous, presque chaque replique repond
const REPL_MAX = 300;
const REPL_AFFICHEES = 30;
const REPL = {
  lus: new Map(),       // rel du sous-titre -> { cle, cues: [{ s, t, n }] } (lecture locale)
  jeton: 0,             // la recherche la plus recente: une plus ancienne ne pose rien
  devoiles: false,      // les repliques des episodes pas vus, montrees a la demande
  tout: false,          // « Afficher plus »
  dernier: null         // { q, langue, res }: le meme mot ne se recherche pas deux fois
};

/** La langue de base d'une piste: « fr2 » (passages forces) compte avec « fr ». */
function langueBase(l){ return String(l || 'und').toLowerCase().replace(/\d+$/, '').split('-')[0]; }
/** Les langues de sous-titres de la bibliotheque, la plus fournie d'abord. */
function languesRepliques(){
  const n = new Map();
  for (const a of S.animes) for (const e of a.episodes){
    const vues = new Set((e.subs || []).map(c => langueBase(c.lang)));
    for (const l of vues) n.set(l, (n.get(l) || 0) + 1);
  }
  return [...n.entries()].sort((x, y) => y[1] - x[1]).map(([l]) => l);
}
function langueRepliques(){
  const dispo = languesRepliques();
  const voulue = store.get('repliques.lang', null);
  if (voulue && dispo.includes(voulue)) return voulue;
  const lue = langueBase(store.get('sublang', null) || '');
  if (lue && lue !== 'und' && dispo.includes(lue)) return lue;
  return dispo.includes('fr') ? 'fr' : (dispo[0] || 'fr');
}
/** La piste d'un episode dans cette langue: le .vtt d'abord, puis la plus
    lourde (la complete, pas celle des passages forces). */
function pisteRepliques(ep, langue){
  let best = null;
  for (const c of pistesSousTitres(ep)){
    if (langueBase(c.lang) !== langue) continue;
    const vtt = extOf(c.name || c.rel) === 'vtt';
    if (!best || (vtt && !best.vtt) || (vtt === best.vtt && (c.size || 0) > (best.c.size || 0))) best = { c, vtt };
  }
  return best && best.c;
}
/* Le chemin d'un sous-titre tel que l'index le donne (sans « videos/ ») ->
   son episode. Refaite a chaque scan: la bibliotheque a pu changer. */
let replParSub = null, replScan = null;
function episodeDuSousTitre(rel){
  if (replScan !== S.animes){
    replScan = S.animes; replParSub = new Map();
    for (const a of S.animes) for (const e of a.episodes) for (const c of e.subs || [])
      replParSub.set(String(c.rel || '').replace(/^videos?\//i, ''), { ep: e, c });
  }
  return replParSub.get(String(rel).replace(/^videos?\//i, '')) || null;
}

/** Les mots a chercher, et la phrase entiere. */
function requeteRepliques(q){
  const brut = normaliserTexte(String(q).slice(0, 120));
  const mots = brut.split(' ').filter(Boolean);
  const jetons = mots.filter(m => m.length >= 2);
  return { brut, jetons: jetons.length ? jetons : mots };
}
function accordReplique(n, rq){
  const m = ' ' + n;
  if (!rq.jetons.every(j => m.includes(' ' + j))) return 0;
  return m.includes(' ' + rq.brut) ? 2 : 1;
}

/* ---- lecture locale: les fichiers de la langue, une fois ---- */
async function lireRepliquesLocales(langue, progres){
  const aLire = [];
  for (const a of S.animes) for (const e of a.episodes){
    const c = pisteRepliques(e, langue);
    if (!c) continue;
    const cle = (c.size || 0) + '|' + (c.ref && c.ref.file ? c.ref.file.lastModified : '');
    const deja = REPL.lus.get(c.rel);
    if (!deja || deja.cle !== cle) aLire.push({ c, cle });
  }
  let faits = 0;
  const ouvrier = async () => {
    while (aLire.length){
      const { c, cle } = aLire.shift();
      try {
        const texte = await texteSousTitres(c);
        const cues = repliquesDe(texte, extOf(c.name || c.rel)).map(r => {
          const t = texteNu(r.t);
          return { s: r.s, t, n: normaliserTexte(t) };
        });
        REPL.lus.set(c.rel, { cle, cues });
      } catch(e){ REPL.lus.set(c.rel, { cle, cues: [] }); }
      faits++;
      if (progres && faits % 10 === 0) progres(faits, faits + aLire.length);
    }
  };
  await Promise.all([ouvrier(), ouvrier(), ouvrier(), ouvrier()]);
}
async function chercherLocal(q, langue, progres){
  await lireRepliquesLocales(langue, progres);
  const rq = requeteRepliques(q), res = [];
  for (const a of S.animes) for (const e of a.episodes){
    const c = pisteRepliques(e, langue);
    const lu = c && REPL.lus.get(c.rel);
    if (!lu) continue;
    for (const cue of lu.cues){
      const ok = accordReplique(cue.n, rq);
      if (ok) res.push({ ep: e, c, s: cue.s, texte: cue.t, phrase: ok === 2 });
    }
  }
  return { res, total: res.length };
}
async function chercherServeur(q, langue){
  const r = await fetch('__repliques?q=' + encodeURIComponent(q) + '&langue=' + encodeURIComponent(langue),
                        { credentials: 'same-origin' });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const d = await r.json();
  const res = [];
  for (const x of d.resultats || []){
    const hit = episodeDuSousTitre(x.sub);
    if (hit) res.push({ ep: hit.ep, c: hit.c, s: +x.t || 0, texte: String(x.texte || ''), phrase: !!x.phrase });
  }
  return { res, total: d.total || res.length, tronque: !!d.tronque };
}
/** Les repliques qui repondent a `q`, rangees: la phrase exacte d'abord,
    puis dans l'ordre de la bibliotheque (serie, episode, minute). */
async function chercherRepliques(q, langue, progres){
  const r = S.mode === 'http' ? await chercherServeur(q, langue) : await chercherLocal(q, langue, progres);
  const rang = new Map(S.animes.map((a, i) => [a.key, i]));
  r.res.sort((x, y) => (y.phrase - x.phrase) || (rang.get(x.ep.anime) - rang.get(y.ep.anime)) ||
                       (x.ep.idx - y.ep.idx) || (x.s - y.s));
  if (r.res.length > REPL_MAX){ r.res.length = REPL_MAX; r.tronque = true; }
  return r;
}

/* ---- affichage, dans la page de recherche ---- */
/** Le texte de la replique, les mots trouves surlignes (accents compris). */
function surlignerReplique(texte, rq){
  let norm = '';
  const pos = [];
  // comme normaliserTexte: « fois, je » devient « fois je » (une seule espace),
  // sinon la phrase exacte ne se retrouvait pas et chaque mot etait surligne a part
  for (let i = 0; i < texte.length; i++){
    const n = texte[i].normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    for (const ch of n){
      const c = /[a-z0-9]/.test(ch) ? ch : ' ';
      if (c === ' ' && (!norm || norm[norm.length - 1] === ' ')) continue;
      norm += c; pos.push(i);
    }
  }
  const zones = [];
  const chercher = (j) => {
    let k = norm.indexOf(j);
    while (k >= 0){
      if (k === 0 || norm[k - 1] === ' ') zones.push([pos[k], pos[k + j.length - 1] + 1]);
      k = norm.indexOf(j, k + 1);
    }
  };
  if (rq.brut.includes(' ')) chercher(rq.brut);
  rq.jetons.forEach(chercher);
  zones.sort((x, y) => x[0] - y[0]);
  let out = '', i = 0;
  for (const [d, f] of zones){
    if (f <= i) continue;
    const dd = Math.max(d, i);
    out += esc(texte.slice(i, dd)) + '<mark>' + esc(texte.slice(dd, f)) + '</mark>';
    i = f;
  }
  return out + esc(texte.slice(i));
}
function repliqueHTML(r, rq){
  const a = S.byKey.get(r.ep.anime);
  const ou = [a ? a.title : r.ep.anime, nomCourtEpisode(r.ep), fmtTime(r.s)].join(' · ');
  return '<button type="button" class="repl" data-replique="' + esc(r.ep.rel) + '" data-t="' + r.s.toFixed(2) +
      '" data-st="' + esc(r.c.lang) + '" aria-label="' + esc(ou + ' : ' + r.texte) + '">' +
    '<span class="repl-th epth' + classeSpoil(r.ep) + '" data-thumb="' + esc(r.ep.rel) + '"></span>' +
    '<span class="repl-tx"><span class="repl-ou">' + esc(ou) + '</span>' +
      '<span class="repl-dit">« ' + surlignerReplique(r.texte, rq) + ' »</span></span>' +
    '<span class="repl-go" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="m6 4 14 8-14 8z"/></svg></span>' +
  '</button>';
}
function enteteRepliques(langue, compte){
  const langues = languesRepliques();
  const choix = langues.length > 1
    ? '<label class="repl-langue"><span>Langue</span><select data-repl-langue>' +
        langues.map(l => '<option value="' + esc(l) + '"' + (l === langue ? ' selected' : '') + '>' + esc(nomLangue(l, 1)) + '</option>').join('') +
      '</select></label>'
    : '';
  return '<div class="row-head"><h2>Dans les dialogues</h2>' +
    (compte ? '<span class="cnt">' + esc(compte) + '</span>' : '') + choix + '</div>';
}
/** Pose les resultats dans la section #replSec de la page de recherche. */
async function remplirRepliques(q){
  const sec = document.getElementById('replSec');
  if (!sec) return;
  const langue = langueRepliques();
  const rq = requeteRepliques(q);
  if (rq.brut.length < REPL_MIN || !languesRepliques().length){ sec.hidden = true; return; }
  const jeton = ++REPL.jeton;
  sec.hidden = false;
  let r;
  if (REPL.dernier && REPL.dernier.q === rq.brut && REPL.dernier.langue === langue) r = REPL.dernier.res;
  else {
    sec.innerHTML = enteteRepliques(langue, '') + '<p class="repl-attente">Recherche dans les sous-titres…</p>';
    try {
      r = await chercherRepliques(q, langue, (fait, total) => {
        if (jeton !== REPL.jeton) return;
        const p = sec.querySelector('.repl-attente');
        if (p) p.textContent = 'Lecture des sous-titres… ' + Math.round(fait / Math.max(1, total) * 100) + ' %';
      });
    } catch(e){
      if (jeton !== REPL.jeton) return;
      console.warn('Recherche dans les dialogues impossible', e);
      sec.innerHTML = enteteRepliques(langue, '') + '<p class="repl-attente">' + (S.horsLigne
        ? 'Sans réseau, la recherche dans les dialogues attend le retour du partage.'
        : 'La recherche dans les dialogues ne répond pas pour le moment.') + '</p>';
      return;
    }
    if (jeton !== REPL.jeton || !sec.isConnected) return;
    REPL.dernier = { q: rq.brut, langue, res: r };
  }
  if (jeton !== REPL.jeton || !sec.isConnected) return;
  // « Aucun titre » n'a plus rien a dire quand les dialogues repondent
  const vide = document.querySelector('#view-list .empty[data-sans-titre]');
  if (vide) vide.hidden = r.res.length > 0;
  // ce qui n'est pas encore vu attend qu'on le demande (anti-spoiler)
  const cacher = reglage('cacherTitres');
  const vus = cacher ? r.res.filter(x => !aVenir(x.ep)) : r.res;
  const caches = cacher ? r.res.length - vus.length : 0;
  const liste = REPL.devoiles ? r.res : vus;
  const montres = REPL.tout ? liste : liste.slice(0, REPL_AFFICHEES);
  const total = r.tronque ? 'plus de ' + REPL_MAX : String(r.total);
  const compte = r.res.length ? total + ' réplique' + (r.res.length > 1 || r.tronque ? 's' : '') : '';
  const ph = vide && r.res.length ? document.querySelector('#view-list .pagehead p') : null;
  if (ph) ph.textContent = compte + ' dans les dialogues';
  sec.innerHTML = enteteRepliques(langue, compte) +
    (montres.length ? '<div class="repl-liste">' + montres.map(x => repliqueHTML(x, rq)).join('') + '</div>' : '') +
    (!r.res.length ? '<p class="repl-attente">Aucune réplique ne contient « ' + esc(q) + ' » dans les sous-titres en ' + esc(nomLangue(langue, 1).toLowerCase()) + '.</p>' : '') +
    '<div class="repl-plus">' +
      (liste.length > montres.length ? '<button type="button" class="btn btn-ghost" data-repl-tout>Afficher les ' + liste.length + '</button>' : '') +
      (caches && !REPL.devoiles ? '<button type="button" class="btn btn-ghost" data-repl-devoiler>' +
        esc(fmtCount(caches, 'réplique', 'répliques')) + ' dans des épisodes pas encore vus</button>' : '') +
    '</div>';
  hydrate(sec);
}
/* Une nouvelle recherche repart replie (ni tout, ni ce qui spoile). */
function nouvelleRechercheRepliques(){ REPL.tout = false; REPL.devoiles = false; }
document.addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-replique],[data-repl-tout],[data-repl-devoiler]');
  if (!b) return;
  if (b.dataset.replique){
    const e = findEp(b.dataset.replique);
    // une seconde avant: la phrase commence a l'ecran, pas en plein milieu
    if (e) openPlayer(e, { a: Math.max(0.01, (+b.dataset.t || 0) - 1), st: b.dataset.st || undefined });
    return;
  }
  if (b.dataset.replTout !== undefined) REPL.tout = true;
  if (b.dataset.replDevoiler !== undefined) REPL.devoiles = true;
  remplirRepliques(S.query);
});
document.addEventListener('change', (ev) => {
  const s = ev.target.closest('[data-repl-langue]');
  if (!s) return;
  store.set('repliques.lang', s.value);
  nouvelleRechercheRepliques();
  remplirRepliques(S.query);
});
