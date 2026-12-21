/* 05-scan.js
 *
 * Parcourir le dossier et en tirer la bibliotheque.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ==================================================== scan du dossier = */
async function* walkFS(dir, path){
  for await (const entry of dir.values()){
    if (entry.kind === 'directory'){
      if (shouldSkipDir(entry.name, path.length)) continue;
      const sub = path.concat(entry.name);
      // un dossier au premier niveau utile = une serie: on garde son handle
      if (stripRoot(sub).length === 1) S.seriesDirs.set(entry.name, entry);
      yield* walkFS(entry, sub);
    } else {
      yield { handle: entry, path: path.concat(entry.name) };
    }
  }
}

let scanning = false, rescanDemande = false;
/* Ce que le dernier scan a donne: 'ok', 'vide', 'introuvable' (dossier
   deplace ou renomme) ou 'erreur'. Le demarrage s'en sert pour son message. */
S.dernierScan = null;
async function scan(){
  // un scan deja en route: on en refera un a la fin, avec le dossier choisi
  // entre-temps (avant, ce choix etait ignore sans un mot)
  if (scanning){ rescanDemande = true; return; }
  scanning = true;
  $('#btnRefresh').classList.add('spin');
  bar(12);
  try {
    let files = [];
    if (S.mode === 'fs'){
      S.seriesDirs = new Map();
      const found = [];
      for await (const it of walkFS(S.dirHandle, [])) found.push(it);
      bar(45);
      let done = 0;
      for (const it of found){
        const kind = kindOf(it.path[it.path.length-1]);
        if (!kind && !fichierUtile(it.path)) { done++; continue; }
        // les pages de scans se comptent par milliers: on n'ouvre que ce dont
        // on a besoin (taille des videos et documents), le reste attendra
        let f = null;
        if (kind !== 'image'){ try { f = await it.handle.getFile(); } catch(e){} }
        files.push({
          path: it.path, size: f ? f.size : 0,
          lastModified: f ? f.lastModified : 0,
          ref: { kind:'handle', handle: it.handle, file: f }
        });
        if ((++done & 31) === 0) bar(45 + 45 * done / found.length);
      }
    } else {
      files = S.pendingFiles || [];   // 'input' (sélecteur / glisser-déposer) et 'http' (auto)
    }
    bar(94);
    if (S.racineScannee !== undefined && S.racineScannee !== S.rootName) oublierImages();
    S.racineScannee = S.rootName;
    const animes = buildLibrary(files);
    S.animes = animes;
    S.byKey  = new Map(animes.map(a => [a.key, a]));
    S.epParRel = new Map();
    for (const a of animes) for (const e of a.episodes) S.epParRel.set(e.rel, e);
    store.set('root', S.rootName);
    S.canWrite = await checkWrite();
    await readSidecars();
    S.dernierScan = animes.length ? 'ok' : 'vide';
    afterScan();
  } catch(e){
    console.error(e);
    if (e && e.name === 'NotFoundError'){
      S.dernierScan = 'introuvable';
      toast('Le dossier « ' + S.rootName + ' » est introuvable : il a peut-être été déplacé ou renommé. ' +
            'Choisis-le de nouveau.', 'bad');
    } else {
      S.dernierScan = 'erreur';
      toast('Erreur pendant le scan : ' + e.message, 'bad');
    }
  } finally {
    scanning = false;
    $('#btnRefresh').classList.remove('spin');
    bar(100); setTimeout(() => bar(0), 400);
    // la liste complete de l'index n'a plus a rester en memoire (en http, on la
    // redemande au serveur; un dossier depose, lui, n'a qu'elle)
    if (S.mode === 'http') S.pendingFiles = null;
    if (rescanDemande){ rescanDemande = false; setTimeout(scan, 0); }
  }
}
function bar(pct){
  const el = $('#scanbar');
  el.style.opacity = pct > 0 && pct < 100 ? '1' : '0';
  el.style.width = pct + '%';
  // aux lecteurs d'ecran, par paliers de 10 %: chaque pas annonce sinon
  const palier = Math.round(pct / 10) * 10;
  if (el.getAttribute('aria-valuenow') !== String(palier)) el.setAttribute('aria-valuenow', palier);
}

let firstScan = true;
/* Un episode reste « Nouveau » une semaine apres son arrivee. La date
   d'arrivee de chaque episode est gardee d'un lancement a l'autre: avant,
   seul ce qui apparaissait pendant que la page etait ouverte etait marque,
   et la liste entiere etait reecrite a chaque scan. */
const NOUVEAU_PENDANT = 7 * 86400e3;
function datesDArrivee(){
  const brut = store.get('seen', null);
  if (Array.isArray(brut)){                       // l'ancienne liste: deja connus, sans date
    const o = {};
    for (const r of brut) if (typeof r === 'string') o[r] = 0;
    return o;
  }
  return (brut && typeof brut === 'object') ? brut : null;
}
function afterScan(){
  if (!S.animes.length){
    // plus rien: l'ancien ecran ne doit pas rester, ses tuiles ne menent nulle part
    $('#topbar').hidden = true;
    $('#welcome').hidden = false;
    toast('Aucune vidéo trouvée dans « ' + S.rootName + ' »', 'bad');
    // le toast s'en va; le mode d'emploi, lui, reste sous le bouton
    const note = $('#fsNote');
    if (note && S.mode !== 'http') note.innerHTML =
      '<b>Aucune vidéo dans « ' + esc(S.rootName) + ' ».</b> Netflox attend un dossier par série : ' +
      '<code>videos/Nom de la série/Saison 1/épisode.mp4</code>.<br>Choisis le dossier <code>videos</code> lui-même, pas celui qui le contient.';
    return;
  }
  appliquerTitres();
  $('#welcome').hidden = true;
  $('#topbar').hidden = false;
  $('#tipFolder').textContent = S.rootName ? 'Dossier : ' + S.rootName : 'Changer de dossier';
  const connus = datesDArrivee();
  const premiereFois = !connus;
  const arrivees = connus || {};
  const maintenant = Date.now();
  const presents = new Set();
  let change = premiereFois || Array.isArray(store.get('seen', null)), neufs = 0;
  for (const a of S.animes) for (const e of a.episodes){
    presents.add(e.rel);
    if (!(e.rel in arrivees)){
      arrivees[e.rel] = premiereFois ? 0 : maintenant;   // la toute premiere fois, rien n'est nouveau
      change = true;
      if (!premiereFois) neufs++;
    }
  }
  for (const r of Object.keys(arrivees)) if (!presents.has(r)){ delete arrivees[r]; change = true; }
  if (change) store.set('seen', arrivees);
  S.freshSet = new Set(Object.keys(arrivees).filter(r => arrivees[r] > maintenant - NOUVEAU_PENDANT));
  if (!firstScan && neufs) toast(fmtCount(neufs, 'nouvel épisode détecté', 'nouveaux épisodes détectés'), 'ok');
  firstScan = false;
  render();
  purgerVignettes();
}
