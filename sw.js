/* sw.js — ce qui rend Netflox installable (icone sur l'ecran d'accueil,
 * plein ecran sans barre d'adresse). Quand le reseau flanche, la page
 * s'ouvre encore — la coque, pas la bibliotheque: l'index et les videos
 * viennent du partage, qui doit repondre.
 *
 * Prudent par principe:
 *  - un script appele avec l'empreinte de son contenu (?v=...) ne change
 *    jamais sous ce nom: la copie gardee sert tout de suite, sans reseau. Une
 *    nouvelle empreinte remplace l'ancienne copie (une seule par fichier);
 *  - le reste du code (la page, les icones) est demande au reseau d'abord:
 *    une mise a jour arrive tout de suite. S'il ne repond pas en 3 s (un
 *    tunnel qui traine), la copie gardee sert, et la reponse du reseau la
 *    remplacera pour la prochaine fois;
 *  - les videos, l'index de la bibliotheque, les notes et les comptes ne sont
 *    jamais mis en cache: ils doivent etre frais, et pesent des gigaoctets.
 *    Ce qu'on choisit de garder pour le hors-ligne va ailleurs (le stockage
 *    prive du navigateur, js/22-hors-ligne.js), et la page s'en sert seule.
 */
const CACHE = 'netflox-v9';
/* La coque complete: la page, ses scripts, ses styles et les icones du manifeste. Sans
   les scripts, une page rouverte hors ligne restait sur le logo (ils
   n'etaient gardes qu'apres un second passage). Le serveur ignore « ?v= ». */
const SCRIPTS = ['00-tete', '01-outils', '02-algo-edits', '03-etat', '04-dossier', '05-scan', '06-accompagnement',
                 '07-rendu', '08-partage', '09-fiches', '10-vignettes', '11-documents', '12-lecteur-scans',
                 '13-fil-edits', '14-lecteur', '15-demarrage', '16-compte', '17-reglages', '18-retour',
                 '19-annoter', '20-dialogues', '21-bilan', '22-hors-ligne', '23-app'].map(n => 'js/' + n + '.js');
const STYLES = ['css/jetons.css', 'css/netflox.css'];
const COQUILLE = ['./', 'index.html', 'manifest.webmanifest', 'icones/netflox.svg', 'icones/netflox-192.png',
                  'icones/netflox-512.png', 'icones/netflox-masquable-512.png',
                  'icones/netflox-marque.svg', 'icones/netflox-ruban.svg', ...SCRIPTS, ...STYLES];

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
/* La copie gardee d'un script dit sous quelle empreinte elle a ete prise. */
const EMPREINTE = 'X-Netflox-V';
async function ranger(k, rep, v){
  const c = await caches.open(CACHE);
  if (!v){
    // meme contenu que la copie gardee: rien a reecrire (~600 Ko a chaque ouverture)
    const avant = await c.match(k);
    const etag = rep.headers.get('ETag');
    if (avant && etag && avant.headers.get('ETag') === etag) return;
    return c.put(k, rep);
  }
  const h = new Headers(rep.headers);
  h.set(EMPREINTE, v);
  const corps = await rep.blob();
  return c.put(k, new Response(corps, { status: rep.status, statusText: rep.statusText, headers: h }));
}
function reseau(req, k, v){
  return fetch(req).then(rep => {
    if (rep.ok) ranger(k, rep.clone(), v).catch(() => {});
    return rep;
  });
}
self.addEventListener('fetch', (ev) => {
  const req = ev.request;
  if (req.method !== 'GET' || req.headers.has('range')) return;
  const url = new URL(req.url);
  if (url.origin !== location.origin || !aGarder(url)) return;
  const k = cle(req.url);
  const v = url.searchParams.get('v') || '';
  const garde = () => caches.match(k).then(r => r || caches.match(req, { ignoreSearch: true }));
  if (v && v !== '1'){
    // un script a empreinte: sa copie, si c'est la meme empreinte; sinon le reseau
    ev.respondWith(caches.match(k).then(r =>
      (r && r.headers.get(EMPREINTE) === v) ? r : reseau(req, k, v).catch(() => r || garde())));
    return;
  }
  ev.respondWith(new Promise((resolve) => {
    let fini = false;
    const rendre = (r) => { if (!fini && r){ fini = true; resolve(r); } };
    // un tunnel qui traine: la copie gardee apres 3 s, le reseau la remplacera
    const minuteur = setTimeout(() => garde().then(rendre), 3000);
    reseau(req, k, '').then(rep => {
      if (rep.ok || req.mode !== 'navigate'){ clearTimeout(minuteur); return rendre(rep); }
      // tunnel coupe: Cloudflare repond 502/530 au lieu de ne pas repondre. Pour
      // la page elle-meme, la coque gardee vaut mieux que leur page d'erreur.
      garde().then(r => { clearTimeout(minuteur); rendre(r || rep); });
    }).catch(() => garde().then(r => { clearTimeout(minuteur); rendre(r || Response.error()); }));
  }));
});
