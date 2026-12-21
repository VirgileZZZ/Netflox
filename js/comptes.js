/* comptes.js — la page de gestion des comptes (comptes.html), pour l'hote
 * seul. Le serveur de partage ne la sert qu'a ce PC, et ne repond a ses
 * actions qu'avec la cle du lien « Comptes » de sa fenetre: la page la pose
 * une fois dans un cookie que le serveur seul lit, puis la retire de l'adresse.
 * Hors de la page: la politique de securite du partage refuse tout script ecrit
 * dans le HTML.
 */
"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
let toastT = 0;
function toast(msg, genre){
  const t = $('#toast'); t.textContent = msg; t.className = 'toast on' + (genre ? ' ' + genre : '');
  clearTimeout(toastT); toastT = setTimeout(() => { t.className = 'toast'; }, 2600);
}
async function api(action, d){
  try {
    const r = await fetch('__admin/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d || {}) });
    return await r.json();
  } catch(e){ return { ok: false, erreur: 'Le partage ne répond pas : lance partager.bat' }; }
}
function titreSerie(cle){ try { return prettify(splitTags(cle).name) || cle; } catch(e){ return cle; } }
function nomEpisode(rel){
  const m = /saison\s*(\d+)/i.exec(rel), n = /_(\d+)\.[a-z0-9]+$/i.exec(rel);
  return (m ? 'S' + m[1] + ' · ' : '') + (n ? 'Ép. ' + n[1] : rel.split('/').pop());
}
function ilYA(sec){
  if (!sec) return 'jamais';
  const d = Date.now() / 1000 - sec;
  if (d < 120) return 'à l’instant';
  if (d < 3600) return 'il y a ' + Math.round(d / 60) + ' min';
  if (d < 86400) return 'il y a ' + Math.round(d / 3600) + ' h';
  if (d < 86400 * 30) return 'il y a ' + Math.round(d / 86400) + ' j';
  return new Date(sec * 1000).toLocaleDateString('fr-FR');
}
let choisi = null;
let baseMedia = 'videos/';
/* Le rond d'un compte: l'affiche qu'il a choisie sur le site (la copie de
   400 px), l'initiale dessous tant qu'elle charge ou si elle manque. */
function avatarCompte(c, classe){
  const lettre = esc((Array.from(c.pseudo || '?')[0] || '?').toUpperCase());
  const av = c.avatar;
  if (!av || typeof av.rel !== 'string' || av.rel.split('/').includes('..')) return '<span class="' + classe + '">' + lettre + '</span>';
  const url = baseMedia + av.rel.split('/').map(encodeURIComponent).join('/') + '?mini=400';
  const y = Number.isFinite(+av.y) ? Math.max(0, Math.min(100, +av.y)) : 22;
  return '<span class="' + classe + ' av-img">' + lettre + '<img src="' + esc(url) + '" alt="" style="object-position:50% ' + y + '%" ' +
    'data-av></span>';
}

/* La cle arrive dans l'adresse (#cle=...) depuis la fenetre du partage: elle
   part tout de suite dans un cookie, et l'adresse est nettoyee (elle ne reste
   ni dans l'historique, ni a l'ecran). */
async function entrer(){
  const m = /[#&]cle=([A-Za-z0-9_-]+)/.exec(location.hash);
  if (!m) return;
  history.replaceState(null, '', location.pathname);
  const r = await api('entrer', { cle: m[1] });
  if (!r.ok) toast('Cette clé n’est plus la bonne : reprends le lien « Comptes » de la fenêtre du partage', 'bad');
}
const SANS_CLE = '<div class="vide">Pour gérer les comptes, ouvre le lien <b>Comptes</b> affiché dans la fenêtre du partage ' +
  '(<code>http://127.0.0.1:…/comptes.html#cle=…</code>). Il porte une clé : une fois suffit, ce navigateur la garde un mois.' +
  '<br><br>Elle protège la page de tout ce qui arriverait de ce PC sans être toi (un autre programme, un relais).</div>';

async function charger(){
  // ouverte d'un double-clic, la page n'a pas de serveur a qui parler: on dit comment faire
  if (location.protocol === 'file:'){
    $('#liste').innerHTML = '<div class="vide">Cette page s’ouvre par le partage, pas d’un double-clic.<br><br>' +
      'Lance <b>partager.bat</b> : la fenêtre affiche « Comptes : http://127.0.0.1:…/comptes.html#cle=… ». ' +
      'Ouvre cette adresse sur ce PC.</div>';
    return;
  }
  const r = await api('liste');

  if (!r.ok){ $('#liste').innerHTML = r.cle ? SANS_CLE : '<div class="vide">' + esc(r.erreur || 'Impossible de lire les comptes') + '</div>'; return; }
  if (typeof r.base === 'string' && /^[^/.][^/]*\/$/.test(r.base)) baseMedia = r.base;
  $('#liste').innerHTML = r.comptes.length ? r.comptes.map(c =>
    '<button class="compte' + (c.id === choisi ? ' on' : '') + '" data-id="' + c.id + '">' +
      avatarCompte(c, 'av') +
      '<span><b>' + esc(c.pseudo) + (c.hote ? '<span class="badge">hôte</span>' : '') +
        (c.faible ? '<span class="badge alerte" title="Mot de passe de moins de 8 caractères : donne-lui-en un nouveau">mot de passe court</span>' : '') + '</b>' +
        '<small>' + esc(c.actif ? 'Vu ' + ilYA(c.actif) : 'Jamais vu') + ' · ' + c.appareils + ' appareil' + (c.appareils > 1 ? 's' : '') + ' connecté' + (c.appareils > 1 ? 's' : '') + '</small></span>' +
      '<span class="chiffres"><b>' + c.vus + '</b> vus<br>' + c.series + ' série' + (c.series > 1 ? 's' : '') + '</span>' +
    '</button>').join('')
    : '<div class="vide">Aucun compte pour l’instant. Tes potes en créent un depuis le bouton en haut à droite du site.</div>';
  brancherAvatars($('#liste'));
}
/* La politique du partage refuse onload="..." ecrit dans le HTML: on ecoute ici. */
function brancherAvatars(racine){
  for (const img of racine.querySelectorAll('img[data-av]')){
    if (img.complete && img.naturalWidth) img.classList.add('in');
    else {
      img.addEventListener('load', () => img.classList.add('in'), { once: true });
      img.addEventListener('error', () => img.remove(), { once: true });
    }
  }
}
$('#liste').addEventListener('click', (ev) => {
  const b = ev.target.closest('[data-id]');
  if (b){
    choisi = b.dataset.id; charger();
    // sur un ecran etroit, le detail s'affiche sous la liste: on y descend
    detail().then(() => {
      if (!matchMedia('(max-width:820px)').matches) return;
      const doux = !matchMedia('(prefers-reduced-motion:reduce)').matches;
      $('#detail').scrollIntoView({ block: 'start', behavior: doux ? 'smooth' : 'auto' });
    });
  }
});

async function detail(){
  const r = await api('detail', { id: choisi });
  if (!r.ok){ $('#detail').innerHTML = '<div class="vide">' + esc(r.erreur) + '</div>'; return; }
  const c = r.compte;
  $('#detail').innerHTML =
    '<div><h3>' + esc(c.pseudo) + (c.hote ? ' <span class="badge">compte de l’hôte</span>' : '') +
      (c.faible ? ' <span class="badge alerte">mot de passe court</span>' : '') + '</h3>' +
    '<div class="meta">Créé le ' + esc(new Date((c.cree || 0) * 1000).toLocaleDateString('fr-FR')) + ' · ' + esc(c.actif ? 'actif ' + ilYA(c.actif) : 'jamais utilisé') +
    ' · ' + c.vus + (c.vus > 1 ? ' épisodes vus, ' : ' épisode vu, ') + c.enCours + ' en cours</div></div>' +

    '<div><h2>Mot de passe</h2><form class="formule" id="fMdp"><input name="mdp" type="text" placeholder="Nouveau mot de passe (8 caractères au moins)" minlength="8" maxlength="200" autocomplete="off" spellcheck="false">' +
      '<button class="btn btn-primary" type="submit">Changer</button></form>' +
      '<div class="aide">Il sera déconnecté partout : donne-lui le nouveau.</div></div>' +

    '<div><h2>Pseudo</h2><form class="formule" id="fNom"><input name="pseudo" value="' + esc(c.pseudo) + '" maxlength="24" spellcheck="false">' +
      '<button class="btn btn-ghost" type="submit">Renommer</button></form></div>' +

    '<label class="rg-ligne"><span><b>Compte de l’hôte</b><small>Ses notes comptent comme les tiennes, et l’app Netflox s’ouvre sur ce compte.</small></span>' +
      '<input type="checkbox" class="rg-switch" id="cHote"' + (c.hote ? ' checked' : '') + '></label>' +
    '<div class="actions">' +
      '<button class="btn btn-ghost" id="bDeco">' + (c.appareils > 1 ? 'Déconnecter ses ' + c.appareils + ' appareils' : 'Le déconnecter') + '</button>' +
      '<button class="btn btn-ghost" id="bExport" title="Sa progression, ses favoris, ses notes et ses coups de cœur, en .json">Télécharger ses données</button>' +
      '<button class="btn btn-danger" id="bSuppr">Supprimer le compte</button>' +
      '<button class="btn btn-ghost" id="bGarder" hidden>Annuler</button>' +
    '</div>' +

    '<div><h2>Ce qu’il a regardé</h2>' + (r.series.length ? '<div style="display:grid;gap:8px">' + r.series.map(s =>
      '<div class="serie"><div class="t"><b>' + esc(titreSerie(s.serie)) + '</b><span>' + s.vus + (s.total ? ' / ' + s.total : '') + ' vus</span></div>' +
      (s.total ? '<div class="jauge"><i style="width:' + Math.min(100, Math.round(100 * s.vus / s.total)) + '%"></i></div>' : '') +
      '<div class="eps">' + s.episodes.map(e => '<span class="' + (e.vu ? 'vu' : '') + '" title="' + (e.vu ? 'vu' : e.pct + ' %') + '">' +
        esc(nomEpisode(e.rel)) + (e.vu ? ' ✓' : ' · ' + e.pct + ' %') + '</span>').join('') + '</div></div>').join('') + '</div>'
      : '<div class="vide">Rien regardé avec ce compte pour l’instant.</div>') + '</div>' +

    '<div><h2>Ses notes</h2>' + (r.notes.length ? '<div class="notes">' + r.notes.map(n =>
      '<div><span>' + esc(titreSerie(n.serie)) + (n.episode ? ' · ' + esc(nomEpisode(n.episode)) : ' (la série)') + '</span><b>★ ' +
      String(n.note).replace('.', ',') + '</b></div>').join('') + '</div>'
      : '<div class="vide">Aucune note.</div>') + '</div>';

  $('#fMdp').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const res = await api('mdp', { id: choisi, mdp: ev.target.mdp.value });
    if (!res.ok) return toast(res.erreur, 'bad');
    toast('Mot de passe changé : ' + c.pseudo + ' doit se reconnecter'); charger(); detail();
  });
  $('#fNom').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const res = await api('renommer', { id: choisi, pseudo: ev.target.pseudo.value });
    if (!res.ok) return toast(res.erreur, 'bad');
    choisi = res.id; toast('Renommé : il doit se reconnecter avec ce pseudo'); charger(); detail();
  });
  $('#cHote').addEventListener('change', async (ev) => {
    const res = await api('hote', { id: choisi, actif: ev.target.checked });
    if (!res.ok) return toast(res.erreur, 'bad');
    toast(ev.target.checked ? 'Ses notes comptent maintenant comme les tiennes' : 'Ses notes comptent de nouveau en invité'); charger();
  });
  // ce qu'on peut lui rendre s'il le demande: tout ce que son compte garde
  $('#bExport').addEventListener('click', async () => {
    const res = await api('donnees', { id: choisi });
    if (!res.ok) return toast(res.erreur || 'Impossible de lire ce compte', 'bad');
    const notes = (res.notes || []).map(n => ({ serie: titreSerie(n.serie), episode: n.episode || null, note: n.note }));
    telechargerJson(nomExport(c.pseudo), exportDonnees(res.donnees || {}, { pseudo: c.pseudo, notes }));
    toast('Données de ' + c.pseudo + ' téléchargées');
  });
  $('#bDeco').addEventListener('click', async () => {
    const res = await api('deconnecter', { id: choisi });
    if (!res.ok) return toast(res.erreur, 'bad');
    toast('Déconnecté de tous ses appareils'); charger(); detail();
  });
  // supprimer en deux temps, dans la page: le premier clic arme le bouton,
  // le second (dans les 6 s) supprime. Annuler, Echap ou le delai desarment.
  const bS = $('#bSuppr'), bG = $('#bGarder');
  let armeT = 0;
  const desarmer = () => { clearTimeout(armeT); bS.classList.remove('arme'); bS.textContent = 'Supprimer le compte'; bG.hidden = true; };
  bG.addEventListener('click', () => { desarmer(); bS.focus(); });
  bS.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') desarmer(); });
  bS.addEventListener('click', async () => {
    if (!bS.classList.contains('arme')){
      bS.classList.add('arme'); bS.textContent = 'Confirmer : supprimer « ' + c.pseudo + ' »'; bG.hidden = false;
      toast('Ses notes restent comptées. Une copie est gardée dans comptes/supprimes/.');
      armeT = setTimeout(desarmer, 6000);
      return;
    }
    desarmer();
    const res = await api('supprimer', { id: choisi });
    if (!res.ok) return toast(res.erreur, 'bad');
    toast('Compte supprimé'); choisi = null;
    $('#detail').innerHTML = '<div class="vide">Choisis un compte pour voir ce qu’il a regardé et noté.</div>'; charger();
  });
}
entrer().then(charger);
