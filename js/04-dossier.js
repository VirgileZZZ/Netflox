/* 04-dossier.js
 *
 * Choisir le dossier de la bibliotheque, et le retrouver d'une fois sur l'autre.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ================================================== choix du dossier == */
function fsaAvailable(){
  try { return typeof window.showDirectoryPicker === 'function'; } catch(e){ return false; }
}
/* Une seule connexion pour la page: les vignettes y passent des centaines
   de fois. Elle se rouvre si le navigateur la ferme (autre onglet qui
   change la base, erreur). */
const idb = {
  _p: null,
  open(){
    if (idb._p) return idb._p;
    idb._p = new Promise((res, rej) => {
      let r;
      try { r = indexedDB.open('ad2', 1); } catch(e){ return rej(e); }
      r.onupgradeneeded = () => { try { r.result.createObjectStore('kv'); } catch(e){} };
      r.onsuccess = () => {
        const db = r.result;
        db.onversionchange = () => { db.close(); idb._p = null; };
        db.onclose = () => { idb._p = null; };
        res(db);
      };
      r.onerror   = () => rej(r.error);
    });
    idb._p.catch(() => { idb._p = null; });
    return idb._p;
  },
  async del(k){
    const db = await idb.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('kv','readwrite');
      tx.objectStore('kv').delete(k);
      tx.oncomplete = res; tx.onerror = () => rej(tx.error);
    });
  },
  async set(k, v){
    const db = await idb.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('kv','readwrite');
      tx.objectStore('kv').put(v, k);
      tx.oncomplete = res; tx.onerror = () => rej(tx.error);
    });
  },
  async get(k){
    const db = await idb.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('kv','readonly');
      const rq = tx.objectStore('kv').get(k);
      rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error);
    });
  }
};

/* ------------------------------------------------------------------- */
/* Détection automatique : si la page est servie (http), on peut lire    */
/* l'index des dossiers voisins et tout charger sans rien demander.      */
/* En file://, le navigateur interdit la lecture d'un dossier sans       */
/* autorisation explicite : on retombe alors sur le dossier mémorisé.    */
/* ------------------------------------------------------------------- */
async function listDir(url){
  let res;
  try { res = await fetch(url, { cache:'no-store' }); } catch(e){ return null; }
  if (!res || !res.ok) return null;
  if (!/html/i.test(res.headers.get('content-type') || '')) return null;
  let doc;
  try { doc = new DOMParser().parseFromString(await res.text(), 'text/html'); } catch(e){ return null; }
  const out = [];
  for (const a of doc.querySelectorAll('a[href]')){
    const href = a.getAttribute('href');
    if (!href || /^[a-z]+:/i.test(href)) continue;              // liens absolus / externes
    if (href.startsWith('?') || href.startsWith('#')) continue; // tri des listings Apache
    if (href.startsWith('/') || href.startsWith('..')) continue;// remontée d'arborescence
    out.push(href);
  }
  return out;
}
// Les scans se comptent par milliers de pages: une collection complete depasse
// largement le nombre de videos, la limite doit suivre.
const CRAWL_BUDGET = 60000;
async function crawlHttp(base, budget){
  const files = [], seen = new Set();
  async function rec(url, parts, depth){
    if (depth > 6 || files.length >= budget) return;
    const links = await listDir(url);
    if (!links) return;
    for (const href of links){
      if (files.length >= budget) return;
      const full = url + href;
      if (seen.has(full)) continue;
      seen.add(full);
      let name;
      try { name = decodeURIComponent(href.replace(/\/+$/,'')); } catch(e){ name = href.replace(/\/+$/,''); }
      if (!name || name === '.') continue;
      if (href.endsWith('/')){
        if (shouldSkipDir(name, depth)) continue;
        await rec(full, parts.concat(name), depth + 1);
      } else if (fichierUtile(parts.concat(name))){
        files.push({ path: parts.concat(name), size: 0, lastModified: 0, ref: { kind:'url', url: full } });
      }
    }
  }
  await rec(base, [], 0);
  return files;
}
async function fillMeta(files){
  // les images (pages de scans par milliers) ne sont pas ouvertes, comme au scan local
  files = files.filter(f => kindOf(f.path[f.path.length - 1]) !== 'image');
  let i = 0;
  const worker = async () => {
    while (i < files.length){
      const f = files[i++];
      try {
        const r = await fetch(f.ref.url, { method:'HEAD', cache:'no-store' });
        const len = r.headers.get('content-length');
        if (len) f.size = parseInt(len, 10) || 0;
        const lm = r.headers.get('last-modified');
        if (lm) f.lastModified = Date.parse(lm) || 0;
      } catch(e){}
      if ((i & 15) === 0) bar(50 + 44 * i / files.length);
    }
  };
  await Promise.all(Array.from({ length: 8 }, worker));
}
/* Sur un dossier partagé, explorer 26 000 fichiers à coups de requêtes prend
   des minutes. Le script de partage dépose un index tout prêt à la racine: on
   le lit d'un trait quand il est là, et on explore comme avant sinon. */
const MANIFEST = 'bibliotheque-index.json';

/* ----------------------------------------------- hors ligne: le socle --
   Ce que 22-hors-ligne.js a telecharge dans le stockage prive du navigateur
   (OPFS), et la liste qui le decrit (« hl » dans localStorage, propre a cet
   appareil): { fichiers: {rel: {nom, taille, date, fini, genre, ep, serie}},
   episodes: {rel: {at, serie, taille}}, fiches: {serie: fiche de l'index} }.
   Ici parce que l'index de secours se construit des le demarrage. */
const HL_DOSSIER = 'netflox-hors-ligne';
const HL_CACHE = { v: null };
function hlListe(){
  if (HL_CACHE.v) return HL_CACHE.v;
  const v = store.get('hl', null);
  const l = v && typeof v === 'object' && v.fichiers && typeof v.fichiers === 'object' ? v : { fichiers: {}, episodes: {}, fiches: {} };
  l.episodes = l.episodes && typeof l.episodes === 'object' ? l.episodes : {};
  l.fiches = l.fiches && typeof l.fiches === 'object' ? l.fiches : {};
  return (HL_CACHE.v = l);
}
function hlEstLa(rel){ const f = hlListe().fichiers[rel]; return !!(f && f.fini && hlListe().episodes[rel]); }
function hlDossier(){
  return navigator.storage.getDirectory().then(r => r.getDirectoryHandle(HL_DOSSIER, { create: true }));
}
/** Le fichier telecharge, ou null s'il a disparu (stockage vide par le navigateur). */
async function hlFichier(nom){
  try { return await (await (await hlDossier()).getFileHandle(nom)).getFile(); }
  catch(e){ return null; }
}
/** Sans reseau: un index fait des seuls telechargements. null s'il n'y en a pas. */
function manifesteHorsLigne(){
  if (!window.isSecureContext || !navigator.storage || !navigator.storage.getDirectory) return null;
  const l = hlListe(), files = [];
  for (const [rel, f] of Object.entries(l.fichiers)){
    if (!f || !f.fini || typeof f.nom !== 'string') continue;
    const parts = rel.split('/').filter(Boolean);
    if (!parts.length || !fichierUtile(parts)) continue;
    files.push({ path: parts, size: f.taille || 0, lastModified: f.date || 0, ref: { kind: 'opfs', nom: f.nom } });
  }
  if (!files.some(f => kindOf(f.path[f.path.length - 1]) === 'video')) return null;
  S.horsLigne = true;
  return { base: 'videos/', files, fiches: l.fiches, partage: true };
}

async function loadManifest(){
  let res;
  // no-cache, pas no-store: le navigateur garde l'index et demande au serveur
  // s'il a change — un « non » de quelques octets plutot qu'un Mo par le tunnel
  try { res = await fetch(MANIFEST, { cache:'no-cache' }); } catch(e){ return manifesteHorsLigne(); }
  // un partage protege par un code: l'accueil le demandera
  if (res && res.status === 401){ S.codeDemande = true; return null; }
  // le tunnel coupe repond 502/530: comme sans reseau, les telechargements
  if (!res || !res.ok) return res && res.status >= 500 ? manifesteHorsLigne() : null;
  let data;
  try { data = await res.json(); } catch(e){ return null; }
  if (!data || !Array.isArray(data.files)) return null;
  const base = typeof data.base === 'string' && data.base ? data.base : 'videos/';
  const files = [];
  // un chapitre de scans numerote 1..N arrive en une ligne [dossier, ext, N]
  const rows = data.files.slice();
  for (const s of Array.isArray(data.suites) ? data.suites : []){
    if (!Array.isArray(s) || typeof s[0] !== 'string' || typeof s[1] !== 'string') continue;
    const n = Math.min(+s[2] || 0, 5000);
    for (let i = 1; i <= n; i++) rows.push([s[0] + '/' + i + '.' + s[1], 0, 0]);
  }
  for (const row of rows){
    if (!Array.isArray(row) || typeof row[0] !== 'string') continue;
    const parts = row[0].split('/').filter(Boolean);
    if (!parts.length || !fichierUtile(parts)) continue;
    files.push({
      path: parts,
      size: +row[1] || 0,
      lastModified: +row[2] || 0,
      ref: { kind:'url', url: base + parts.map(encodeURIComponent).join('/') }
    });
  }
  const fiches = (data.fiches && typeof data.fiches === 'object') ? data.fiches : null;
  // un index valide mais vide n'est pas un index absent: le message n'est pas le meme
  if (!files.length){ S.indexVide = true; return null; }
  return { base, files, fiches, partage: !!data.partage };
}

async function autoDetect(){
  if (location.protocol === 'file:') return false;
  bar(10);
  const man = await loadManifest();
  if (man){
    bar(60);
    S.mode = 'http';
    S.rootName = man.base.replace(/\/$/,'') || 'ici';
    S.pendingFiles = man.files;
    S.fichesIndex = man.fiches || null;          // la fiche d'une serie part avec ses telechargements
    if (man.partage) adopterFiches(man.fiches);
    await scan();
    return S.animes.length > 0;
  }
  for (const dir of AUTO_DIRS){
    const files = await crawlHttp(dir, CRAWL_BUDGET);
    if (!files.some(f => kindOf(f.path[f.path.length-1]) === 'video')) continue;
    bar(50);
    await fillMeta(files);
    S.mode = 'http';
    S.rootName = dir === './' ? (location.pathname.split('/').filter(Boolean).slice(-1)[0] || 'ici') : dir.replace(/\/$/,'');
    S.pendingFiles = files;
    await scan();
    return S.animes.length > 0;
  }
  bar(0);
  return false;
}

async function pickFolder(){
  if (fsaAvailable()){
    try {
      // lecture-ecriture: permet d'ecrire les reperes de generique dans les dossiers
      const handle = await window.showDirectoryPicker({ id:'anime-lib', mode:'readwrite' });
      S.dirHandle = handle; S.mode = 'fs'; S.rootName = handle.name;
      try { await idb.set('dir', handle); } catch(e){}
      await scan();
      return;
    } catch(e){
      if (e && e.name === 'AbortError') return;
      // un double clic: une fenetre de choix est deja ouverte, pas la peine d'en ouvrir une autre
      if (e && e.name === 'NotAllowedError') return;
      console.warn('showDirectoryPicker indisponible, bascule sur le sélecteur classique', e);
    }
  }
  $('#dirInput').click();
}

async function restoreFolder(){
  if (!fsaAvailable()) return false;
  let handle = null;
  try { handle = await idb.get('dir'); } catch(e){ return false; }
  if (!handle) return false;
  try {
    const perm = await handle.queryPermission({ mode:'readwrite' });
    if (perm !== 'granted') { showResume(handle); return true; }
    S.dirHandle = handle; S.mode = 'fs'; S.rootName = handle.name;
    await scan();
    if (S.dernierScan === 'introuvable'){
      // la poignee ne mene plus nulle part: on l'oublie, et l'accueil explique quoi faire
      try { await idb.del('dir'); } catch(e){}
      S.dossierPerdu = handle.name;
      return false;
    }
    return S.dernierScan === 'ok';
  } catch(e){ return false; }
}

/* « Rouvrir » passe devant, mais « Ouvrir mon dossier » reste dessous: si
   l'autorisation est refusee, ou si c'est un autre dossier qu'on veut, il
   reste un chemin — la barre du haut n'est pas encore la. */
function showResume(handle){
  const box = $('#drop');
  if (!$('#btnResume')){
    const zone = document.createElement('div');
    zone.className = 'reprise';
    zone.innerHTML = '<button class="btn btn-primary" id="btnResume">Rouvrir « ' + esc(handle.name) + ' »</button>'
                   + '<div class="wnote">Le navigateur redemande l\'autorisation à chaque session.</div>';
    box.insertBefore(zone, box.firstChild);
    const pick = $('#btnPick');
    if (pick){
      pick.classList.remove('btn-primary'); pick.classList.add('btn-ghost');
      pick.lastChild.textContent = ' Choisir un autre dossier';
    }
  }
  const pied = $('#wLast');
  if (pied) pied.textContent = 'Dernier dossier : ' + handle.name;
  $('#btnResume').addEventListener('click', async () => {
    try {
      const p = await handle.requestPermission({ mode:'readwrite' });
      if (p !== 'granted') return toast('Autorisation refusée', 'bad');
      S.dirHandle = handle; S.mode = 'fs'; S.rootName = handle.name;
      await scan();
    } catch(e){ toast('Impossible de rouvrir le dossier', 'bad'); }
  });
}
