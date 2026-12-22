/* 21-bilan.js — « Ton année »: ce que tu as regarde dans l'annee, en heures,
 * en series et mois par mois, et une image a partager.
 *
 * Deux sources. Depuis cette version, un journal compte les secondes vraiment
 * jouees (lecture continue, a la vitesse choisie): une cle par mois et par
 * appareil, « bilan.2026-12.<appareil> » = { j: {jour: s}, s: {serie: s},
 * n: {episode: seances}, d: premiere ecriture, at }. Un seul appareil ecrit
 * chaque cle: la fusion du compte (la plus recente gagne) ne perd rien, et les
 * appareils s'additionnent. Avant le journal, une estimation tiree des
 * positions (pg.): un episode vu compte sa duree, un episode commence sa
 * position. La page dit laquelle des deux elle montre.
 */
"use strict";
const BILAN_PREFIXE = 'bilan.';
const BILAN_CLE = /^bilan\.(\d{4})-(\d{2})\.([a-z0-9]{6,12})$/;
const BILAN_SEANCE = 60;                 // une seance compte apres une minute jouee
const MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const MOIS_LONGS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

/* L'identifiant de ce navigateur: il ne suit pas le compte (sinon deux
   appareils ecriraient la meme cle). */
function appareilId(){
  let id = store.get('appareil', '');
  if (!/^[a-z0-9]{6,12}$/.test(id)){
    id = (Math.random().toString(36).slice(2) + '00000000').slice(0, 8);
    store.set('appareil', id);
  }
  return id;
}

/* ---------------------------------------------------------- journal ---- */
const BILAN = { ep: null, dernier: null, seance: 0, compte: false, tampon: null };
const deux = (n) => String(n).padStart(2, '0');

/** Un nouvel episode, ou le meme relance: une nouvelle seance. */
function bilanNouvelleSeance(){ bilanEcrire(); BILAN.ep = null; }
/** Appele a chaque timeupdate du lecteur. */
function bilanReleve(){
  const ep = S.current;
  if (!ep) return;
  const t = V.currentTime, vitesse = V.playbackRate || 1;
  if (BILAN.ep !== ep.rel){
    BILAN.ep = ep.rel; BILAN.dernier = t; BILAN.seance = 0; BILAN.compte = false;
    return;
  }
  // un saut (barre, touches, generique passe) n'est pas du temps regarde
  if (!V.paused && BILAN.dernier != null){
    const pas = t - BILAN.dernier;
    if (pas > 0 && pas < 1.5 * vitesse + 0.5) bilanAjouter(ep, pas / vitesse);
  }
  BILAN.dernier = t;
}
function bilanAjouter(ep, s){
  const now = new Date(), mois = now.getFullYear() + '-' + deux(now.getMonth() + 1), jour = deux(now.getDate());
  if (BILAN.tampon && BILAN.tampon.mois !== mois) bilanEcrire();
  const tp = BILAN.tampon || (BILAN.tampon = { mois, j: {}, s: {}, n: {} });
  tp.j[jour] = (tp.j[jour] || 0) + s;
  tp.s[ep.anime] = (tp.s[ep.anime] || 0) + s;
  BILAN.seance += s;
  if (!BILAN.compte && BILAN.seance >= BILAN_SEANCE){ BILAN.compte = true; tp.n[ep.rel] = (tp.n[ep.rel] || 0) + 1; }
}
/** Pose le tampon dans la cle du mois (appele avec la progression, toutes les 4 s). */
function bilanEcrire(){
  const tp = BILAN.tampon;
  if (!tp) return;
  BILAN.tampon = null;
  const k = BILAN_PREFIXE + tp.mois + '.' + appareilId();
  const v = store.get(k, null);
  const o = v && typeof v === 'object' ? v : {};
  for (const champ of ['j', 's', 'n']){
    const d = o[champ] && typeof o[champ] === 'object' ? o[champ] : (o[champ] = {});
    for (const [c, x] of Object.entries(tp[champ])) d[c] = Math.round(((+d[c] || 0) + x) * 10) / 10;
  }
  if (!o.d) o.d = Date.now();
  o.at = Date.now();
  store.set(k, o);
}
addEventListener('pagehide', bilanEcrire);

/* ----------------------------------------------------------- calcul ---- */
function titreSerieBilan(key){
  const a = S.byKey.get(key);
  if (a) return a.title;
  try { return prettify(splitTags(key).name) || key; } catch(e){ return key; }
}
/** Les annees dont on sait quelque chose, de la plus recente a la plus ancienne. */
function anneesDuBilan(){
  const ans = new Set();
  for (const k of store.keys()){
    const m = BILAN_CLE.exec(k);
    if (m){ ans.add(+m[1]); continue; }
    if (!k.startsWith('pg.')) continue;
    const p = store.get(k, null);
    if (p && +p.at > 0) ans.add(new Date(+p.at).getFullYear());
  }
  return [...ans].sort((a, b) => b - a);
}
function calculerBilan(annee){
  const debutAn = new Date(annee, 0, 1).getTime(), finAn = new Date(annee + 1, 0, 1).getTime();
  const dansLAnnee = (ms) => ms >= debutAn && ms < finAn;
  const r = {
    annee, mesure: Array(12).fill(0), estime: Array(12).fill(0), series: new Map(), jours: new Map(),
    revus: new Map(), depuis: Infinity, vus: 0, entames: 0, coeurs: 0, edits: 0, chapitres: 0,
  };
  const ajouterSerie = (key, s) => r.series.set(key, (r.series.get(key) || 0) + s);
  // le journal, a la seconde
  for (const k of store.keys()){
    const m = BILAN_CLE.exec(k);
    if (!m || +m[1] !== annee) continue;
    const v = store.get(k, null);
    if (!v || typeof v !== 'object') continue;
    const mi = +m[2] - 1;
    if (+v.d > 0) r.depuis = Math.min(r.depuis, +v.d);
    for (const [j, s] of Object.entries(v.j || {})){
      r.mesure[mi] += +s || 0;
      const cle = m[2] + '-' + j;
      r.jours.set(cle, (r.jours.get(cle) || 0) + (+s || 0));
    }
    for (const [key, s] of Object.entries(v.s || {})) ajouterSerie(key, +s || 0);
    for (const [rel, n] of Object.entries(v.n || {})) r.revus.set(rel, (r.revus.get(rel) || 0) + (+n || 0));
  }
  // avant le journal: l'estimation par les positions
  for (const k of store.keys()){
    const p = k.startsWith('pg.') || k.startsWith('sc.') ? store.get(k, null) : null;
    if (!p || typeof p !== 'object' || !dansLAnnee(+p.at || 0)) continue;
    if (k[0] === 's'){ r.chapitres++; continue; }
    const rel = k.slice(3), key = rel.split('/')[0];
    if (p.done) r.vus++; else if ((+p.t || 0) > 20) r.entames++;
    if (!r.series.has(key)) r.series.set(key, 0);
    if (+p.at >= r.depuis) continue;
    const s = p.done ? (+p.d || 0) : Math.min(+p.t || 0, +p.d || 0);
    if (!(s > 0)) continue;
    r.estime[new Date(+p.at).getMonth()] += s;
    ajouterSerie(key, s);
  }
  // les edits: coups de coeur poses et edits regardes dans l'annee
  const ed = store.get('edstats', {}) || {};
  for (const s of Object.values(ed)){
    if (!s || typeof s !== 'object') continue;
    if (s.j === 1 && dansLAnnee(+s.jt || 0)) r.coeurs++;
    if (dansLAnnee(+s.at || 0)) r.edits++;
  }
  for (const [key, s] of r.series) if (!(s > 0) && !S.byKey.has(key)) r.series.delete(key);
  r.totalMesure = r.mesure.reduce((a, b) => a + b, 0);
  r.totalEstime = r.estime.reduce((a, b) => a + b, 0);
  r.total = r.totalMesure + r.totalEstime;
  r.top = [...r.series].filter(([, s]) => s > 0).sort((a, b) => b[1] - a[1]).slice(0, 5)
    .map(([key, s]) => ({ key, s, titre: titreSerieBilan(key), a: S.byKey.get(key) || null }));
  const revu = [...r.revus].sort((a, b) => b[1] - a[1])[0];
  r.revu = revu && revu[1] >= 2 ? { rel: revu[0], n: revu[1], ep: findEp(revu[0]) } : null;
  const jour = [...r.jours].sort((a, b) => b[1] - a[1])[0];
  r.grosJour = jour && jour[1] >= 600 ? { cle: jour[0], s: jour[1] } : null;
  const mois = r.mesure.map((m, i) => m + r.estime[i]);
  const iMax = mois.indexOf(Math.max(...mois));
  r.grosMois = mois[iMax] > 0 ? { i: iMax, s: mois[iMax] } : null;
  r.mois = mois;
  return r;
}

/* ------------------------------------------------------------ texte ---- */
function fmtHeures(s, court){
  const h = s / 3600;
  if (h < 1) return Math.max(1, Math.round(s / 60)) + ' min';
  if (h < 10 && !court){
    const hh = Math.floor(h), mm = Math.round((h - hh) * 60);
    return hh + ' h' + (mm ? ' ' + deux(mm) : '');
  }
  return Math.round(h).toLocaleString('fr-FR') + ' h';
}
function dateDuJour(cle, annee){
  const [m, j] = cle.split('-').map(Number);
  return j + (j === 1 ? 'er' : '') + ' ' + MOIS_LONGS[m - 1] + (annee !== new Date().getFullYear() ? ' ' + annee : '');
}
function nomEpisodeBilan(rel, ep){
  if (ep){
    const t = epTitreOf(ep.rel);
    return titreSerieBilan(ep.anime) + ' · ' + (typeof nomCourtEpisode === 'function' ? nomCourtEpisode(ep) : ep.name) +
      (t && !(typeof aVenir === 'function' && aVenir(ep)) ? ' · « ' + t + ' »' : '');
  }
  return titreSerieBilan(rel.split('/')[0]) + ' · ' + rel.split('/').pop();
}

/* ------------------------------------------------------------- page ---- */
function graphiqueMoisHTML(r){
  const maintenant = new Date();
  const futur = (i) => r.annee > maintenant.getFullYear() || (r.annee === maintenant.getFullYear() && i > maintenant.getMonth());
  const max = Math.max(...r.mois, 1);
  const deuxSources = r.totalMesure > 0 && r.totalEstime > 0;
  const iTop = r.grosMois ? r.grosMois.i : -1;
  const barres = r.mois.map((s, i) => {
    const hEst = 100 * r.estime[i] / max, hMes = 100 * r.mesure[i] / max;
    const libelle = MOIS_LONGS[i] + ' : ' + (s > 0 ? fmtHeures(s) : futur(i) ? 'à venir' : 'rien') +
      (r.estime[i] > 0 && r.mesure[i] > 0 ? ' (dont ' + fmtHeures(r.estime[i]) + ' estimées)' : r.estime[i] > 0 ? ' (estimé)' : '');
    return '<div class="bm-col' + (futur(i) ? ' futur' : '') + '">' +
      '<button type="button" class="bm-zone" data-bm="' + i + '" aria-label="' + esc(libelle) + '" data-bm-titre="' + esc(MOIS_LONGS[i]) +
        '" data-bm-val="' + esc(s > 0 ? fmtHeures(s) : futur(i) ? 'à venir' : 'rien regardé') + '" data-bm-detail="' +
        esc(r.estime[i] > 0 ? (r.mesure[i] > 0 ? 'dont ' + fmtHeures(r.estime[i]) + ' estimées' : 'estimé d’après tes positions') : s > 0 ? 'compté à la seconde' : '') + '">' +
        (i === iTop ? '<span class="bm-val" style="bottom:calc(' + (hEst + hMes) + '% + 6px)">' + esc(fmtHeures(s, true)) + '</span>' : '') +
        '<span class="bm-pile">' +
          (r.mesure[i] > 0 ? '<i class="bm-mes" style="height:' + hMes + '%"></i>' : '') +
          (r.estime[i] > 0 ? '<i class="bm-est" style="height:' + hEst + '%"></i>' : '') +
        '</span>' +
      '</button><span class="bm-mois" data-i="' + MOIS_LONGS[i][0].toUpperCase() + '">' + MOIS_COURTS[i] + '</span></div>';
  }).join('');
  return '<section class="bilan-bloc">' +
    '<div class="bilan-bloc-tete"><h2>Mois par mois</h2>' +
      (deuxSources ? '<div class="bm-legende"><span><i class="bm-mes"></i>compté à la seconde</span><span><i class="bm-est"></i>estimé</span></div>' : '') +
    '</div>' +
    '<div class="bm-graph" role="group" aria-label="Heures regardées par mois en ' + r.annee + '">' +
      '<div class="bm-grille" aria-hidden="true"><i></i><i></i><i></i></div>' + barres +
      '<div class="bm-bulle" role="status" hidden></div>' +
    '</div>' +
    '<details class="bm-tableau"><summary>Voir les chiffres</summary><table><thead><tr><th>Mois</th><th>Temps</th></tr></thead><tbody>' +
      r.mois.map((s, i) => '<tr><td>' + MOIS_LONGS[i] + '</td><td>' + (s > 0 ? esc(fmtHeures(s)) + (r.estime[i] > 0 ? ' (estimé en partie)' : '') : '—') + '</td></tr>').join('') +
    '</tbody></table></details>' +
  '</section>';
}
function topSeriesHTML(r){
  if (!r.top.length) return '';
  const max = r.top[0].s;
  return '<section class="bilan-bloc"><div class="bilan-bloc-tete"><h2>Tes séries de l’année</h2></div><ol class="bilan-top">' +
    r.top.map((t, i) => '<li>' +
      '<span class="bt-rang">' + (i + 1) + '</span>' +
      (t.a ? '<button type="button" class="bt-affiche" data-anime="' + esc(t.key) + '" aria-label="Ouvrir ' + esc(t.titre) + '">' + artTag(t.a) + '</button>'
           : '<span class="bt-affiche bt-vide" aria-hidden="true"></span>') +
      '<span class="bt-tx"><b>' + esc(t.titre) + '</b><span class="bt-jauge"><i style="width:' + Math.max(4, Math.round(100 * t.s / max)) + '%"></i></span></span>' +
      '<span class="bt-h">' + esc(fmtHeures(t.s)) + '</span>' +
    '</li>').join('') + '</ol></section>';
}
function faitsHTML(r){
  const faits = [];
  if (r.grosMois) faits.push(['Ton mois le plus chargé', MOIS_LONGS[r.grosMois.i].replace(/^./, c => c.toUpperCase()), fmtHeures(r.grosMois.s)]);
  if (r.grosJour) faits.push(['Ton plus gros jour', dateDuJour(r.grosJour.cle, r.annee), fmtHeures(r.grosJour.s)]);
  if (r.revu) faits.push(['L’épisode que tu as le plus revu', nomEpisodeBilan(r.revu.rel, r.revu.ep), 'lancé ' + r.revu.n + ' fois']);
  if (r.coeurs || r.edits) faits.push(['Les edits', fmtCount(r.edits, 'edit regardé', 'edits regardés'), fmtCount(r.coeurs, 'coup de cœur', 'coups de cœur')]);
  if (r.chapitres) faits.push(['Les scans', fmtCount(r.chapitres, 'chapitre ouvert', 'chapitres ouverts'), '']);
  if (!faits.length) return '';
  return '<section class="bilan-faits">' + faits.map(([k, v, d]) =>
    '<div class="bf"><span class="bf-k">' + esc(k) + '</span><b>' + esc(v) + '</b>' + (d ? '<span class="bf-d">' + esc(d) + '</span>' : '') + '</div>').join('') +
    '</section>';
}
function noteBilanHTML(r){
  if (!r.totalEstime) return '<p class="bilan-note">Compté à la seconde : seul le temps où la vidéo tournait, à la vitesse choisie.</p>';
  const depuis = isFinite(r.depuis) ? new Date(r.depuis) : null;
  return '<p class="bilan-note">' + (depuis
    ? 'Avant le ' + depuis.getDate() + (depuis.getDate() === 1 ? 'er' : '') + ' ' + MOIS_LONGS[depuis.getMonth()] + ', le temps est estimé d’après tes positions : '
    : 'Le temps est estimé d’après tes positions : ') +
    'un épisode vu compte sa durée, un épisode commencé l’endroit où tu t’es arrêté. ' +
    (depuis ? 'Depuis, il est compté à la seconde.' : 'Désormais, il est compté à la seconde.') + '</p>';
}
function renderBilan(annee){
  const view = $('#view-list'); view.hidden = false;
  const ans = anneesDuBilan(), cetteAnnee = new Date().getFullYear();
  if (!annee) annee = ans[0] || cetteAnnee;
  S.bilanAn = annee;
  const r = calculerBilan(annee);
  const vide = !r.total && !r.vus && !r.coeurs && !r.edits;
  const choixAns = ans.length > 1 ? '<div class="bilan-ans" role="tablist" aria-label="Année">' + ans.map(a =>
    '<button type="button" role="tab" data-bilan="' + a + '" aria-selected="' + (a === annee) + '">' + a + '</button>').join('') + '</div>' : '';
  view.innerHTML =
    '<div class="pagehead bilan-tete">' +
      '<div><button class="backbtn" data-go="home">‹ Accueil</button></div>' +
      '<h1>Ton année ' + annee + '</h1>' +
      '<p>' + (annee === cetteAnnee ? 'Ce que tu as regardé depuis le 1er janvier.' : 'Ce que tu as regardé cette année-là.') + '</p>' +
      choixAns +
    '</div>' +
    '<div class="bilan">' +
    (vide
      ? '<div class="empty"><b>Rien de regardé en ' + annee + ' pour l’instant</b><p>Lance un épisode : il comptera ici, à la seconde près.</p></div>'
      : '<section class="bilan-chiffres">' +
          '<div class="bc bc-une"><span class="bc-k">Devant tes séries</span><b>' + (r.totalEstime ? '≈ ' : '') + esc(fmtHeures(r.total)) + '</b>' +
            '<span class="bc-d">' + (r.total >= 86400 ? 'soit ' + (r.total / 86400).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' jours entiers' : 'de lecture') + '</span></div>' +
          '<div class="bc"><span class="bc-k">Épisodes vus</span><b>' + r.vus.toLocaleString('fr-FR') + '</b>' +
            (r.entames ? '<span class="bc-d">+ ' + fmtCount(r.entames, 'commencé', 'commencés') + '</span>' : '') + '</div>' +
          '<div class="bc"><span class="bc-k">Séries</span><b>' + r.series.size + '</b></div>' +
          '<div class="bc"><span class="bc-k">Coups de cœur</span><b>' + r.coeurs + '</b><span class="bc-d">dans les edits</span></div>' +
        '</section>' +
        graphiqueMoisHTML(r) + topSeriesHTML(r) + faitsHTML(r) +
        '<div class="bilan-actions"><button type="button" class="btn btn-primary" data-bilan-image>' + ICO_TELECHARGER + 'Créer l’image à partager</button></div>' +
        noteBilanHTML(r)) +
    '</div>';
  brancherGraphiqueMois(view);
}
function brancherGraphiqueMois(view){
  const g = view.querySelector('.bm-graph'), bulle = g && g.querySelector('.bm-bulle');
  if (!g) return;
  const montrer = (z) => {
    if (!z){ bulle.hidden = true; return; }
    bulle.textContent = '';
    const b = document.createElement('b'); b.textContent = z.dataset.bmVal;
    const t = document.createElement('span'); t.textContent = z.dataset.bmTitre;
    bulle.append(t, b);
    if (z.dataset.bmDetail){ const d = document.createElement('small'); d.textContent = z.dataset.bmDetail; bulle.append(d); }
    bulle.hidden = false;
    // au-dessus de la barre survolee, sans sortir du cadre
    const gr = g.getBoundingClientRect(), zr = z.getBoundingClientRect();
    const haut = z.querySelector('.bm-pile i:last-child, .bm-val');
    const y = (haut ? haut.getBoundingClientRect().top : zr.bottom) - gr.top - 8;
    const x = Math.max(70, Math.min(gr.width - 70, zr.left - gr.left + zr.width / 2));
    bulle.style.left = x + 'px';
    bulle.style.top = Math.max(bulle.offsetHeight, y) + 'px';
  };
  g.addEventListener('pointerover', (ev) => montrer(ev.target.closest('[data-bm]')));
  g.addEventListener('pointerleave', () => montrer(null));
  g.addEventListener('focusin', (ev) => montrer(ev.target.closest('[data-bm]')));
  g.addEventListener('focusout', () => montrer(null));
}

/* ----------------------------------------------------- image a partager -- */
/* 1080 x 1350 (le format portrait des reseaux): le total, les trois series de
   tete avec leur affiche, les mois. Dessinee ici: rien ne part sur le reseau. */
function chargerImage(url){
  return new Promise((ok) => {
    if (!url) return ok(null);
    const i = new Image();
    i.decoding = 'async';
    i.onload = () => ok(i); i.onerror = () => ok(null);
    i.src = url;
  });
}
function arrondi(c, x, y, w, h, r){
  c.beginPath();
  c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
function texteCoupe(c, t, largeur){
  if (c.measureText(t).width <= largeur) return t;
  while (t.length > 1 && c.measureText(t + '…').width > largeur) t = t.slice(0, -1);
  return t.trimEnd() + '…';
}
async function imageDuBilan(r){
  const W = 1080, H = 1350, P = 84;
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const c = cv.getContext('2d');
  const police = getComputedStyle(document.body).fontFamily;
  const css = getComputedStyle(document.documentElement);
  const coul = (v, d) => (css.getPropertyValue(v).trim() || d);
  const fond = coul('--bg', '#08080c'), carte = coul('--card', '#15151e'), violet = coul('--accent', '#7c5cff'),
        rose = coul('--accent2', '#ff4d8d'), texte = coul('--text', '#f3f3f8'), gris = coul('--muted', '#9b9bb2');
  c.fillStyle = fond; c.fillRect(0, 0, W, H);
  const halo = c.createRadialGradient(W * .85, 0, 0, W * .85, 0, W * .9);
  halo.addColorStop(0, 'rgba(124,92,255,.32)'); halo.addColorStop(1, 'rgba(124,92,255,0)');
  c.fillStyle = halo; c.fillRect(0, 0, W, H);
  c.textBaseline = 'alphabetic';
  // la marque
  c.font = '800 44px ' + police; c.fillStyle = texte;
  c.fillText('netflo', P, P + 30);
  const lx = P + c.measureText('netflo').width;
  c.fillStyle = rose; c.fillText('X', lx, P + 30);
  // le titre et le total
  c.fillStyle = gris; c.font = '600 36px ' + police;
  c.fillText('Mon année ' + r.annee, P, 250);
  c.fillStyle = texte; c.font = '800 168px ' + police;
  c.fillText((r.totalEstime ? '≈ ' : '') + fmtHeures(r.total, true), P - 6, 410);
  c.fillStyle = gris; c.font = '500 36px ' + police;
  c.fillText(fmtCount(r.vus, 'épisode vu', 'épisodes vus') + ' · ' + fmtCount(r.series.size, 'série', 'séries') +
             (r.coeurs ? ' · ' + fmtCount(r.coeurs, 'coup de cœur', 'coups de cœur') : ''), P, 470);
  // les trois series de tete
  const top = r.top.slice(0, 3), lw = 268, lh = 402, gap = (W - 2 * P - 3 * lw) / 2, y0 = 540;
  const images = await Promise.all(top.map(t => t.a && t.a.art ? chargerImage(artUrls.get(t.a.art.rel)) : null));
  top.forEach((t, i) => {
    const x = P + i * (lw + gap);
    c.save(); arrondi(c, x, y0, lw, lh, 22); c.clip();
    c.fillStyle = carte; c.fillRect(x, y0, lw, lh);
    const img = images[i];
    if (img){
      const ech = Math.max(lw / img.naturalWidth, lh / img.naturalHeight);
      const w = img.naturalWidth * ech, h = img.naturalHeight * ech;
      const cad = (typeof cadrageOf === 'function' && cadrageOf(t.key)) ?? 50;
      c.drawImage(img, x + (lw - w) * cad / 100, y0 + (lh - h) / 2, w, h);
    } else {
      c.fillStyle = gris; c.font = '800 96px ' + police; c.textAlign = 'center';
      c.fillText((Array.from(t.titre)[0] || '?').toUpperCase(), x + lw / 2, y0 + lh / 2 + 34); c.textAlign = 'left';
    }
    c.restore();
    c.fillStyle = 'rgba(0,0,0,.55)'; arrondi(c, x + 14, y0 + 14, 58, 58, 29); c.fill();
    c.fillStyle = texte; c.font = '800 32px ' + police; c.textAlign = 'center';
    c.fillText(String(i + 1), x + 43, y0 + 55); c.textAlign = 'left';
    c.font = '700 30px ' + police; c.fillStyle = texte;
    c.fillText(texteCoupe(c, t.titre, lw), x, y0 + lh + 46);
    c.font = '500 28px ' + police; c.fillStyle = gris;
    c.fillText(fmtHeures(t.s), x, y0 + lh + 84);
  });
  // les mois
  const gy = 1250, gh = 180, bw = (W - 2 * P - 11 * 10) / 12, max = Math.max(...r.mois, 1);
  c.font = '600 22px ' + police; c.textAlign = 'center';
  r.mois.forEach((s, i) => {
    const x = P + i * (bw + 10), h = s > 0 ? Math.max(6, gh * s / max) : 0;
    c.fillStyle = 'rgba(255,255,255,.07)'; arrondi(c, x, gy - gh, bw, gh, 8); c.fill();
    if (h){ c.fillStyle = violet; arrondi(c, x, gy - h, bw, h, 8); c.fill(); }
    c.fillStyle = gris; c.fillText(MOIS_COURTS[i].replace('.', ''), x + bw / 2, gy + 34);
  });
  c.textAlign = 'left';
  return new Promise((ok) => cv.toBlob(ok, 'image/png'));
}
async function partagerBilan(bouton){
  const r = calculerBilan(S.bilanAn || new Date().getFullYear());
  if (bouton){ bouton.disabled = true; bouton.setAttribute('aria-busy', 'true'); }
  try {
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    const blob = await imageDuBilan(r);
    if (!blob) return toast('Image impossible à créer ici', 'bad');
    const nom = 'netflox-mon-annee-' + r.annee + '.png';
    const fichier = typeof File === 'function' ? new File([blob], nom, { type: 'image/png' }) : null;
    // au telephone: la feuille de partage (messages, stories); ailleurs, le fichier
    if (fichier && navigator.canShare && matchMedia('(pointer:coarse)').matches && navigator.canShare({ files: [fichier] })){
      try { await navigator.share({ files: [fichier], title: 'Mon année ' + r.annee + ' sur Netflox' }); return; }
      catch(e){ if (e && e.name === 'AbortError') return; }
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = nom;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    toast('Image enregistrée : ' + nom, 'ok');
  } finally {
    if (bouton){ bouton.disabled = false; bouton.removeAttribute('aria-busy'); }
  }
}

/* ------------------------------------------------------------ entrees ---- */
/** L'annee a mettre en avant: en janvier, celle qui vient de finir. */
function anneeDuMoment(){
  const d = new Date();
  return d.getMonth() === 0 ? d.getFullYear() - 1 : d.getFullYear();
}
/** La carte de l'accueil, en decembre et en janvier, quand il y a de quoi. */
function carteBilanHTML(){
  const m = new Date().getMonth();
  if (m !== 11 && m !== 0) return '';
  const an = anneeDuMoment(), r = calculerBilan(an);
  if (r.total < 3600 && r.vus < 3) return '';
  return '<button type="button" class="bilan-une" data-bilan="' + an + '">' +
    '<span class="bu-tx"><b>Ton année ' + an + '</b><span>' + (r.totalEstime ? '≈ ' : '') + esc(fmtHeures(r.total)) + ' · ' +
      esc(fmtCount(r.vus, 'épisode vu', 'épisodes vus')) + (r.top[0] ? ' · en tête : ' + esc(r.top[0].titre) : '') + '</span></span>' +
    '<span class="bu-go" aria-hidden="true">Voir →</span></button>';
}
function ouvrirBilan(an){
  S.query = ''; $('#q').value = '';
  S.view = 'bilan'; S.bilanAn = an || anneeDuMoment();
  render(); scrollTo(0, 0);
}
document.addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-bilan]');
  if (b){ ev.preventDefault(); if (typeof fermerReglages === 'function') fermerReglages(); ouvrirBilan(+b.dataset.bilan || 0); return; }
  const img = ev.target.closest('[data-bilan-image]');
  if (img) partagerBilan(img);
});
