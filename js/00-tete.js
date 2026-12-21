/* 00-tete.js
 *
 * Le tout premier script, charge dans <head> avant que la page ne s'affiche:
 * il choisit entre l'ecran de chargement et l'accueil « Ouvrir mon dossier ».
 * Il etait ecrit dans index.html; il vit ici pour que la politique de
 * securite du partage (aucun script ecrit dans le HTML) puisse s'appliquer.
 */
"use strict";
/* Servie en http(s), la page a sans doute une bibliotheque a charger (le
   partage, ou un serveur local): l'ecran « Ouvrir mon dossier » ne se montre
   qu'une fois sur qu'il n'y en a pas. Un ami qui ouvrait le lien le voyait
   quelques secondes, le temps que l'index arrive. */
/* En local (l'app, ou index.html ouvert dans le navigateur), un dossier deja
   choisi se relit tout seul: l'accueil « Ouvrir mon dossier » ne fait que
   clignoter, et un clic dessus pendant la relecture etait perdu. */
(function(){
  /* Le noir pur avant le premier dessin: sinon la page clignote en gris. */
  try {
    var rg = JSON.parse(localStorage.getItem('ad2.reglages') || '{}');
    if (rg && rg.noirPur === true){
      document.documentElement.classList.add('oled');
      var tc = document.querySelector('meta[name="theme-color"]');
      if (tc) tc.setAttribute('content', '#000000');
    }
  } catch(e){}
  var dossierConnu = false;
  try { dossierConnu = location.protocol === 'file:' && !!localStorage.getItem('ad2.root'); } catch(e){}
  if (dossierConnu) document.documentElement.classList.add('demarrage');
  if (location.protocol === 'file:') return;
  document.documentElement.classList.add('demarrage');
  /* Long, mais pas fini: on le dit et on propose de recharger, sans montrer
     l'accueil — l'index d'une grosse bibliotheque peut mettre du temps a
     traverser un tunnel, et l'accueil ferait croire qu'il n'y a plus rien. */
  window.chargementLongT = setTimeout(function(){
    var p = document.querySelector('#chargement p');
    if (!p || !document.documentElement.classList.contains('demarrage')) return;
    p.textContent = 'Ça prend du temps… la connexion est peut-être lente. ';
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'clong'; b.textContent = 'Recharger';
    b.addEventListener('click', function(){ location.reload(); });
    p.appendChild(b);
  }, 20000);
})();
