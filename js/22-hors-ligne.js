/* 22-hors-ligne.js — regarder sans reseau: dans le train, l'avion, la ou le
 * tunnel ne passe pas.
 *
 * Sur un lien de partage (https, ou ce PC), un episode se telecharge dans le
 * stockage prive du navigateur (OPFS): la video, ses sous-titres et l'affiche
 * de la serie (la copie de 400 px). La liste vit dans localStorage (« hl »,
 * propre a cet appareil, elle ne suit pas le compte), avec les lignes d'index
 * et la fiche de la serie: sans reseau, 04-dossier.js en refait un index de
 * secours, et la page entiere marche, reduite a ce qui est telecharge.
 * En ligne aussi, un episode telecharge se lit depuis sa copie: rien ne
 * repasse par le tunnel.
 *
 * Le stockage, sa liste et la lecture d'un fichier (hlListe, hlFichier...)
 * sont dans 04-dossier.js: l'index de secours en a besoin des le demarrage.
 */
"use strict";
const HL = { enCours: new Map(), persiste: false };
const ICO_HL = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/></svg>';
const ICO_HL_OK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 20h14M7 11l3.5 3.5L17 8"/></svg>';

/** Le telechargement a un sens: un lien de partage, dans un contexte sur. */
function hlDispo(){
  // un iPhone d'avant iOS 26 a le dossier prive, mais pas d'ecriture en flux: pas de bouton plutot qu'un echec
  return !!(S.shared && S.mode === 'http' && window.isSecureContext && navigator.storage && navigator.storage.getDirectory &&
            window.FileSystemFileHandle && 'createWritable' in FileSystemFileHandle.prototype);
}
/** Un nom de fichier stable et court pour un chemin: deux hachages de 32 bits, en base 36. */
function hlNom(rel){
  let a = 0x811c9dc5, b = 0x9e3779b9;
  for (let i = 0; i < rel.length; i++){
    const c = rel.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193) >>> 0;
    b = Math.imul(b ^ c, 0x5bd1e995) >>> 0;
  }
  return a.toString(36) + b.toString(36) + '.' + (extOf(rel) || 'bin');
}
function hlEcrireListe(l){ HL_CACHE.v = null; store.set('hl', l); }
function hlEtatEpisode(rel){
  if (HL.enCours.has(rel)) return 'encours';
  return hlEstLa(rel) ? 'ok' : '';
}
function hlTaille(ep){
  const subs = typeof pistesSousTitres === 'function' ? pistesSousTitres(ep) : [];
  return (ep.size || 0) + subs.reduce((n, c) => n + (c.size || 0), 0);
}

/* --------------------------------------------------------- telecharger -- */
async function hlEcrireFichier(dossier, nom, url, signal, avance){
  const r = await fetch(url, { signal, cache: 'no-store' });
  if (!r.ok || !r.body) throw new Error('HTTP ' + r.status);
  const fh = await dossier.getFileHandle(nom, { create: true });
  const w = await fh.createWritable();
  const lecteur = r.body.getReader();
  try {
    for (;;){
      const { done, value } = await lecteur.read();
      if (done) break;
      await w.write(value);
      avance(value.byteLength);
    }
    await w.close();
  } catch(e){
    try { await w.abort(); } catch(_){}
    try { await dossier.removeEntry(nom); } catch(_){}
    throw e;
  }
  return (await fh.getFile()).size;
}
async function telechargerEpisode(ep, discret){
  if (!hlDispo() || !ep || HL.enCours.has(ep.rel) || hlEstLa(ep.rel)) return false;
  const a = S.byKey.get(ep.anime);
  const subs = (typeof pistesSousTitres === 'function' ? pistesSousTitres(ep) : []).filter(c => c.ref && c.ref.kind === 'url');
  const l0 = hlListe();
  const affiche = a && a.art && a.art.ref && a.art.ref.kind === 'url' && !(l0.fichiers[a.art.rel] || {}).fini ? a.art : null;
  const total = hlTaille(ep);
  // la place d'abord: un telechargement qui echoue a 90 % ne sert a rien
  try {
    const est = await navigator.storage.estimate();
    const libre = (est.quota || 0) - (est.usage || 0);
    if (est.quota && libre < total * 1.05 + 5e6){
      toast('Pas assez de place sur cet appareil : il faut ' + fmtSize(total) + ', il reste ' + fmtSize(Math.max(0, libre)), 'bad');
      return false;
    }
  } catch(e){}
  // demande que le navigateur ne vide pas le stockage de lui-meme
  if (!HL.persiste && navigator.storage.persist){ HL.persiste = true; navigator.storage.persist().catch(() => {}); }
  const ctrl = new AbortController(), etat = { recu: 0, total, ctrl };
  HL.enCours.set(ep.rel, etat);
  hlPeindre(ep.rel);
  let minuteur = 0;
  const avance = (n) => {
    etat.recu += n;
    if (!minuteur) minuteur = setTimeout(() => { minuteur = 0; hlPeindre(ep.rel); }, 400);
  };
  const ecrits = [];
  try {
    const dossier = await hlDossier();
    const aFaire = [{ c: ep, url: ep.ref.url, genre: 'video' }]
      .concat(subs.map(c => ({ c, url: c.ref.url, genre: 'sub' })))
      .concat(affiche ? [{ c: affiche, url: urlAffiche(affiche.ref.url, 400), genre: 'art', serie: ep.anime }] : []);
    for (const f of aFaire){
      const nom = hlNom(f.c.rel);
      let taille;
      try { taille = await hlEcrireFichier(dossier, nom, f.url, ctrl.signal, f.genre === 'art' ? () => {} : avance); }
      catch(e){
        // l'affiche manque: l'episode reste, la tuile garde son titre
        if (f.genre === 'art' && !(e && (e.name === 'AbortError' || e.name === 'QuotaExceededError'))) continue;
        throw e;
      }
      ecrits.push({ rel: f.c.rel, nom, taille, date: f.c.added || 0, genre: f.genre, serie: f.serie });
    }
    const l = hlListe();
    for (const f of ecrits)
      l.fichiers[f.rel] = { nom: f.nom, taille: f.taille, date: f.date, fini: true, genre: f.genre, ep: f.genre === 'art' ? null : ep.rel, serie: ep.anime };
    l.episodes[ep.rel] = { at: Date.now(), serie: ep.anime, taille: ecrits.reduce((n, f) => n + f.taille, 0) };
    if (S.fichesIndex && S.fichesIndex[ep.anime]) l.fiches[ep.anime] = S.fichesIndex[ep.anime];
    hlEcrireListe(l);
    if (!discret) toast('Téléchargé : ' + (a ? a.title + ' · ' : '') + (typeof nomCourtEpisode === 'function' ? nomCourtEpisode(ep) : ep.name) + '. Il se lit sans réseau.', 'ok');
    return true;
  } catch(e){
    const dossier = await hlDossier().catch(() => null);
    if (dossier) for (const f of ecrits) if (f.genre !== 'art') { try { await dossier.removeEntry(f.nom); } catch(_){} }
    if (!(e && e.name === 'AbortError')){
      console.warn('Telechargement :', ep.rel, e);
      toast(e && e.name === 'QuotaExceededError' ? 'Plus de place sur cet appareil : téléchargement arrêté'
                                                 : 'Téléchargement interrompu : le partage ne répond plus', 'bad');
    }
    return false;
  } finally {
    clearTimeout(minuteur);
    HL.enCours.delete(ep.rel);
    hlPeindre(ep.rel);
  }
}
function annulerTelechargement(rel){
  const e = HL.enCours.get(rel);
  if (e) e.ctrl.abort();
}
async function supprimerTelechargement(rel, discret){
  const l = hlListe();
  const dossier = await hlDossier().catch(() => null);
  const serie = (l.episodes[rel] || {}).serie;
  for (const [r, f] of Object.entries(l.fichiers)){
    if (f.ep !== rel) continue;
    if (dossier) { try { await dossier.removeEntry(f.nom); } catch(_){} }
    delete l.fichiers[r];
  }
  delete l.episodes[rel];
  // l'affiche et la fiche partent avec le dernier episode de la serie
  if (serie && !Object.values(l.episodes).some(e => e.serie === serie)){
    for (const [r, f] of Object.entries(l.fichiers)) if (f.serie === serie){
      if (dossier) { try { await dossier.removeEntry(f.nom); } catch(_){} }
      delete l.fichiers[r];
    }
    delete l.fiches[serie];
  }
  hlEcrireListe(l);
  hlPeindre(rel);
  if (!discret) toast('Téléchargement supprimé');
}
async function toutSupprimerHorsLigne(){
  const l = hlListe();
  for (const rel of Object.keys(l.episodes)) await supprimerTelechargement(rel, true);
  try { const racine = await navigator.storage.getDirectory(); await racine.removeEntry(HL_DOSSIER, { recursive: true }); } catch(e){}
  hlEcrireListe({ fichiers: {}, episodes: {}, fiches: {} });
  toast('Téléchargements supprimés de cet appareil');
  if (typeof render === 'function') render();
}
/* ------------------------------------------------ le fichier MP4 ------ */
/* « Télécharger l'épisode » (le menu d'un episode: clic droit, appui long):
   un vrai fichier pour l'appareil, a garder ou a passer a quelqu'un. Un MP4
   avec ses sous-titres ranges dedans comme des pistes qu'on allume ou non,
   pas incrustes dans l'image, et la VF quand elle vit a cote. Le partage
   l'assemble sans reencoder (outils/partager.py), la page suit l'avancee,
   puis un geste l'enregistre: Fichiers sur iPhone, Téléchargements ailleurs.
   Le hors-ligne au-dessus, lui, garde l'episode dans la page. */
const FICHIERS = new Map();              // rel -> { pct, etat }
function fichierDispo(ep){
  return !!(S.mode === 'http' && !S.horsLigne && ep && ep.ref && ep.ref.kind === 'url');
}
/** La piste allumee dans le lecteur pour cette serie: elle le sera dans le fichier. */
function sousTitreAllume(subs, ep){
  const retenue = typeof sousTitresRetenus === 'function' ? sousTitresRetenus(ep) : null;
  if (retenue === '') return null;                       // « Aucun »
  if (retenue !== null){ const c = subs.find(c => c.lang === retenue); if (c) return c; }
  // rien de retenu: le francais complet (le plus lourd), comme le lecteur
  return subs.filter(c => String(c.lang).slice(0, 2) === 'fr').sort((x, y) => (y.size || 0) - (x.size || 0))[0] || null;
}
function nomDuFichier(ep){
  const a = S.byKey.get(ep.anime);
  const court = (typeof nomCourtEpisode === 'function' ? nomCourtEpisode(ep) : (ep.ep != null ? 'Ép. ' + ep.ep : ep.name)).replace(/ · /g, ' - ');
  const t = typeof titreEpisode === 'function' ? titreEpisode(ep) : ep.title;
  return [a ? a.title : '', court, t && !/^Épisode\s/.test(t) && !court.endsWith(t) ? t : ''].filter(Boolean).join(' - ');
}
function libelleFichier(ep){
  const f = FICHIERS.get(ep.rel);
  if (f) return f.etat === 'pret' ? 'prêt' : f.pct + ' %';
  return ep.size ? fmtSize(ep.size) : '';
}
function enregistrerFichier(url, nom){
  const l = document.createElement('a');
  l.href = url; l.download = nom; l.rel = 'noopener';
  document.body.appendChild(l); l.click(); l.remove();
}
/** La preparation qui avance: dans le toast, sans couvrir un autre message. */
function toastFichier(msg){
  const el = $('#toast');
  if (el.classList.contains('on') && el.textContent !== toastFichier.dernier) return;   // un autre message est a l'ecran
  toast(msg);
  toastFichier.dernier = msg;
}
async function telechargerFichier(ep){
  if (FICHIERS.has(ep.rel) && FICHIERS.get(ep.rel).etat !== 'pret') return toast('Cet épisode est déjà en préparation');
  const subs = (typeof pistesSousTitres === 'function' ? pistesSousTitres(ep) : []).filter(c => c.ref && c.ref.kind === 'url');
  const auds = (ep.auds || []).filter(c => c.ref && c.ref.kind === 'url');
  const allume = sousTitreAllume(subs, ep);
  const nom = nomDuFichier(ep);
  // les adresses de l'index sont relatives (videos/...): le partage veut le chemin entier
  const chemin = (c) => new URL(c.ref.url, location.href).pathname;
  const suivi = { pct: 0, etat: 'attente' };
  FICHIERS.set(ep.rel, suivi);
  const fin = (msg, kind) => { FICHIERS.delete(ep.rel); if (msg) toast(msg, kind); };
  let r;
  try {
    const rep = await fetch('/__telecharger', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ v: chemin(ep), s: subs.map(chemin), a: auds.map(chemin), d: allume ? chemin(allume) : null, nom }) });
    r = await rep.json().catch(() => ({}));
    if (!rep.ok || !r.ok) return fin(r.erreur || 'Le partage n’a pas pu préparer le fichier', 'bad');
  } catch(e){ return fin('Le partage ne répond pas', 'bad'); }
  if (r.etat !== 'pret') toastFichier('Préparation du fichier… tu peux continuer, Netflox te prévient');
  // l'avancee, toutes les secondes et demie, jusqu'au fichier fini
  let rates = 0;
  while (r.etat === 'attente' || r.etat === 'prepare'){
    await new Promise(ok => setTimeout(ok, 1500));
    try {
      const rep = await fetch('/__telecharger?id=' + encodeURIComponent(r.id), { cache: 'no-store' });
      const n = await rep.json();
      if (!rep.ok) throw new Error('HTTP ' + rep.status);
      r = n; rates = 0;
    } catch(e){
      if (++rates >= 8) return fin('Le partage ne répond plus : redemande le fichier depuis le menu', 'bad');
      continue;
    }
    suivi.pct = r.pct || 0; suivi.etat = r.etat;
    if (r.etat === 'prepare') toastFichier('Préparation du fichier… ' + suivi.pct + ' %');
  }
  if (r.etat !== 'pret') return fin(r.erreur || 'Le fichier a expiré : redemande-le depuis le menu', 'bad');
  suivi.etat = 'pret';
  setTimeout(() => { if (FICHIERS.get(ep.rel) === suivi) FICHIERS.delete(ep.rel); }, 3 * 3600e3);
  // un geste pour l'enregistrer: Safari et Chrome sur telephone ne lancent pas
  // un telechargement qui ne vient pas d'un doigt
  toastAction('Fichier prêt · ' + fmtSize(r.taille || 0), 'Enregistrer', () => enregistrerFichier(r.url, r.nom), 120000);
}

/* ---------------------------------------------------------------- vues -- */
function boutonHorsLigneHTML(ep){
  if (!hlDispo() || !ep.ref || (ep.ref.kind !== 'url' && ep.ref.kind !== 'opfs')) return '';
  const etat = hlEtatEpisode(ep.rel);
  if (etat === 'encours'){
    const e = HL.enCours.get(ep.rel), pct = e.total ? Math.min(99, Math.floor(100 * e.recu / e.total)) : 0;
    return '<button class="btn btn-ghost hl-btn encours" data-hl-annuler="' + esc(ep.rel) + '" style="--hl:' + pct + '%" title="Annuler le téléchargement">' +
      '<span class="hl-jauge" aria-hidden="true"></span>Téléchargement… ' + pct + ' %</button>';
  }
  if (etat === 'ok') return '<button class="btn btn-ghost hl-btn ok" data-hl-suppr="' + esc(ep.rel) + '" title="Lisible sans réseau. Cliquer supprime la copie de cet appareil.">' +
    ICO_HL_OK + 'Téléchargé</button>';
  if (S.horsLigne) return '';
  return '<button class="btn btn-ghost hl-btn" data-hl="' + esc(ep.rel) + '" title="Pour le regarder sans réseau">' + ICO_HL +
    'Télécharger · ' + fmtSize(hlTaille(ep)) + '</button>';
}
/** Repeint les boutons d'un episode la ou ils sont (page d'episode, fiche). */
function hlPeindre(rel){
  const ep = findEp(rel);
  for (const b of $$('[data-hl],[data-hl-annuler],[data-hl-suppr]')){
    const r = b.dataset.hl || b.dataset.hlAnnuler || b.dataset.hlSuppr;
    if (r === rel && ep){ const h = boutonHorsLigneHTML(ep); if (h) b.outerHTML = h; else b.remove(); }
  }
  for (const c of $$('[data-hl-chip="' + CSS.escape(rel) + '"]')) c.hidden = !hlEstLa(rel);
}
/** La rangee « Telecharges » de l'accueil. */
function rangeeHorsLigne(){
  const l = hlListe();
  const eps = Object.entries(l.episodes).sort((x, y) => (y[1].at || 0) - (x[1].at || 0))
    .map(([rel]) => findEp(rel)).filter(Boolean);
  if (!eps.length) return null;
  const poids = Object.values(l.episodes).reduce((n, e) => n + (e.taille || 0), 0);
  return { title: 'Téléchargés', sub: fmtCount(eps.length, 'épisode', 'épisodes') + ' · ' + fmtSize(poids) + ', lisibles sans réseau', items: eps };
}
function bandeauHorsLigneHTML(){
  if (!S.horsLigne) return '';
  return '<div class="hl-bandeau" role="status"><b>Hors ligne</b><span>Le partage ne répond pas : voici tes téléchargements, ils se lisent sans réseau.</span>' +
    '<button type="button" class="btn btn-ghost" data-hl-recharger>Réessayer</button></div>';
}
function ligneReglagesHorsLigne(){
  const l = hlListe(), n = Object.keys(l.episodes).length;
  if (!n) return '';
  const poids = Object.values(l.episodes).reduce((s, e) => s + (e.taille || 0), 0);
  return '<button type="button" class="rg-ligne rg-admin" data-hl-tout><span><b>Téléchargements : ' + fmtSize(poids) + '</b>' +
    '<small>' + fmtCount(n, 'épisode gardé', 'épisodes gardés') + ' sur cet appareil pour le hors-ligne. Cliquer les supprime tous.</small></span>' +
    '<span class="rg-fleche" aria-hidden="true">×</span></button>';
}

document.addEventListener('click', (ev) => {
  const t = ev.target.closest('[data-hl],[data-hl-annuler],[data-hl-suppr],[data-hl-recharger],[data-hl-tout]');
  if (!t) return;
  ev.preventDefault(); ev.stopPropagation();
  if (t.dataset.hl){ const ep = findEp(t.dataset.hl); if (ep) telechargerEpisode(ep); }
  else if (t.dataset.hlAnnuler) annulerTelechargement(t.dataset.hlAnnuler);
  else if (t.dataset.hlSuppr){
    // deux temps: le premier clic demande, le second supprime
    if (!t.classList.contains('arme')){
      t.classList.add('arme'); t.lastChild.textContent = 'Supprimer la copie ?';
      setTimeout(() => { if (t.isConnected) hlPeindre(t.dataset.hlSuppr); }, 4000);
      return;
    }
    supprimerTelechargement(t.dataset.hlSuppr);
  }
  else if ('hlRecharger' in t.dataset) location.reload();
  else if ('hlTout' in t.dataset){
    if (!t.classList.contains('arme')){
      t.classList.add('arme'); t.querySelector('b').textContent = 'Tout supprimer ? Clique encore';
      return;
    }
    toutSupprimerHorsLigne().then(() => { if (typeof remplirReglages === 'function') remplirReglages(); });
  }
}, true);
// le reseau revient pendant qu'on est hors ligne: on le propose
addEventListener('online', () => { if (S.horsLigne) toast('Le réseau est revenu : « Réessayer » recharge la bibliothèque'); });
