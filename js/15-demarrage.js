/* 15-demarrage.js
 *
 * Le demarrage: on cherche un dossier voisin, puis un dossier deja autorise.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ======================================================= démarrage == */
/* Une erreur imprevue ne laisse plus l'ecran de chargement tourner pour
   rien: elle est notee, et l'accueil s'affiche avec ce qui s'est passe. */
(async function boot(){
  let rate = null;
  try {
    reparerRenommages();
    /* Les scripts suivants (16 a 19) d'abord: le premier rendu s'en sert
       (dernierVuCache, de 17-reglages.js). Un index servi vite arrivait avant
       eux, et le rendu tombait sur une erreur. */
    if (document.readyState === 'loading')
      await new Promise(r => document.addEventListener('DOMContentLoaded', r, { once: true }));
    // 1. dossiers voisins (videos/, video/, .) — sans rien demander
    if (await autoDetect()) return;
    if (S.codeDemande) return demanderCode();
    // 2. dossier déjà autorisé lors d'une session précédente
    if (await restoreFolder()) return;
  } catch(e){
    rate = e;
    console.error('Démarrage :', e);
  } finally {
    // l'ecran de chargement s'en va: la bibliotheque est la, ou l'accueil prend le relais
    document.documentElement.classList.remove('demarrage');
    clearTimeout(window.chargementLongT);
  }
  // 3. sinon seulement, on demande
  const note = $('#fsNote');
  const bits = [];
  // le detail technique reste dans la console (console.error plus haut)
  if (rate) bits.push('<b>Le chargement a échoué.</b> Recharge la page ; si ça recommence, choisis le dossier à la main.');
  /* En http, la page vient d'un serveur: un lien de partage dont l'index ne
     repond pas encore, le plus souvent. « Choisis ton dossier » ne parle pas
     a un ami qui a recu un lien. */
  if (S.dossierPerdu)
    bits.push('Le dossier <code>' + esc(S.dossierPerdu) + '</code> est introuvable : il a peut-être été déplacé ou renommé. ' +
              'Choisis-le de nouveau.');
  else if (S.indexVide)
    bits.push('La bibliothèque partagée est <b>vide</b> pour l\'instant : rien à regarder ici, pas encore.');
  else bits.push(location.protocol === 'file:'
    ? 'Page ouverte en local : le navigateur interdit de lire un dossier sans ton accord. Un seul clic et c\'est réglé.'
    : 'La bibliothèque n\'a pas répondu. Si tu as ouvert un <b>lien de partage</b>, recharge la page dans un moment. ' +
      'Un lien internet change à chaque partage : s\'il est ancien, demande le nouveau à celui qui te l\'a envoyé. ' +
      'Sinon, choisis ton dossier <code>videos</code> à la main.');
  bits.push(fsaAvailable()
    ? 'Le dossier est demandé en lecture <b>et écriture</b> : c\'est ce qui permet d\'enregistrer tes catégories ' +
      'et tes repères de générique dans un petit <code>' + SIDECAR + '</code> à côté de chaque série. Aucune vidéo n\'est modifiée.'
    : 'Ton navigateur ne sait pas mémoriser le dossier ; avec <b>Chrome</b> ou <b>Edge</b>, il est retrouvé tout seul.');
  const last = store.get('root', null);
  if (last) bits.push('Dernier dossier utilisé : <code>' + esc(last) + '</code>');
  note.innerHTML = bits.join('<br>');
  if (location.protocol !== 'file:' && !rate && !S.dossierPerdu && !S.indexVide) attendrePartage();
})();

/* Un lien de partage qui ne repond pas encore (le tunnel demarre, le partage
   vient d'etre lance): l'ami voyait l'accueil du proprietaire, « choisis ton
   dossier ». Il voit maintenant ce qui se passe, et on reessaie tout seul
   toutes les 15 secondes. Le proprietaire garde un lien vers le dossier. */
const ATTENTE_PARTAGE = 15000;
function attendrePartage(){
  const w = $('#welcome'), bloc = $('#wAttente');
  if (!w || !bloc) return;
  w.classList.add('attente');
  bloc.hidden = false;
  const kick = $('.wkick', w), titre = $('.big', w), p = $('.wbox > p', w), msg = $('#wRetryMsg');
  const avant = { kick: kick && kick.textContent, titre: titre && titre.innerHTML, p: p && p.innerHTML };
  if (kick) kick.textContent = 'Lien de partage';
  if (titre) titre.innerHTML = 'La bibliothèque<br>ne répond <em>pas encore</em>.';
  if (p) p.textContent = 'Celui qui t’a envoyé le lien vient peut-être de lancer le partage. On réessaie tout seul toutes les 15 secondes.';
  let t = 0, prochain = Date.now() + ATTENTE_PARTAGE, enCours = false;
  const compte = setInterval(() => {
    if (enCours) return;
    const s = Math.max(0, Math.ceil((prochain - Date.now()) / 1000));
    if (msg) msg.textContent = 'Prochain essai dans ' + s + ' s';
  }, 1000);
  const arreter = () => { clearTimeout(t); clearInterval(compte); };
  const essayer = async () => {
    if (enCours) return;
    enCours = true; clearTimeout(t);
    if (msg) msg.textContent = 'Essai en cours…';
    let ok = false;
    try { ok = await autoDetect(); } catch(e){ console.error('Nouvel essai :', e); }
    enCours = false;
    if (ok){ arreter(); w.classList.remove('attente'); bloc.hidden = true; return; }
    if (S.codeDemande){ arreter(); w.classList.remove('attente'); bloc.hidden = true; return demanderCode(); }
    prochain = Date.now() + ATTENTE_PARTAGE;
    t = setTimeout(essayer, ATTENTE_PARTAGE);
  };
  t = setTimeout(essayer, ATTENTE_PARTAGE);
  $('#wRetry').addEventListener('click', essayer);
  $('#wProprio').addEventListener('click', () => {
    arreter();
    w.classList.remove('attente'); bloc.hidden = true;
    if (kick && avant.kick) kick.textContent = avant.kick;
    if (titre && avant.titre) titre.innerHTML = avant.titre;
    if (p && avant.p) p.innerHTML = avant.p;
    const b = $('#btnPick'); if (b) b.focus();
  });
}

/* Un partage protege (partager.bat --code 1234): le lien seul ne suffit pas.
   L'accueil devient une seule question; le bon code pose un cookie (30 jours)
   et la bibliotheque se charge comme d'habitude. */
function demanderCode(){
  const w = $('#welcome'), f = $('#wCode'), champ = $('#wCodeIn'), msg = $('#wCodeMsg');
  if (!w || !f) return;
  w.classList.add('protege');
  w.hidden = false;
  const kick = $('.wkick', w), titre = $('.big', w), p = $('.wbox > p', w);
  if (kick) kick.textContent = 'Partage protégé';
  if (titre) titre.innerHTML = 'Un code,<br>et c’est <em>parti</em>.';
  if (p) p.textContent = 'Ce partage est réservé à ceux qui ont le code : entre-le une fois, et la bibliothèque s’ouvre.';
  f.hidden = false;
  setTimeout(() => champ.focus(), 50);
  f.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const bouton = $('button', f);
    bouton.disabled = true;
    let r = null;
    try {
      const rep = await fetch('__code', { method:'POST', headers:{ 'Content-Type':'application/json' },
                                          body: JSON.stringify({ code: champ.value }) });
      r = await rep.json();
    } catch(e){ r = { ok:false, erreur:'Le partage ne répond pas : réessaie dans un moment' }; }
    bouton.disabled = false;
    if (r && r.ok){ location.reload(); return; }
    msg.textContent = (r && r.erreur) || 'Ce n’est pas le bon code';
    msg.classList.add('mal');
    champ.select();
  });
}

/* L'application installable (icone sur l'ecran d'accueil, plein ecran): seulement
   servie en http(s) — un fichier ouvert en file:// n'a pas de service worker. */
if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol))
  addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
