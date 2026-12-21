/* 23-app.js — ce que l'app Netflox (app/, en Rust) ajoute a la page.
 *
 *  - « Partager » : le partage d'un clic, sans fenetre console. L'etape en
 *    cours, puis le lien, son QR code et le code d'acces s'affichent ici; on
 *    l'arrete d'ici, et il s'arrete aussi quand l'app se ferme;
 *  - les mises a jour : la derniere release de GitHub, proposee (jamais posee
 *    sans un clic), verifiee par son empreinte, puis l'app redemarre seule;
 *  - l'installation sur ce PC : menu Demarrer, desinstallation depuis Windows.
 *
 * L'app repond par l'evenement « netflox-app » de window (voir AVANT_LA_PAGE
 * dans app/src/main.rs). Dans un navigateur, ou sur un lien de partage, il
 * n'y a pas de window.netfloxApp.etat: ce fichier ne fait rien.
 */
const APPLI_NATIVE = window.netfloxApp && typeof window.netfloxApp.etat === 'function' ? window.netfloxApp : null;
const APP = { etat: null, sonde: 0, sig: '', arme: 0 };

function appEtat(){
  if (!APPLI_NATIVE) return null;
  const e = APPLI_NATIVE.etat();
  if (e) APP.etat = e;
  return APP.etat;
}
function appPartage(){ return APP.etat && APP.etat.partage; }

const ICO_PARTAGE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5.5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="18.5" r="2.5"/><path d="m8.2 10.8 7.6-4.1M8.2 13.2l7.6 4.1"/></svg>';
const ICO_MAJ = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4v4.5h-4.5"/><path d="M12 8v5l3 2"/></svg>';
const ICO_INSTALLER = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M17.5 13.5v7m-3-3 3 3 3-3"/></svg>';

/* ------------------------------------------------------------ QR code -- */
/* La grille vient de partager.py (outils/qr.py), ligne par ligne: '1' noir.
   Noir sur blanc avec sa marge de 4 modules: les telephones le lisent
   partout, meme sur notre fond sombre. */
function qrSVG(lignes){
  if (!Array.isArray(lignes) || !lignes.length) return '';
  const m = 4, t = lignes.length + 2 * m;
  let d = '';
  lignes.forEach((l, y) => {
    for (let x = 0; x < l.length; x++){
      if (l[x] !== '1') continue;
      let w = 1;
      while (l[x + w] === '1') w++;
      d += 'M' + (x + m) + ' ' + (y + m) + 'h' + w + 'v1h-' + w + 'z';
      x += w - 1;
    }
  });
  return '<svg class="pt-qr" viewBox="0 0 ' + t + ' ' + t + '" shape-rendering="crispEdges" role="img" aria-label="QR code du lien">' +
    '<rect width="' + t + '" height="' + t + '" fill="#fff"/><path d="' + d + '" fill="#0a0a10"/></svg>';
}

/* ------------------------------------------------------------ partage -- */
const CODE_PARTAGE_OK = /^[\p{L}\p{N}_-]{1,32}$/u;
function etatDuLien(p){
  if (p.mode !== 'internet') return { cls: 'ok', txt: 'En ligne sur ta box' };
  if (p.actif && /^http:\/\/127\./.test(p.lien)) return { cls: 'attente', txt: 'Sur ce PC seulement' };
  return p.actif ? { cls: 'ok', txt: 'En ligne · vérifié depuis internet' }
                 : { cls: 'attente', txt: 'Lien reçu, pas encore actif chez Cloudflare' };
}
function contenuPartage(e){
  const p = e && e.partage, fin = e && e.fin;
  let h = '<h4>Partager ta bibliothèque</h4>';
  if (!p){
    h += '<p class="cp-aide">Tes potes regardent sur leur téléphone, leur télé ou leur PC, chacun avec sa progression. ' +
         'Le partage s’arrête quand tu fermes Netflox.</p>';
    if (fin) h += '<p class="pt-erreur" role="alert">Le dernier partage s’est arrêté : ' + esc(fin.message || 'erreur ' + fin.code) + '</p>';
    const mode = (m, titre, aide) => '<button type="button" class="pt-mode" data-pt-lancer="' + m + '"><b>' + titre + '</b><small>' + aide + '</small></button>';
    return h + '<div class="pt-modes">' +
      mode('local', 'Sur ta box', 'Les écrans de la maison. Rien ne sort de chez toi.') +
      mode('internet', 'Sur internet', 'Un lien public temporaire, accessible de partout.') + '</div>' +
      '<label class="cp-champ pt-code"><span>Code d’accès · facultatif</span>' +
      '<input id="ptCode" type="text" maxlength="32" autocomplete="off" spellcheck="false" placeholder="Sans code, le lien suffit">' +
      '<small>Tes potes le tapent une fois, en ouvrant le lien.</small></label>' +
      '<p class="cp-err" id="ptErreur" role="alert"></p>';
  }
  if (!p.lien){
    h += '<div class="pt-demarre" role="status"><span class="pt-toupie" aria-hidden="true"></span><span><b>' +
         (p.mode === 'internet' ? 'Ouverture du lien internet…' : 'Ouverture sur ta box…') + '</b><small>' +
         esc(p.etape ? p.etape + (p.detail ? ' · ' + p.detail : '') : 'Démarrage…') + '</small></span></div>' +
         '<p class="cp-aide">La bibliothèque est relue avant d’ouvrir : quelques secondes' +
         (p.mode === 'internet' ? ', puis Cloudflare donne le lien.' : '.') + '</p>';
  } else {
    const st = etatDuLien(p);
    h += '<div class="pt-lien">' + qrSVG(p.qr) + '<div class="pt-infos">' +
      '<span class="pt-etat ' + st.cls + '">' + st.txt + '</span>' +
      '<code class="pt-url">' + esc(p.lien) + '</code>' +
      '<button type="button" class="btn btn-ghost pt-copier" data-pt-copier>Copier le lien</button>' +
      (p.code ? '<span class="pt-cle">Code : <b>' + esc(p.code) + '</b></span>' : '') +
      '</div></div>' +
      (p.note ? '<p class="pt-note">' + esc(p.note) + '</p>'
        : st.cls === 'attente' && p.mode === 'internet' && !/^http:\/\/127\./.test(p.lien)
          ? '<p class="pt-note">Un retard de Cloudflare sur ses liens neufs : il s’active tout seul, souvent en 4 à 8 minutes. Tu peux déjà l’envoyer.</p>' : '') +
      '<p class="cp-aide">' + (p.mode === 'internet'
        ? 'Scanne le code avec l’appareil photo du téléphone, ou envoie le lien : il marche de partout, tant que le partage est ouvert.'
        : 'Scanne le code avec l’appareil photo du téléphone, branché sur la même box.') + '</p>';
  }
  h += '<div class="cp-pied pt-pied">' +
    (p.comptes ? '<a class="cp-lien cp-export" href="' + esc(p.comptes) + '" target="_blank" rel="noopener">Gérer les comptes</a>' : '<span></span>') +
    (p.de_l_app
      ? '<button type="button" class="btn btn-danger pt-arreter" data-pt-arreter>Arrêter le partage</button>'
      : '<span class="cp-note">Lancé hors de l’app : ferme sa fenêtre pour l’arrêter.</span>') + '</div>';
  return h;
}
function peindrePartage(force){
  const panneau = $('#partagePanel');
  const e = APP.etat;
  // le bouton du haut: un point quand un partage est ouvert
  const b = $('#btnPartage'), p = e && e.partage;
  if (b){
    b.classList.toggle('actif', !!(p && p.lien));
    b.classList.toggle('demarre', !!(p && !p.lien));
    const tip = b.querySelector('.tip');
    if (tip) tip.textContent = p && p.lien ? 'Partage ouvert' : p ? 'Le partage démarre…' : 'Partager ta bibliothèque';
  }
  if (!panneau || panneau.hidden) return;
  // le meme etat: rien a refaire (et le code en cours de frappe reste)
  const sig = JSON.stringify(e && { p: e.partage, f: e.fin });
  if (!force && sig === APP.sig) return;
  APP.sig = sig;
  const garde = $('#ptCode') ? $('#ptCode').value : '';
  panneau.innerHTML = contenuPartage(e);
  if ($('#ptCode')) $('#ptCode').value = garde;
  APP.arme = 0;
}
/* Tant que le panneau est ouvert, ou qu'un partage demarre: l'etat toutes les
   1,5 s. Un partage ouvert, panneau ferme: toutes les 10 s, pour le point du
   bouton (il peut tomber tout seul). */
function sonderPartage(){
  clearTimeout(APP.sonde);
  if (!APPLI_NATIVE || document.hidden) return;
  appEtat();
  peindrePartage(false);
  const p = appPartage(), ouvert = !$('#partagePanel').hidden;
  const delai = ouvert || (p && !p.lien) ? 1500 : p ? 10000 : 0;
  if (delai) APP.sonde = setTimeout(sonderPartage, delai);
}
function ouvrirPartage(){
  const p = $('#partagePanel');
  if (typeof fermerReglages === 'function') fermerReglages();
  if (typeof fermerCompte === 'function') fermerCompte();
  p.hidden = false;
  APP.sig = '';
  sonderPartage();
  setTimeout(() => { if (!p.hidden && !p.contains(document.activeElement)) p.focus({ preventScroll: true }); }, 0);
}
function fermerPartage(){ $('#partagePanel').hidden = true; sonderPartage(); }
function lancerPartage(mode){
  const champ = $('#ptCode'), code = champ ? champ.value.trim() : '';
  if (code && !CODE_PARTAGE_OK.test(code)){
    $('#ptErreur').textContent = 'Le code ne prend que des lettres, des chiffres et des tirets.';
    champ.focus();
    return;
  }
  for (const b of $$('[data-pt-lancer]')) b.disabled = true;
  const choisi = $('[data-pt-lancer="' + mode + '"] small');
  if (choisi) choisi.textContent = 'Démarrage…';
  APPLI_NATIVE.agir('partage-lancer', { mode, code });
  setTimeout(sonderPartage, 400);
}
async function copierLien(){
  const p = appPartage();
  if (!p || !p.lien) return;
  try { await navigator.clipboard.writeText(p.lien); toast('Lien copié : colle-le à tes potes', 'ok'); }
  catch (e){
    // sans presse-papier: le lien selectionne, Ctrl+C suffit
    const c = $('#partagePanel .pt-url');
    if (c) getSelection().selectAllChildren(c);
    toast('Le lien est sélectionné : Ctrl+C pour le copier');
  }
}

/* --------------------------------------------------------- mises a jour -- */
function bandeauMajHTML(){
  const e = APP.etat, o = e && e.maj && e.maj.offre;
  if (!o || S.horsLigne || store.get('majPlusTard', '') === o.version) return '';
  const sources = e.maj.sources, enCours = e.maj.en_cours === 'installe';
  return '<div class="app-maj" role="status">' + ICO_MAJ + '<span><b>Netflox ' + esc(o.version) + ' est sortie.</b> ' +
    (sources ? 'Ta version est construite depuis les sources : la nouvelle est sur GitHub, ou refais-la avec cargo.'
             : 'Tu as la ' + esc(e.version) + '. Elle se télécharge, se vérifie, et Netflox redémarre tout seul.') + '</span>' +
    (sources ? '<a class="btn btn-ghost" href="' + esc(o.page) + '" target="_blank" rel="noopener">Voir sur GitHub</a>'
             : '<button type="button" class="btn btn-primary" data-maj-installer' + (enCours ? ' disabled' : '') + '>' +
               (enCours ? 'Téléchargement…' : 'Mettre à jour') + '</button>') +
    '<button type="button" class="btn btn-ghost" data-maj-plus-tard>Plus tard</button></div>';
}
function peindreBandeauMaj(){
  const vieux = $('#rows .app-maj'), html = bandeauMajHTML();
  if (vieux) vieux.outerHTML = html;
  else if (html && S.view === 'home' && $('#rows')) $('#rows').insertAdjacentHTML('afterbegin', html);
}
function depuisQuand(secondes){
  const s = Math.max(0, Date.now() / 1000 - secondes);
  if (s < 90) return 'à l’instant';
  if (s < 3600) return 'il y a ' + Math.round(s / 60) + ' min';
  if (s < 86400) return 'il y a ' + Math.round(s / 3600) + ' h';
  return 'il y a ' + fmtCount(Math.round(s / 86400), 'jour', 'jours');
}
function texteMaj(m){
  if (m.en_cours === 'cherche') return 'Recherche d’une mise à jour…';
  if (m.en_cours === 'installe') return 'Téléchargement de la mise à jour…';
  if (m.offre) return 'La ' + m.offre.version + ' est sortie.';
  if (m.erreur) return 'Échec : ' + m.erreur;
  return m.verifie_le ? 'À jour · vérifié ' + depuisQuand(m.verifie_le) : 'Pas encore vérifié.';
}
function installerMaj(bouton){
  for (const b of $$('[data-maj-installer]')){ b.disabled = true; b.textContent = 'Téléchargement…'; }
  if (APP.etat && APP.etat.maj) APP.etat.maj.en_cours = 'installe';
  APPLI_NATIVE.agir('maj-installer');
  if (bouton) bouton.blur();
}

/* -------------------------------------------- le groupe des Parametres -- */
function ligneReglagesApp(){
  const e = appEtat();
  if (!e) return '';
  const m = e.maj || {}, inst = e.installation || {}, p = e.partage, o = m.offre;
  const fleche = (ico) => '<span class="rg-fleche" aria-hidden="true">' + ico + '</span>';
  let action;
  if (o && !m.sources) action = '<button type="button" class="btn btn-primary rg-btn" data-maj-installer' + (m.en_cours ? ' disabled' : '') + '>Mettre à jour</button>';
  else if (o) action = '<a class="btn btn-ghost rg-btn" href="' + esc(o.page) + '" target="_blank" rel="noopener">GitHub</a>';
  else action = '<button type="button" class="btn btn-ghost rg-btn" data-maj-chercher' + (m.en_cours ? ' disabled' : '') + '>Vérifier</button>';
  return '<div class="rg-groupe"><div class="rg-titre">L’app Netflox</div>' +
    '<button type="button" class="rg-ligne rg-admin" data-partage-ouvrir><span><b>Partager ta bibliothèque</b><small>' +
      (p && p.lien ? 'Ouvert : ' + esc(p.lien) : p ? 'Le partage démarre…' : 'Sur ta box ou sur internet, avec un QR code à scanner.') +
      '</small></span>' + fleche(ICO_PARTAGE) + '</button>' +
    '<div class="rg-ligne rg-info"><span><b>Version ' + esc(e.version) + ' de l’app</b><small data-maj-etat>' + esc(texteMaj(m)) + '</small></span>' + action + '</div>' +
    '<label class="rg-ligne"><span><b>Mises à jour automatiques</b><small>Deux fois par jour, Netflox regarde sur GitHub s’il y a une nouvelle version et te la propose. ' +
      'Rien ne s’installe sans ton clic.</small></span><input type="checkbox" class="rg-switch" data-maj-auto' + (m.auto ? ' checked' : '') + '></label>' +
    (inst.ici
      ? '<div class="rg-ligne rg-info"><span><b>Installée sur ce PC</b><small>Menu Démarrer › Netflox. Pour la retirer : Paramètres de Windows › Applications.</small></span></div>'
      : inst.possible
        ? '<button type="button" class="rg-ligne rg-admin" data-installer><span><b>' + (inst.installe ? 'Remplacer la version installée' : 'Installer sur ce PC') + '</b><small>' +
          (inst.installe ? 'Une autre copie est dans le menu Démarrer : celle-ci prend sa place.'
                         : 'Un raccourci dans le menu Démarrer, et une désinstallation propre depuis Windows. Pas besoin d’être administrateur.') +
          '</small></span>' + fleche(ICO_INSTALLER) + '</button>'
        : '') +
    '</div>';
}
function rafraichirReglagesApp(){
  if (!$('#reglagesPanel').hidden && typeof remplirReglages === 'function') remplirReglages();
}

/* ----------------------------------------------------- ce que dit l'app -- */
if (APPLI_NATIVE){
  appEtat();
  const b = $('#btnPartage');
  b.innerHTML = ICO_PARTAGE + '<span class="tip" aria-hidden="true">Partager ta bibliothèque</span>';
  b.hidden = false;
  b.addEventListener('click', (ev) => {
    ev.stopPropagation();
    if ($('#partagePanel').hidden) ouvrirPartage(); else fermerPartage();
  });
  peindrePartage(false);
  if (appPartage()) sonderPartage();

  addEventListener('netflox-app', (ev) => {
    const d = ev.detail || {};
    if (d.quoi === 'maj'){
      appEtat();
      if (d.etat === 'offre') peindreBandeauMaj();
      else if (d.etat === 'a-jour') toast('Netflox est à jour (' + (APP.etat ? APP.etat.version : '') + ')', 'ok');
      else if (d.etat === 'erreur'){ toast('Mise à jour : ' + d.erreur, 'bad'); peindreBandeauMaj(); }
      else if (d.etat === 'relance') toast('Netflox ' + d.version + ' est prête : redémarrage…', 'ok');
      else if (d.etat === 'faite') toast('Netflox est passée de la ' + d.avant + ' à la ' + d.version, 'ok');
      rafraichirReglagesApp();
    } else if (d.quoi === 'partage'){
      if (!d.ok){
        toast('Partage : ' + d.erreur, 'bad');
        APP.sig = '';
      } else if (d.arret) toast('Partage arrêté', 'ok');
      sonderPartage();
      if (!d.ok) peindrePartage(true);
      rafraichirReglagesApp();
    } else if (d.quoi === 'installation'){
      if (d.ok) toast('Netflox est installée : menu Démarrer › Netflox', 'ok');
      else toast('Installation : ' + d.erreur, 'bad');
      appEtat();
      rafraichirReglagesApp();
    }
  });

  document.addEventListener('click', (ev) => {
    const t = ev.target;
    if (t.closest('[data-partage-ouvrir]')){ ouvrirPartage(); return; }
    const lancer = t.closest('[data-pt-lancer]');
    if (lancer){ lancerPartage(lancer.dataset.ptLancer); return; }
    if (t.closest('[data-pt-copier]')){ copierLien(); return; }
    const arreter = t.closest('[data-pt-arreter]');
    if (arreter){
      // deux clics: le lien internet change au prochain partage, les potes le perdent
      if (Date.now() - APP.arme > 4000){
        APP.arme = Date.now();
        arreter.textContent = 'Confirmer l’arrêt';
        arreter.classList.add('arme');
        setTimeout(() => { if (arreter.isConnected && Date.now() - APP.arme >= 4000){ arreter.textContent = 'Arrêter le partage'; arreter.classList.remove('arme'); } }, 4100);
        return;
      }
      APP.arme = 0;
      arreter.disabled = true;
      arreter.textContent = 'Arrêt…';
      APPLI_NATIVE.agir('partage-arreter');
      return;
    }
    const inst = t.closest('[data-maj-installer]');
    if (inst){ installerMaj(inst); return; }
    if (t.closest('[data-maj-plus-tard]')){
      const o = APP.etat && APP.etat.maj && APP.etat.maj.offre;
      if (o) store.set('majPlusTard', o.version);
      peindreBandeauMaj();
      toast('Elle t’attend dans les Paramètres', 'ok');
      return;
    }
    const chercher = t.closest('[data-maj-chercher]');
    if (chercher){
      chercher.disabled = true;
      const s = $('[data-maj-etat]');
      if (s) s.textContent = 'Recherche d’une mise à jour…';
      APPLI_NATIVE.agir('maj-chercher');
      return;
    }
    const installer = t.closest('[data-installer]');
    if (installer){
      installer.disabled = true;
      const s = installer.querySelector('small');
      if (s) s.textContent = 'Installation…';
      APPLI_NATIVE.agir('installer');
    }
  });
  // le message d'un code refuse part des qu'on le corrige
  $('#partagePanel').addEventListener('input', (ev) => {
    if (ev.target.id === 'ptCode' && $('#ptErreur')) $('#ptErreur').textContent = '';
  });
  $('#reglagesPanel').addEventListener('change', (ev) => {
    const c = ev.target.closest('[data-maj-auto]');
    if (!c) return;
    APPLI_NATIVE.agir('maj-auto', { on: c.checked });
    if (APP.etat && APP.etat.maj) APP.etat.maj.auto = c.checked;
    toast(c.checked ? 'Mises à jour automatiques activées' : 'Mises à jour automatiques coupées : le bouton « Vérifier » reste là', 'ok');
  });
  document.addEventListener('pointerdown', (ev) => {
    const p = $('#partagePanel');
    if (!p.hidden && !p.contains(ev.target) && !ev.target.closest('#btnPartage, [data-partage-ouvrir]')) fermerPartage();
  });
  addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape' || $('#partagePanel').hidden) return;
    const dedans = $('#partagePanel').contains(document.activeElement);
    fermerPartage();
    if (dedans) $('#btnPartage').focus({ preventScroll: true });
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && appPartage()) sonderPartage(); });
}
