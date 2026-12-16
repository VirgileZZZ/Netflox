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
    // 1. dossiers voisins (videos/, video/, .) — sans rien demander
    if (await autoDetect()) return;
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
  if (rate) bits.push('<b>Le chargement a échoué</b> (' + esc(rate && rate.message || String(rate)) +
                      '). Recharge la page ; si ça recommence, choisis le dossier à la main.');
  /* En http, la page vient d'un serveur: un lien de partage dont l'index ne
     repond pas encore, le plus souvent. « Choisis ton dossier » ne parle pas
     a un ami qui a recu un lien. */
  bits.push(location.protocol === 'file:'
    ? 'Page ouverte en local : le navigateur interdit de lire un dossier sans ton accord. Un seul clic et c\'est réglé.'
    : 'La bibliothèque n\'a pas répondu. Si tu as ouvert un <b>lien de partage</b>, recharge la page dans un moment ; ' +
      'sinon, choisis ton dossier <code>videos</code> à la main.');
  bits.push(fsaAvailable()
    ? 'Le dossier est demandé en lecture <b>et écriture</b> : c\'est ce qui permet d\'enregistrer tes catégories ' +
      'et tes repères de générique dans un petit <code>' + SIDECAR + '</code> à côté de chaque série. Aucune vidéo n\'est modifiée.'
    : 'Ton navigateur ne sait pas mémoriser le dossier ; avec <b>Chrome</b> ou <b>Edge</b>, il est retrouvé tout seul.');
  const last = store.get('root', null);
  if (last) bits.push('Dernier dossier utilisé : <code>' + esc(last) + '</code>');
  note.innerHTML = bits.join('<br>');
})();
