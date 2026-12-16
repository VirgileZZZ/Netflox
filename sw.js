/* sw.js — ce qui rend Netflox installable (icone sur l'ecran d'accueil,
 * plein ecran sans barre d'adresse). Quand le reseau flanche, la page
 * s'ouvre encore — la coque, pas la bibliotheque: l'index et les videos
 * viennent du partage, qui doit repondre.
 *
 * Prudent par principe:
 *  - le code de la page (html, js, icones) est toujours demande au reseau
 *    d'abord: une mise a jour arrive tout de suite. La copie gardee ne sert
 *    que si le reseau ne repond pas;
 *  - les videos, l'index de la bibliotheque, les notes et les comptes ne sont
 *    jamais mis en cache: ils doivent etre frais, et pesent des gigaoctets;
 *  - une seule copie par fichier: le numero de version des scripts (?v=...)
 *    ne compte pas dans la cle, sinon chaque mise a jour ajoutait une copie
 *    que rien ne retirait.
 */
const CACHE = 'netflox-v3';
const COQUILLE = ['./', 'index.html', 'manifest.webmanifest', 'icones/netflox.svg', 'icones/netflox-192.png',
                  'icones/netflox-marque.svg', 'icones/netflox-ruban.svg'];

self.addEventListener('install', (ev) => {
  // une coque incomplete se voit dans la console, au lieu d'un cache vide en silence
  ev.waitUntil(caches.open(CACHE).then(c => c.addAll(COQUILLE))
    .catch(e => console.warn('Netflox: coque hors ligne incomplete', e)));
  self.skipWaiting();
});
self.addEventListener('activate', (ev) => {
  ev.waitUntil(caches.keys().then(l => Promise.all(l.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
function aGarder(url){
  const p = url.pathname;
  if (p.includes('/__')) return false;                       // notes, comptes, qui-suis-je
  if (/\/videos?\//.test(p)) return false;                   // medias, sous-titres, pistes
  if (p.endsWith('bibliotheque-index.json')) return false;   // toujours frais
  return /\/$|\.(html|js|css|webmanifest|svg|png)$/.test(p);
}
/** La cle de cache: l'adresse sans son « v= ». Les autres parametres (la
    taille d'une affiche, ?mini=400) restent: ce sont d'autres fichiers. */
function cle(url){
  const u = new URL(url);
  u.searchParams.delete('v');
  return u.href;
}
self.addEventListener('fetch', (ev) => {
  const req = ev.request;
  if (req.method !== 'GET' || req.headers.has('range')) return;
  const url = new URL(req.url);
  if (url.origin !== location.origin || !aGarder(url)) return;
  const k = cle(req.url);
  ev.respondWith(
    fetch(req).then(rep => {
      if (rep.ok){ const copie = rep.clone(); caches.open(CACHE).then(c => c.put(k, copie)); }
      return rep;
    }).catch(() => caches.match(k).then(r => r || caches.match(req, { ignoreSearch: true })))
  );
});
