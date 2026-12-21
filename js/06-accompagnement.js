/* 06-accompagnement.js
 *
 * Les fichiers bibliotheque.json: lecture, fusion, ecriture, et la source
 * d'un media (poignee locale ou adresse reseau).
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ========================================= fichier d'accompagnement == */
/* Repères de générique et catégories sont écrits dans un petit JSON déposé
   dans le dossier de la série, à côté de sa jaquette. Le navigateur ne peut
   écrire que si le dossier a été ouvert en lecture-écriture (Chrome/Edge). */
const SIDECAR = 'bibliotheque.json';

async function checkWrite(){
  if (S.mode !== 'fs' || !S.dirHandle) return false;
  try { return (await S.dirHandle.queryPermission({ mode:'readwrite' })) === 'granted'; }
  catch(e){ return false; }
}
/** Relit les fichiers d'accompagnement: ils font foi sur le stockage local. */
/* Un fichier present mais illisible (JSON coupe, ecriture concurrente) n'est
   plus traite comme absent: l'ignorer puis le reecrire effacait ce qu'il
   etait seul a garder. Sa serie n'est plus ecrite tant qu'il n'est pas
   repare — comme le fait le serveur de partage — et on le dit une fois. */
const sidecarsAbimes = new Set();
/* Ce que chaque fiche contenait a sa derniere lecture ou ecriture par cette
   page: la base de la fusion a trois au moment d'ecrire (voir fusionnerFiche).
   {} pour une serie sans fiche. */
const ficheBase = new Map();
async function readSidecars(){
  if (S.mode !== 'fs') return 0;
  // ce qui attendait ses 500 ms part avant d'etre relu: sinon la relecture,
  // qui fait foi, l'effacerait
  await ecrireFichesEnAttente();
  sidecarsAbimes.clear();
  ficheBase.clear();
  let found = 0;
  const stale = [];
  const lues = [];
  S.loading = true;
  try {
  for (const a of S.animes){
    const dir = S.seriesDirs.get(a.key);
    if (!dir) continue;
    let data, fh;
    try { fh = await dir.getFileHandle(SIDECAR); } catch(e){ ficheBase.set(a.key, {}); continue; }   // absent
    try {
      data = JSON.parse(await (await fh.getFile()).text());
    } catch(e){
      sidecarsAbimes.add(a.key);
      console.warn(a.key + '/' + SIDECAR + ' illisible, laissé tel quel', e);
      continue;
    }
    if (!data || typeof data !== 'object' || Array.isArray(data)){
      sidecarsAbimes.add(a.key);
      console.warn(a.key + '/' + SIDECAR + ' n\'est pas une fiche, laissé tel quel');
      continue;
    }
    found++;
    // le fichier a voyage avec son dossier: s'il porte encore l'ancien nom,
    // c'est un renommage, et tout ce que le navigateur range dessous suit.
    if (data.serie && data.serie !== a.key && renommerSerie(data.serie, a.key))
      stale.push(a.key);
    ficheBase.set(a.key, data);
    lues.push([a, data]);
  }
  // une fiche qui porte encore d'anciens noms (RENOMMES) est reecrite aux nouveaux
  for (const k of appliquerFiches(lues)) stale.push(k);
  for (const [a, data] of lues)
    if (mergeProgress(a, data.progression, data.oubli)) stale.push(a.key);
  // les votes des invites, poses par le partage dans un fichier a part
  for (const a of S.animes){
    const dir = S.seriesDirs.get(a.key);
    if (!dir) continue;
    try {
      const fh = await dir.getFileHandle('notes-invites.json');
      adopterInvites(a.key, JSON.parse(await (await fh.getFile()).text()));
    } catch(e){}
  }
  } finally { S.loading = false; }
  // ce que le navigateur avait de plus frais n'était pas encore sur le disque
  stale.forEach(k => saveSidecar(k));
  for (const k of apresRelecture) saveSidecar(k);
  apresRelecture.clear();
  reconcilierFavoris();
  return found;
}

/**
 * Fusionne la progression du fichier avec celle du navigateur: pour chaque
 * entrée, la plus récente gagne. Renvoie vrai si le navigateur était en avance,
 * auquel cas le fichier sera réécrit.
 */
function mergeProgress(a, prog, oubliFichier){
  let oubli = store.get(OUBLI + a.key, 0);     // coup de balai: date de l'oubli
  let localAhead = false;
  if (typeof oubliFichier === 'number' && oubliFichier > oubli){
    // une autre page a oublie la serie: ce que celle-ci en gardait d'avant part aussi
    for (const k of store.keys()){
      if (!isProgressKey(k, a.key)) continue;
      const v = store.get(k, null);
      if (!v || typeof v !== 'object' || !((+v.at || 0) > oubliFichier)) store.del(k);
    }
    store.set(OUBLI + a.key, oubliFichier);
    oubli = oubliFichier;
  } else if (oubli && !(oubliFichier >= oubli)) localAhead = true;   // le fichier ne sait pas encore l'oubli
  if (!prog || typeof prog !== 'object') return localAhead;
  const merge = (disk, here, keep) => {
    if (!disk || typeof disk.at !== 'number') return;
    if (disk.at <= oubli){ localAhead = true; return; }   // le fichier retarde: il sera reecrit
    const mine = here ? (here.at || 0) : -1;
    if (mine >= disk.at){ if (mine > disk.at) localAhead = true; return; }
    keep();
  };
  for (const [rel, v] of Object.entries(prog.videos || {})){
    const full = a.key + '/' + rel;
    if (!v || typeof v.t !== 'number' || typeof v.d !== 'number') continue;
    merge(v, store.get('pg.' + full, null),
          () => store.set('pg.' + full, { t: v.t, d: v.d, done: !!v.vu, at: v.at }));
  }
  for (const [rel, v] of Object.entries(prog.lectures || {})){
    const full = a.key + '/' + rel;
    if (!v || typeof v.p !== 'number') continue;
    merge(v, getReadPos(full), () => store.set(readKey(full), v.page > 0 ? { p: v.p, at: v.at, page: Math.floor(v.page) } : { p: v.p, at: v.at }));
  }
  for (const [ref, v] of Object.entries(prog.scans || {})){
    const spec = a.key + '|' + ref;
    if (!v || typeof v.p !== 'number') continue;
    merge(v, getScanPos(spec), () => store.set(scanKey(spec), { p: v.p, at: v.at }));
  }
  return localAhead;
}
/** Ce que la série doit retenir, sous la forme écrite dans le fichier. */
function sidecarData(a){
  const releve = (prefixe) => {
    const out = {};
    for (const e of a.episodes){
      const seg = store.get(prefixe + e.rel, null);
      if (seg && seg.start != null && seg.end != null && seg.end > seg.start)
        out[e.rel.slice(a.key.length + 1)] = {
          start: Math.round(seg.start * 100) / 100,
          end:   Math.round(seg.end   * 100) / 100
        };
    }
    return out;
  };
  const generiques = releve('intro.');
  const generiques_fin = releve('outro.');
  const videos = {};
  for (const e of a.episodes){
    const pg = getProgress(e);
    if (!pg || !pg.at || (!pg.done && pg.t > 0 && pg.t <= 20)) continue;
    videos[e.rel.slice(a.key.length + 1)] = {
      t: Math.round(pg.t * 10) / 10, d: Math.round(pg.d * 10) / 10, vu: !!pg.done, at: pg.at
    };
  }
  const lectures = {};
  for (const d of a.docs){
    const pos = getReadPos(d.rel);
    if (!pos || !pos.at || pos.p < 0.005) continue;
    lectures[d.rel.slice(a.key.length + 1)] = Object.assign({ p: Math.round(pos.p * 1e4) / 1e4, at: pos.at }, pos.page ? { page: pos.page } : {});
  }
  const scans = {};
  for (const g of a.scanGroups || []) for (const c of g.chapters){
    const pos = getScanPos(chapSpec(a, g, c));
    if (!pos || !pos.at) continue;
    scans[g.key + '|' + c.key] = { p: pos.p, at: pos.at };
  }
  const progression = {};
  if (Object.keys(videos).length)   progression.videos = videos;
  if (Object.keys(lectures).length) progression.lectures = lectures;
  if (Object.keys(scans).length)    progression.scans = scans;

  const notesEp = {}, imdbEp = {}, titresEp = {};
  for (const e of a.episodes){
    const court = e.rel.slice(a.key.length + 1);
    const v = epNoteOf(e.rel);   if (v) notesEp[court] = v;
    const w = epImdbOf(e.rel);   if (w) imdbEp[court] = w;
    const t = epTitreOf(e.rel);  if (t) titresEp[court] = t;
  }
  // jusqu'ou chaque edit montre l'histoire (l'ecran Annoter): a garder tel quel
  const spoils = spoilMap(), spoilEdits = {};
  for (const e of a.edits){
    const v = spoils[e.rel];
    if (typeof v === 'string' && v) spoilEdits[e.rel.slice(a.key.length + 1)] = v;
  }
  // les coups de coeur de l'hote: l'app, Opera et le lien les lisent ici
  // (j: l'heure du like, 0 s'il est retire; jt: l'heure de la decision)
  const st = edStats(), coeurs = {};
  for (const e of a.edits){
    const s = st[e.rel];
    if (s && (s.j || s.jt)) coeurs[e.rel.slice(a.key.length + 1)] = { j: s.j || 0, jt: s.jt || s.j };
  }
  const data = { version: 1, serie: a.key, categories: catsOf(a.key) };
  if (descOf(a.key)) data.description = descOf(a.key);
  if (cadrageOf(a.key) != null) data.affiche_x = cadrageOf(a.key);
  if (noteOf(a.key)) data.note = noteOf(a.key);
  if (imdbOf(a.key)) data.note_imdb = imdbOf(a.key);
  if (Object.keys(notesEp).length) data.notes_episodes = notesEp;
  if (Object.keys(imdbEp).length)  data.notes_episodes_imdb = imdbEp;
  if (Object.keys(titresEp).length) data.titres_episodes = titresEp;
  data.generiques = generiques;
  if (Object.keys(generiques_fin).length) data.generiques_fin = generiques_fin;
  if (Object.keys(spoilEdits).length) data.spoil_edits = spoilEdits;
  if (Object.keys(coeurs).length) data.coeurs_edits = coeurs;
  if (isFav(a.key)) data.favori = true;
  const oubli = store.get(OUBLI + a.key, 0);
  if (oubli) data.oubli = oubli;        // l'oubli d'une reprise vaut pour tous les navigateurs
  if (Object.keys(progression).length) data.progression = progression;
  return data;
}
/** Vrai quand il n'y a plus rien à retenir: le fichier est alors retiré. */
function sidecarEmpty(d){
  return !d.categories.length && !Object.keys(d.generiques).length &&
         !d.generiques_fin && !d.favori && !d.progression &&
         !d.note && !d.notes_episodes && !d.note_imdb &&
         !d.notes_episodes_imdb && !d.description && !d.titres_episodes && d.affiche_x == null &&
         !d.spoil_edits && !d.coeurs_edits && !d.oubli && !Object.keys(d).some(k => !CHAMPS_CONNUS.has(k));

}
/* --------------------------------------------------- fusion a trois --
 * La page n'est pas seule a ecrire les fiches: le partage y pose notes,
 * reperes et annotations faits depuis le lien, notes_imdb.py y met notes et
 * titres. Reecrire la fiche depuis la memoire de la page effacait tout ca.
 *
 * Avant d'ecrire, on relit donc le fichier, et champ par champ (entree par
 * entree pour les tables d'episodes):
 *   - la page n'y a pas touche depuis sa derniere lecture (meme valeur que la
 *     base): le fichier decide, y compris quand il l'a retire;
 *   - la page l'a change: sa valeur gagne, y compris un retrait.
 * Les positions de lecture, quand les deux cotes ont bouge, vont a la plus
 * recente. Ce qui concerne un fichier absent du scan (episode en cours de
 * reencodage, edit deplace) et les champs que la page ne connait pas restent
 * tels que le fichier les a. */
const CHAMPS_SERIE = ['categories', 'description', 'affiche_x', 'note', 'note_imdb', 'favori'];
const CHAMPS_EPISODES = ['notes_episodes', 'notes_episodes_imdb', 'titres_episodes', 'generiques', 'generiques_fin'];
const CHAMPS_CONNUS = new Set(['version', 'serie', 'oubli', 'spoil_edits', 'coeurs_edits', 'progression',
                               ...CHAMPS_SERIE, ...CHAMPS_EPISODES]);
function jsonStable(v){
  if (v === undefined) return '~';
  return JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x))
    ? Object.keys(x).sort().reduce((o, c) => (o[c] = x[c], o), {}) : x);
}
const memeValeur = (x, y) => jsonStable(x) === jsonStable(y);
const objet = (o) => (o && typeof o === 'object' && !Array.isArray(o)) ? o : {};
function fusionTable(disque, page, base, possede, recent){
  disque = objet(disque); page = objet(page); base = objet(base);
  const out = {};
  for (const k of new Set([...Object.keys(disque), ...Object.keys(page), ...Object.keys(base)])){
    let v = disque[k];
    if (possede(k)){
      const pChange = !memeValeur(page[k], base[k]), dChange = !memeValeur(disque[k], base[k]);
      if (pChange && dChange && recent){
        // les deux ont bouge: la plus recente gagne (un retrait perd contre une mise a jour)
        if (page[k] === undefined) v = disque[k];
        else if (disque[k] === undefined) v = page[k];
        else v = (+page[k].at || 0) >= (+disque[k].at || 0) ? page[k] : disque[k];
      } else if (pChange) v = page[k];
    }
    if (v !== undefined) out[k] = v;
  }
  return out;
}
function fusionnerFiche(disque, page, base, a){
  const court = (rel) => rel.slice(a.key.length + 1);
  const eps   = new Set(a.episodes.map(e => court(e.rel)));
  const edits = new Set(a.edits.map(e => court(e.rel)));
  const docs  = new Set(a.docs.map(d => court(d.rel)));
  const chaps = new Set();
  for (const g of a.scanGroups || []) for (const c of g.chapters) chaps.add(g.key + '|' + c.key);
  const out = {};
  // ce que la page ne connait pas suit le fichier
  for (const k of Object.keys(disque)) if (!CHAMPS_CONNUS.has(k)) out[k] = disque[k];
  out.version = page.version;
  out.serie = page.serie;
  for (const k of CHAMPS_SERIE){
    const v = memeValeur(page[k], base[k]) ? disque[k] : page[k];
    if (v !== undefined) out[k] = v;
  }
  if (!Array.isArray(out.categories)) out.categories = [];
  for (const k of CHAMPS_EPISODES){
    const t = fusionTable(disque[k], page[k], base[k], (c) => eps.has(c));
    if (Object.keys(t).length || k === 'generiques') out[k] = t;
  }
  const sp = fusionTable(disque.spoil_edits, page.spoil_edits, base.spoil_edits, (c) => edits.has(c));
  if (Object.keys(sp).length) out.spoil_edits = sp;
  // les coeurs: pour chaque edit, la decision la plus recente, d'ou qu'elle vienne
  const cd = objet(disque.coeurs_edits), cp = objet(page.coeurs_edits), coeurs = {};
  for (const c of new Set([...Object.keys(cd), ...Object.keys(cp)])){
    const x = cd[c], y = cp[c];
    const v = !y ? x : !x ? y : momentDuCoeur(y) >= momentDuCoeur(x) ? y : x;
    if (v && typeof v === 'object') coeurs[c] = v;
  }
  if (Object.keys(coeurs).length) out.coeurs_edits = coeurs;
  const oubli = Math.max(+disque.oubli || 0, +page.oubli || 0);
  if (oubli) out.oubli = oubli;
  const pd = objet(disque.progression), pp = objet(page.progression), pb = objet(base.progression);
  const prog = {};
  for (const [k, possede] of [['videos', eps], ['lectures', docs], ['scans', chaps]]){
    const t = fusionTable(pd[k], pp[k], pb[k], (c) => possede.has(c), true);
    for (const c of Object.keys(t)) if (!t[c] || !((+t[c].at || 0) > oubli)) delete t[c];
    if (Object.keys(t).length) prog[k] = t;
  }
  if (Object.keys(prog).length) out.progression = prog;
  return out;
}
/* Les tables relues d'un coup: chaque setter reecrivait sa table entiere une
   fois par episode, des centaines de Mo de JSON a chaque scan. Quand la page
   peut ecrire, la fiche fait foi: ce qu'elle n'a plus a ete retire ailleurs
   (depuis le lien, dans un autre navigateur) et part d'ici aussi. Sans droit
   d'ecriture, la page ne fait qu'ajouter: ses gestes ne vivent que chez elle. */
/* Renvoie les series dont la fiche porte encore d'anciens noms (RENOMMES):
   elles sont a reecrire. Prend aussi, au passage, les gains mesures
   (gains_edits, outils/mesurer_edits.py) et les coeurs (coeurs_edits). */
function appliquerFiches(lues){
  const aReecrire = [];
  if (!lues.length) return aReecrire;
  const faitFoi = S.canWrite && !S.shared;
  const noms = ['cats', 'favs', 'notes', 'imdb', 'descs', 'cadrages', 'titres', 'epnotes', 'epimdb', 'spoils'];
  const t = {}, avant = {};
  for (const nom of noms){
    t[nom] = objet(store.get(nom, {}));
    avant[nom] = JSON.stringify(t[nom]);
  }
  const reperes = faitFoi ? store.keys().filter(k => k.startsWith('intro.') || k.startsWith('outro.')) : [];
  for (const [a, data] of lues){
    const key = a.key, pre = key + '/';
    const favAvant = t.favs[key];
    if (faitFoi){
      for (const nom of ['cats', 'favs', 'notes', 'imdb', 'descs', 'cadrages']) delete t[nom][key];
      for (const nom of ['titres', 'epnotes', 'epimdb', 'spoils'])
        for (const k of Object.keys(t[nom])) if (k.startsWith(pre)) delete t[nom][k];
      for (const k of reperes) if (k.slice(k.indexOf('.') + 1).startsWith(pre)) store.del(k);
    }
    if (Array.isArray(data.categories)){
      const l = data.categories.filter(c => typeof c === 'string');
      if (l.length) t.cats[key] = l;
    }
    if (data.favori) t.favs[key] = favAvant || Date.now();
    const note = normNote(data.note);       if (note) t.notes[key] = note;
    const imdb = normNote(data.note_imdb);  if (imdb) t.imdb[key] = imdb;
    if (typeof data.description === 'string' && data.description.trim()) t.descs[key] = data.description.trim();
    if (typeof data.affiche_x === 'number' && data.affiche_x >= 0 && data.affiche_x <= 100)
      t.cadrages[key] = Math.round(data.affiche_x);
    for (const [rel, v] of Object.entries(objet(data.notes_episodes))){
      const n = normNote(v); if (n) t.epnotes[pre + rel] = n;
    }
    for (const [rel, v] of Object.entries(objet(data.notes_episodes_imdb))){
      const n = normNote(v); if (n) t.epimdb[pre + rel] = n;
    }
    for (const [rel, s] of Object.entries(objet(data.titres_episodes))){
      const ti = typeof s === 'string' ? titreUtile(s) : '';
      if (ti) t.titres[pre + rel] = ti;
    }
    const spoils = spoilsRenommes(key, objet(data.spoil_edits));
    for (const [rel, v] of Object.entries(spoils)) t.spoils[pre + rel] = v;
    if (jsonStable(spoils) !== jsonStable(Object.fromEntries(Object.entries(objet(data.spoil_edits))
          .filter(([, v]) => typeof v === 'string' && v)))) aReecrire.push(key);
    adopterGains(key, data.gains_edits);
    adopterDoublons(key, data.doublons_edits);
    adopterCoeurs(key, data.coeurs_edits);
    for (const [champ, prefixe] of [['generiques','intro.'], ['generiques_fin','outro.']]){
      for (const [rel, seg] of Object.entries(objet(data[champ])))
        if (seg && typeof seg.start === 'number' && typeof seg.end === 'number' && seg.end > seg.start)
          store.set(prefixe + pre + rel, { start: seg.start, end: seg.end });
    }
  }
  for (const nom of noms) if (JSON.stringify(t[nom]) !== avant[nom]) store.set(nom, t[nom]);
  // les tables gardees en memoire ont ete lues avant
  noteCache = epNoteCache = imdbCache = epImdbCache = descCache = titreCache = null;
  favCache = null;
  edStatsEcrire();
  return aReecrire;
}
/* Le niveau sonore de chaque edit, mesure par outils/mesurer_edits.py:
   { "edits/x.mov": { "g": 0.42, ... } }. En memoire seulement: le fichier le
   garde, et le fil le prefere a la table ED_GAINS (edGainDe). */
function adopterGains(serie, t){
  if (!t || typeof t !== 'object') return;
  if (!S.gains) S.gains = {};
  for (const [court, m] of Object.entries(t)){
    const g = m && typeof m === 'object' ? m.g : m;
    if (typeof g === 'number' && g > 0 && g <= 4) S.gains[renommeDe(serie + '/' + court)] = g;
  }
}
/* Les edits qui sont le meme fichier ou le meme reencode (doublons_edits,
   trouves par outils/mesurer_edits.py): chacun connait ses jumeaux. L'ecran
   Annoter les montre; rien n'est supprime. */
function adopterDoublons(serie, groupes){
  if (!S.doublons) S.doublons = new Map();
  for (const [k, l] of [...S.doublons]) if (k.startsWith(serie + '/')) S.doublons.delete(k);
  if (!Array.isArray(groupes)) return;
  for (const g of groupes){
    if (!Array.isArray(g)) continue;
    const rels = g.filter(c => typeof c === 'string').map(c => renommeDe(serie + '/' + c));
    if (rels.length < 2) continue;
    for (const r of rels) S.doublons.set(r, rels.filter(x => x !== r));
  }
}
/* Les coups de coeur ecrits dans la fiche (par l'app, Opera ou le lien)
   rejoignent ceux du navigateur: pour chaque edit, la decision la plus recente. */
function adopterCoeurs(serie, t){
  if (!t || typeof t !== 'object') return;
  const st = edStats();
  let bouge = false;
  for (const [court, c] of Object.entries(t)){
    if (!c || typeof c !== 'object') continue;
    const rel = renommeDe(serie + '/' + court);
    if (momentDuCoeur(c) <= momentDuCoeur(st[rel])) continue;
    const s = edStatDe(rel);
    s.j = +c.j || 0;
    s.jt = +c.jt || +c.j || 0;
    bouge = true;
  }
  if (bouge) edStatsMarquer();
}

let abimeDit = false;
/* Une ecriture a la fois par fiche: deux fusions lancees ensemble partiraient
   de la meme base, et la seconde defairait la premiere. */
const ficheEcriture = new Map();
function writeSidecar(a){
  const avant = ficheEcriture.get(a.key) || Promise.resolve();
  const p = avant.then(() => ecrireFiche(a));
  ficheEcriture.set(a.key, p.catch(() => false));
  return p;
}
async function ecrireFiche(a){
  const dir = S.seriesDirs.get(a.key);
  if (!dir) return false;
  const abimee = () => {
    if (!abimeDit){
      abimeDit = true;
      toast('Le fichier ' + SIDECAR + ' de « ' + a.title + ' » est abîmé : il n\'est plus réécrit. ' +
            'Une copie saine est dans sauvegardes-auto.', 'bad');
    }
    return false;
  };
  if (sidecarsAbimes.has(a.key)) return abimee();
  try {
    // relue juste avant: le partage ou notes_imdb.py ont pu y ecrire depuis
    let disque = {}, fh = null;
    try { fh = await dir.getFileHandle(SIDECAR); } catch(e){}
    if (fh){
      try { disque = JSON.parse(await (await fh.getFile()).text()); }
      catch(e){ sidecarsAbimes.add(a.key); return abimee(); }
      if (!disque || typeof disque !== 'object' || Array.isArray(disque)){ sidecarsAbimes.add(a.key); return abimee(); }
    }
    const data = fusionnerFiche(disque, sidecarData(a), ficheBase.get(a.key) || {}, a);
    if (sidecarEmpty(data)){
      if (fh){ try { await dir.removeEntry(SIDECAR); } catch(e){} }
    } else {
      if (!fh) fh = await dir.getFileHandle(SIDECAR, { create:true });
      const w = await fh.createWritable();
      await w.write(JSON.stringify(data, null, 2));
      await w.close();
    }
    ficheBase.set(a.key, sidecarEmpty(data) ? {} : data);
    // ce que le fichier apportait de neuf rejoint la page: sinon, a la
    // prochaine ecriture, son absence ici passerait pour un retrait
    appliquerFiches([[a, data]]);
    mergeProgress(a, data.progression, data.oubli);
    return true;
  } catch(e){
    console.warn('Écriture de ' + SIDECAR + ' impossible', e);
    if (!ecritureRateeDit){
      ecritureRateeDit = true;
      toast('Impossible d\'écrire le ' + SIDECAR + ' de « ' + a.title + ' » : la modification reste dans ce navigateur', 'bad');
    }
    return false;
  }
}
let ecritureRateeDit = false;
/** Les ecritures differees encore en attente, faites tout de suite. */
async function ecrireFichesEnAttente(){
  if (S.shared || !S.canWrite) return;
  for (const [key, t] of [...sidecarT]){
    clearTimeout(t);
    sidecarT.delete(key);
    const a = S.byKey.get(key);
    if (a) await writeSidecar(a);
  }
}
/* La progression bouge toutes les 4 secondes pendant la lecture: on note la
   série concernée et on n'écrit sur le disque qu'aux moments calmes (pause,
   fin d'épisode, fermeture du lecteur), pour ne pas marteler le fichier. */
const dirtySeries = new Set();
// la relecture n'appelle jamais touched: un geste pendant qu'elle tourne compte
function touched(key){ if (key) dirtySeries.add(key); }
function flushProgress(){
  // appele aussi depuis beforeunload: un delai de 500 ms n'y survivrait pas
  for (const key of dirtySeries) saveSidecar(key, true);
  dirtySeries.clear();
}

const sidecarT = new Map();
let sidecarWarned = false;
/** Écriture différée: on regroupe les modifications rapprochées. `sansDelai`
    est pour les gestes qu'un rechargement immédiat ne doit pas défaire. */
/* Pendant la relecture, on n'ecrit rien: la serie attend la fin (avant, le
   geste etait perdu, et la relecture suivante remettait l'ancienne valeur). */
const apresRelecture = new Set();
function saveSidecar(key, sansDelai){
  if (!key) return;
  if (S.shared) return;               // l'invité n'écrit chez personne, pas même un avertissement
  if (S.loading){ apresRelecture.add(key); return; }
  if (!S.canWrite){
    if (!sidecarWarned){
      sidecarWarned = true;
      toast('Gardé dans ce navigateur seulement : le dossier n\'est pas ouvert en écriture');
    }
    return;
  }
  clearTimeout(sidecarT.get(key));
  sidecarT.delete(key);
  if (sansDelai){
    const a = S.byKey.get(key);
    if (a) writeSidecar(a);
    return;
  }
  sidecarT.set(key, setTimeout(async () => {
    sidecarT.delete(key);
    const a = S.byKey.get(key);
    if (a) await writeSidecar(a);
  }, 500));
}

/* ------------------------------------------- fichiers -> source ------ */
/* Une poignee redonne le fichier tel qu'il est maintenant (getFile est
   rapide): un File garde depuis le scan devient illisible des que le fichier
   change sur le disque (NotReadableError) — un sous-titre corrige par
   dedoublonner_sous_titres.py restait « illisible » jusqu'au rechargement. */
async function fileOf(item){
  const r = item.ref;
  if (!r) return null;
  if (r.kind === 'opfs') return hlFichier(r.nom);           // telecharge pour le hors-ligne
  if (r.kind === 'handle' && r.handle){
    try { r.file = await r.handle.getFile(); return r.file; }
    catch(e){ return r.file || null; }
  }
  if (r.file) return r.file;
  return null;
}
/** Adresse lisible par <video>/<img>, quelle que soit l'origine du fichier. */
async function srcOf(item){
  // un episode telecharge se lit depuis sa copie, meme en ligne: rien ne repasse par le tunnel
  if (item.ref && item.ref.kind === 'url' && item.rel && hlEstLa(item.rel)){
    const f = await hlFichier(hlListe().fichiers[item.rel].nom);
    if (f){ const url = URL.createObjectURL(f); return { url, revoke: () => URL.revokeObjectURL(url) }; }
  }
  if (item.ref && item.ref.kind === 'url') return { url: item.ref.url, revoke: null };
  const f = await fileOf(item);
  if (!f) return null;
  const url = URL.createObjectURL(f);
  return { url, revoke: () => URL.revokeObjectURL(url) };
}
/**
 * Page ouverte en file:// : l'adresse directe du fichier, plutôt que le blob:.
 * Les deux se lisent pareil, mais RTX Video Super Resolution ne s'accroche qu'à
 * une vraie URL — devant un blob: elle reste éteinte sans rien dire.
 * L'adresse se reconstruit comme en mode partagé: le dossier racine, puis le
 * chemin relatif de l'épisode. Renvoie null dès qu'un doute subsiste; l'appelant
 * garde alors le blob:, et le repli est de toute façon armé côté lecteur.
 */
function urlDirecte(item){
  if (location.protocol !== 'file:') return null;
  // un dossier depose ou choisi a l'ancienne n'est pas forcement a cote de la page
  if (S.mode !== 'fs') return null;
  if (!S.rootName || !item || !item.rel) return null;
  return encodeURIComponent(S.rootName) + '/' +
         item.rel.split('/').map(encodeURIComponent).join('/');
}

/* ================================================== drag and drop ==== */
async function readEntry(entry, path, out){
  if (!entry) return;
  if (entry.isFile){
    await new Promise(res => entry.file(f => {
      out.push({ path: path.concat(entry.name), size: f.size, lastModified: f.lastModified, ref: { kind:'file', file: f } });
      res();
    }, res));
  } else if (entry.isDirectory){
    if (shouldSkipDir(entry.name, path.length)) return;
    const reader = entry.createReader();
    let batch;
    do {
      batch = await new Promise(res => reader.readEntries(res, () => res([])));
      for (const e of batch) await readEntry(e, path.concat(entry.name), out);
    } while (batch.length);
  }
}
