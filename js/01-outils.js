/* 01-outils.js
 *
 * Fonctions pures: formats, chemins, titres, tri, regroupement des scans.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */

"use strict";
/* La version de la page: la meme que celle du partage (VERSION, partager.py)
   et de l'app (app/Cargo.toml). L'app charge la page depuis le disque: un
   exe 1.0.1 peut afficher une page plus recente, les Parametres disent laquelle. */
const NETFLOX_VERSION = '1.1.0';
/* ==================================================================== */
/* ==== PURE LOGIC START ==== (fonctions pures, sans DOM ni état)       */
/* ==================================================================== */
const VIDEO_EXT  = ['mp4','m4v','webm','mov','mkv','ts','m2ts','avi','flv','ogv'];
const NATIVE_EXT = ['mp4','m4v','webm','mov','ogv'];
const TS_EXT     = ['ts','m2ts'];
const IMAGE_EXT  = ['jpg','jpeg','png','webp','avif','gif','bmp'];
const DOC_EXT    = ['pdf','epub','cbz','cbr','md','txt'];
const SKIP_DIR   = ['node_modules','.git','__pycache__','$recycle.bin','system volume information'];
/* Les dossiers de travail de Netflox, quand on choisit le dossier parent de
   videos/ (SERIES) plutot que videos/ lui-meme: la zone de transit EDITS, les
   sauvegardes, l'app... ne sont pas des series. Seulement a la racine choisie. */
const SKIP_RACINE = ['edits','sauvegardes-auto','sauvegardes-sous-titres','cache-affiches','cache-imdb','css','journaux',
                     'app','target','outils','reviews','test','src','icones','comptes','save du projet'];

function extOf(name){ const i = String(name).lastIndexOf('.'); return i < 1 ? '' : String(name).slice(i+1).toLowerCase(); }
function baseOf(name){ const i = String(name).lastIndexOf('.'); return i < 1 ? String(name) : String(name).slice(0,i); }
/* Ce qu'on range a cote des episodes plutot que dedans: les sous-titres, que
   le navigateur ne lit qu'en .vtt separe, et les autres langues, qu'il ne sait
   pas aller chercher dans un MP4 a plusieurs pistes. */
const DOSSIER_COTE = { 'sous-titres': 'sub', 'sous titres': 'sub', 'subs': 'sub',
                       'subtitles': 'sub', 'audio': 'aud', 'pistes': 'aud' };
/* le .vtt, et ce qui se convertit a la volee (voir versVtt, plus bas) */
const SUB_EXT = ['vtt','srt','ass','ssa'];
const AUD_EXT = ['m4a','mp3','aac','opus','ogg','wav'];
/**
 * Un fichier depose dans « sous-titres/ » ou « audio/ » sous une saison. Son
 * nom reprend celui de l'episode, suivi de la langue: game_3.fr.vtt se
 * rattache a game_3.mp4 de la meme saison.
 */
function coteGenre(p, name){
  const dirs = p.slice(0,-1);
  if (dirs.length < 2) return null;
  const genre = DOSSIER_COTE[String(dirs[dirs.length-1]).toLowerCase()];
  if (!genre) return null;
  const ext = extOf(name);
  if (!(genre === 'sub' ? SUB_EXT : AUD_EXT).includes(ext)) return null;
  // la langue, eventuellement regionale (pt-BR); un sous-titre sans langue
  // (game_3.vtt) est garde aussi, sous « und » — avant, il etait ignore sans un mot
  const m = baseOf(name).match(/^(.+)\.([A-Za-z]{2,3}\d?(?:-[A-Za-z]{2,4})?)$/);
  if (!m && genre !== 'sub') return null;
  return { genre, folder: dirs[0], seasonKey: dirs.slice(1,-1).join('/'),
           base: m ? m[1] : baseOf(name), lang: m ? m[2].toLowerCase() : 'und' };
}
function coteOf(p, name, f){
  const c = coteGenre(p, name);
  if (!c) return null;
  c.name = name; c.rel = p.join('/');
  c.size = (f && f.size) || 0; c.ref = f && f.ref;
  return c;
}
/**
 * Ce qu'un scan doit ramasser. Un .vtt ou un .m4a n'est reconnu par aucun
 * `kindOf`: sans cette porte, le scan les jetait avant que le rattachement
 * puisse les voir, et les menus langue et sous-titres restaient vides.
 * Le chemin arrive tel que l'explorateur le donne, racine comprise.
 */
function fichierUtile(parts){
  const name = parts[parts.length - 1];
  if (!name) return false;
  return !!kindOf(name) || !!coteGenre(stripRoot(parts), name);
}
function kindOf(name){
  const e = extOf(name);
  if (VIDEO_EXT.includes(e)) return 'video';
  if (IMAGE_EXT.includes(e)) return 'image';
  if (DOC_EXT.includes(e))   return 'doc';
  return null;
}
function playModeOf(name){
  const e = extOf(name);
  if (NATIVE_EXT.includes(e)) return 'native';
  if (TS_EXT.includes(e))     return 'ts';
  if (e === 'mkv')            return 'maybe';
  return 'no';
}
/* Un seul comparateur pour toute la page: localeCompare avec des options en
   refait un a chaque appel, et le scan trie des dizaines de milliers de noms. */
const COMPARATEUR = new Intl.Collator('fr', { numeric:true, sensitivity:'base' });
function naturalCompare(a,b){
  return COMPARATEUR.compare(String(a), String(b));
}
/** Retire le dossier racine choisi ("videos", "video"…) du chemin relatif. */
function stripRoot(parts){
  const p = parts.slice();
  while (p.length > 1 && /^videos?$/i.test(p[0])) p.shift();
  return p;
}
/* Étiquettes reconnues à la fin d'un nom de dossier, dans n'importe quel ordre.
   Les sous-titres des sources anime-sama sont incrustés dans l'image (aucune piste
   de sous-titres dans les fichiers), donc VOSTFR décrit bien la vidéo elle-même. */
const QUALITY_TAG = /^(\d{3,4}p|4k|uhd|hd|sd)$/i;
const LANG_TAGS = {
  vostfr:'VOSTFR', vosta:'VOSTA', vostf:'VOSTF', vost:'VOST', vo:'VO',
  vf:'VF', vfq:'VFQ', vff:'VFF', multi:'MULTI', dub:'DUB', sub:'SUB', raw:'RAW'
};
/* Sous-titres au choix, en .vtt a cote des episodes, plutot qu'incrustes dans
   l'image. Une etiquette a part: elle ne dit rien de la langue parlee, et
   splitTags s'arrete au premier mot inconnu — sans elle, un dossier
   « xxx-720p-vostfr-multisub » perdait aussi son 720p et son VOSTFR. */
const SUB_TAGS = { multisub:'MULTISUB', multisubs:'MULTISUB', msubs:'MULTISUB' };
/** "xxx-720p-vostfr" -> { name:"xxx", quality:"720p", lang:"VOSTFR" } */
function splitTags(folder){
  let name = String(folder), quality = null, lang = null, subs = null;
  for (let i = 0; i < 4; i++){
    const m = name.match(/[-_. ]([A-Za-z0-9]+)$/);
    if (!m) break;
    const tag = m[1], low = tag.toLowerCase();
    if (!quality && QUALITY_TAG.test(tag))      quality = /^(4k|uhd|hd|sd)$/i.test(tag) ? tag.toUpperCase() : low;
    else if (!lang && LANG_TAGS[low] !== undefined) lang = LANG_TAGS[low];
    else if (!subs && SUB_TAGS[low] !== undefined) subs = SUB_TAGS[low];
    else break;
    name = name.slice(0, m.index);
  }
  return { name, quality, lang, subs };
}
const KEEP_UP = new Set(['tv','ova','oav','ona','ln','sp','hs','jjk','ost','bd','vf','va','fr','en','jp','ii','iii','iv','vi','vii']);
const SMALL_W = new Set(['et','de','du','des','la','le','les','un','une','au','aux','the','of','and','a','no','ni','wa','ga','to','na','ka']);
function prettify(raw){
  const words = String(raw).replace(/[_.]+/g,' ').replace(/-+/g,' ').trim().split(/\s+/).filter(Boolean);
  return words.map((w,i)=>{
    const low = w.toLowerCase();
    if (KEEP_UP.has(low)) return low.toUpperCase();
    if (/^\d+$/.test(low)) return low;
    if (i > 0 && SMALL_W.has(low)) return low;
    return low.charAt(0).toUpperCase() + low.slice(1);
  }).join(' ');
}
function seasonLabel(raw){
  if (!raw) return 'Épisodes';
  const t = String(raw).toLowerCase().trim();
  let m = t.match(/^(?:saison|season|s)[ _-]?(\d+)(?:[ _-](\d+))?$/);
  if (m) return 'Saison ' + m[1] + (m[2] ? ' · Partie ' + m[2] : '');
  if (/^films?$/.test(t) || /^movies?$/.test(t)) return 'Films';
  if (/^(oav|ova|ona)s?$/.test(t)) return t.slice(0,3).toUpperCase();
  if (/^(ln|novels?|light[ _-]?novels?)$/.test(t)) return 'Light novel';
  if (/^scans?$/.test(t)) return 'Scans';
  if (/^(hs|hors[ _-]?serie|hors[ _-]?série)$/.test(t)) return 'Hors-série';
  if (/^(sp|specials?|speciaux|spéciaux)$/.test(t)) return 'Spéciaux';
  return prettify(raw);
}
/* Safari sur iPhone ignore video.volume: seuls les boutons du telephone
   reglent le son. Le lecteur et le fil d'edits le demandent tous les deux. */
const VOLUME_REGLABLE = (() => { const a = document.createElement('audio'); try { a.volume = .5; } catch(e){} return a.volume === .5; })();
/** Clé de tri d'une saison: [rang, partie]. Films/OAV/LN passent après les saisons. */
function seasonRank(raw){
  const t = String(raw || '').toLowerCase().trim();
  if (/^films?$|^movies?$/.test(t))        return [900, 0];
  if (/^(oav|ova|ona)s?$/.test(t))         return [910, 0];
  if (/^(sp|specials?|speciaux|spéciaux)$/.test(t)) return [920, 0];
  if (/^(hs|hors[ _-]?s[eé]rie)/.test(t))  return [930, 0];
  if (/^(ln|novel|light[ _-]?novel)/.test(t)) return [960, 0];
  if (/^scans?$/.test(t))                  return [970, 0];
  const m = t.match(/(\d+)(?:[ _.-](\d+))?/);
  if (!m) return [800, 0];
  return [parseInt(m[1],10), m[2] ? parseInt(m[2],10) : 0];
}
/** Numéro d'épisode déduit du nom de fichier. */
function episodeNumber(fileBase){
  const b = String(fileBase);
  /* Un chiffre apres la virgule: les speciaux s'intercalent en 23.5. Sans lui,
     « serie_23.5 » se lisait « .5 » et le special passait pour l'episode 5.
     Un seul chiffre: « serie.2023.12 » doit rester l'episode 12. */
  let m = b.match(/[_\-. ](\d{1,4}(?:\.\d)?)$/);
  if (m) return parseFloat(m[1]);
  m = b.match(/(?:^|[^a-z0-9])(?:ep?|episode|épisode)[ _.\-]?(\d{1,4})(?![0-9])/i);
  if (m) return parseInt(m[1],10);
  m = b.match(/(?:^|[^a-z0-9])s\d{1,2}e(\d{1,4})(?![0-9])/i);
  if (m) return parseInt(m[1],10);
  const nums = b.match(/\d{1,4}/g);
  if (nums) return parseInt(nums[nums.length-1],10);
  return null;
}
/** Titre lisible d'un épisode: on retire le nom de la série et le numéro. */
function episodeTitle(fileBase, animeFolder, ep){
  let s = String(fileBase);
  if (animeFolder){
    const re = new RegExp('^' + animeFolder.replace(/[.*+?^${}()|[\]\\]/g,'\\$&') + '[ _.\\-]*', 'i');
    s = s.replace(re, '');
  }
  s = s.replace(/^[ _.\-]+|[ _.\-]+$/g,'');
  if (ep != null) s = s.replace(new RegExp('^0*' + String(ep).replace('.', '\\.') + '$'), '');
  s = s.replace(/^[ _.\-]+|[ _.\-]+$/g,'');
  if (!s || /^\d+$/.test(s)) return ep != null ? 'Épisode ' + ep : prettify(fileBase);
  return prettify(s);
}
/** Numéro de tome déduit d'un nom de fichier ("… Volume-12" -> 12). */
function volumeNumber(base){
  const b = String(base);
  let m = b.match(/(?:volumes?|vol|tomes?|tomo|books?|livres?|t)[ _.\-–—#]*(\d{1,3})(?![0-9])/i);
  if (m) return parseInt(m[1],10);
  m = b.match(/(?:^|[^0-9])(\d{1,3})\s*$/);
  if (m) return parseInt(m[1],10);
  return null;
}
/**
 * Range les documents d'une série en collections (Light novel, Scans…),
 * chaque collection groupant les tomes et leurs formats disponibles.
 */
function groupDocs(docs){
  const groups = new Map();
  for (const d of docs){
    if (!groups.has(d.group)){
      groups.set(d.group, {
        key: d.group,
        label: d.group ? seasonLabel(d.group) : 'Documents',
        vols: new Map(), loose: [], formats: new Set()
      });
    }
    const g = groups.get(d.group);
    g.formats.add(d.ext);
    if (d.vol == null){ g.loose.push(d); continue; }
    if (!g.vols.has(d.vol)) g.vols.set(d.vol, { vol: d.vol, title: 'Tome ' + d.vol, byExt: {} });
    const v = g.vols.get(d.vol);
    if (!v.byExt[d.ext] || d.size > v.byExt[d.ext].size) v.byExt[d.ext] = d;
  }
  const rank = (e) => { const i = DOC_EXT.indexOf(e); return i < 0 ? 99 : i; };
  return [...groups.values()].map(g => ({
    key: g.key, label: g.label,
    formats: [...g.formats].sort((a,b) => rank(a) - rank(b) || naturalCompare(a,b)),
    volumes: [...g.vols.values()].sort((a,b) => a.vol - b.vol),
    loose: g.loose.sort((a,b) => naturalCompare(a.name, b.name))
  })).sort((a,b) => naturalCompare(a.label, b.label));
}
/* --------------------------------------------------------- scans ---- */
/* Un dossier d'images sous une série est un chapitre; le dossier qui les
   contient est la collection. Il faut au moins quelques pages pour qu'un
   dossier compte comme chapitre, sinon une simple capture d'écran suffirait. */
const MIN_PAGES = 3;

/** Numéro de chapitre déduit d'un nom de dossier ("Chapter 10.5" -> 10.5). */
function chapterNumber(name){
  const s = String(name);
  let m = s.match(/(?:chapitres?|chapters?|chap|ch|tomes?|vol|episodes?|ep)[ _.\-#]*(\d{1,4}(?:[.,]\d+)?)/i);
  if (m) return parseFloat(m[1].replace(',', '.'));
  m = s.match(/(\d{1,4}(?:[.,]\d+)?)\s*$/);
  if (m) return parseFloat(m[1].replace(',', '.'));
  return null;
}
/**
 * Range les images d'une série en collections de chapitres.
 * Marque au passage les images utilisées, pour qu'elles ne soient pas
 * candidates comme jaquette de la série.
 */
function groupScans(images){
  const byDir = new Map();
  for (const img of images){
    const dirs = img.dirs || [];
    if (!dirs.length) continue;                        // image à la racine de la série
    const key = dirs.join('/');
    if (!byDir.has(key)) byDir.set(key, []);
    byDir.get(key).push(img);
  }
  const groups = new Map();
  for (const key of [...byDir.keys()].sort(naturalCompare)){
    const pages = byDir.get(key);
    if (pages.length < MIN_PAGES) continue;
    pages.forEach(p => { p.inChapter = true; });
    const parts = key.split('/');
    const gKey  = parts[0];
    const cKey  = parts.slice(1).join('/');
    if (!groups.has(gKey)) groups.set(gKey, { key: gKey, label: seasonLabel(gKey), chapters: [] });
    const num = chapterNumber(cKey || gKey);
    groups.get(gKey).chapters.push({
      key: cKey, num,
      title: num != null ? 'Chapitre ' + num : prettify(cKey || gKey),
      pages: pages.slice().sort((x,y) => naturalCompare(x.name, y.name))
    });
  }
  return [...groups.values()].map(g => {
    g.chapters.sort((x,y) => (x.num == null ? 1e9 : x.num) - (y.num == null ? 1e9 : y.num) || naturalCompare(x.key, y.key));
    g.pageCount = g.chapters.reduce((n,c) => n + c.pages.length, 0);
    return g;
  }).sort((x,y) => naturalCompare(x.label, y.label));
}

/* `profondeur`: 0 pour un dossier pose directement dans le dossier choisi. */
function shouldSkipDir(name, profondeur){
  const n = String(name).toLowerCase();
  return SKIP_DIR.includes(n) || n === 'assets' || n === 'js' ||
         (profondeur === 0 && SKIP_RACINE.includes(n));
}
/** Choisit la meilleure image comme jaquette. */
function pickArt(images, animeFolder){
  if (!images || !images.length) return null;
  const key = String(animeFolder||'').toLowerCase();
  const score = (img) => {
    const b = baseOf(img.name).toLowerCase();
    let s = 0;
    if (/^(cover|poster|folder|affiche|banner|art|thumb|show)$/.test(b)) s += 6;
    if (key && b === key) s += 5;
    if (key && (key.includes(b) || b.includes(key))) s += 3;
    return s;
  };
  // l'image la plus proche de la racine de la série la représente le mieux
  return images.slice().sort(
    (a,b) => (a.depth||0) - (b.depth||0) || score(b) - score(a) || naturalCompare(a.name,b.name)
  )[0];
}
/* ------------------------------------------- sous-titres .srt et .ass ---
 * Le navigateur ne lit que le .vtt. Un .srt ou un .ass pose a cote d'un
 * episode (sans .vtt de la meme langue) est converti a la volee, en memoire:
 * rien n'est ecrit sur le disque. Les memes repliques servent a la recherche
 * dans les dialogues (20-dialogues.js), quel que soit le format.
 */
const SUB_EXT_CONVERTIS = ['srt','ass','ssa'];
/** « 00:01:02,500 », « 0:01:02.50 » (centiemes de l'ASS), « 01:02.500 » -> secondes. */
function lireTemps(s){
  const m = String(s).trim().match(/^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$/);
  if (!m) return NaN;
  return (+m[1] || 0) * 3600 + (+m[2]) * 60 + (+m[3]) + (m[4] ? parseFloat('0.' + m[4]) : 0);
}
function tempsVtt(sec){
  const ms = Math.max(0, Math.round(sec * 1000));
  const h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60;
  const p = (n, l) => String(n).padStart(l, '0');
  return p(h, 2) + ':' + p(m, 2) + ':' + p(s, 2) + '.' + p(ms % 1000, 3);
}
/* Le texte d'une replique tel que <track> l'accepte: les balises i, b et u
   restent, le reste (couleurs, positions {\an8}) part. */
function texteVtt(t){
  return String(t).replace(/\{\\[^}]*\}/g, '')
    .replace(/<(?!\/?[ibu]>)[^>]*>/gi, '')
    .replace(/&(?![a-z]+;|#\d+;)/gi, '&amp;')
    .replace(/-->/g, '→').trim();
}
/**
 * Les repliques d'un fichier de sous-titres: [{ s, e, t }], s et e en
 * secondes, t le texte (balises i/b/u comprises, une ligne par retour).
 * VTT et SRT partagent la meme forme de blocs; l'ASS range ses repliques en
 * colonnes, sous [Events], dans l'ordre que donne sa ligne « Format: ».
 */
function repliquesDe(texte, ext){
  // « \r\r\n » (un fichier passe deux fois par Windows) compte pour un seul retour
  const brut = String(texte || '').replace(/^\uFEFF/, '').replace(/\r+\n|\r/g, '\n');
  const out = [];
  if (ext === 'ass' || ext === 'ssa'){
    let dansEvents = false, cols = null;
    for (const ligne of brut.split('\n')){
      const l = ligne.trim();
      if (/^\[.*\]$/.test(l)){ dansEvents = /^\[events\]$/i.test(l); continue; }
      if (!dansEvents) continue;
      if (/^format\s*:/i.test(l)){ cols = l.slice(l.indexOf(':') + 1).split(',').map(c => c.trim().toLowerCase()); continue; }
      if (!/^dialogue\s*:/i.test(l)) continue;
      const c = cols || ['layer','start','end','style','name','marginl','marginr','marginv','effect','text'];
      const champs = l.slice(l.indexOf(':') + 1).split(',');
      const iTexte = c.indexOf('text');
      if (iTexte < 0 || champs.length < c.length) continue;
      const v = (nom) => (champs[c.indexOf(nom)] || '').trim();
      const tx = champs.slice(iTexte).join(',');
      if (/\{[^}]*\\p[1-9]/.test(tx)) continue;          // un dessin vectoriel, pas une replique
      const s = lireTemps(v('start')), e = lireTemps(v('end'));
      const t = tx.replace(/\{[^}]*\}/g, '').replace(/\\N/gi, '\n').replace(/\\h/g, '\u00a0')
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').trim();
      if (isFinite(s) && isFinite(e) && t) out.push({ s, e, t });
    }
    return out.sort((x, y) => x.s - y.s);
  }
  const TEMPS = /^\s*((?:\d+:)?\d{1,2}:\d{1,2}(?:[.,]\d{1,3})?)\s*-->\s*((?:\d+:)?\d{1,2}:\d{1,2}(?:[.,]\d{1,3})?)/;
  for (const bloc of brut.split(/\n[ \t]*\n/)){
    const lignes = bloc.split('\n');
    const i = lignes.findIndex(l => TEMPS.test(l));
    if (i < 0) continue;
    const m = lignes[i].match(TEMPS);
    const s = lireTemps(m[1]), e = lireTemps(m[2]);
    const t = texteVtt(lignes.slice(i + 1).join('\n'));
    if (isFinite(s) && isFinite(e) && t) out.push({ s, e, t });
  }
  return out;
}
/** Un fichier de sous-titres en .vtt, quel que soit son format d'origine. */
function versVtt(texte, ext){
  if (ext === 'vtt') return String(texte || '');
  return 'WEBVTT\n\n' + repliquesDe(texte, ext)
    .map(c => tempsVtt(c.s) + ' --> ' + tempsVtt(c.e) + '\n' + c.t).join('\n\n') + '\n';
}
/* Les octets d'un sous-titre en texte: UTF-8, UTF-16 (souvent l'ASS), ou le
   Windows-1252 des vieux .srt — lu en UTF-8, « réveille » devenait « r?veille ». */
function decoderSousTitres(buf){
  const o = new Uint8Array(buf);
  if (o[0] === 0xFF && o[1] === 0xFE) return new TextDecoder('utf-16le').decode(o);
  if (o[0] === 0xFE && o[1] === 0xFF) return new TextDecoder('utf-16be').decode(o);
  try { return new TextDecoder('utf-8', { fatal: true }).decode(o); }
  catch(e){ return new TextDecoder('windows-1252').decode(o); }
}
/** Le texte d'une replique a lire ou a chercher: sans balise ni entite. */
function texteNu(t){
  return String(t).replace(/<[^>]*>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
}

/* « Telecharger mes donnees »: tout ce que le compte garde, en clair (titres
   des series, dates lisibles) et, sous « brut », tel quel pour le reprendre.
   d: les cles du compte (pg., fav., sc., rd., edstats...). o.titreEpisode(rel)
   donne le vrai titre quand on le connait; o.notes: [{serie, episode, note}].
   Sert au site (chaque invite, pour lui) et a comptes.html (l'hote). */
function exportDonnees(d, o){
  o = o || {};
  const iso = (ms) => (ms > 0 ? new Date(ms).toISOString() : null);
  const titreDe = (k) => { try { return prettify(splitTags(k).name) || k; } catch(e){ return k; } };
  const naturel = (a, b) => a.localeCompare(b, 'fr', { numeric: true });
  const series = new Map(), serie = (cle) => {
    if (!series.has(cle)) series.set(cle, { serie: titreDe(cle), dossier: cle, episodes: [], scans: [], livres: [] });
    return series.get(cle);
  };
  let vus = 0, enCours = 0;
  const favoris = [], coeurs = [];
  for (const k of Object.keys(d).sort(naturel)){
    const v = d[k];
    if (!v || typeof v !== 'object') continue;
    if (k.startsWith('pg.')){
      const rel = k.slice(3), t = Math.round(+v.t || 0);
      serie(rel.split('/')[0]).episodes.push({
        fichier: rel, titre: (o.titreEpisode && o.titreEpisode(rel)) || null, vu: !!v.done,
        position_s: t, duree_s: Math.round(+v.d || 0), dernier_visionnage: iso(+v.at || 0) });
      if (v.done) vus++; else if (t > 20) enCours++;
    } else if (k.startsWith('sc.')){
      const spec = k.slice(3);
      serie(spec.split('|')[0]).scans.push({ chapitre: spec.split('|').slice(1).join(' › '), page: (+v.p || 0) + 1, lu_le: iso(+v.at || 0) });
    } else if (k.startsWith('rd.')){
      const rel = k.slice(3);
      const l = { fichier: rel, avancement_pct: Math.round(100 * (+v.p || 0)), lu_le: iso(+v.at || 0) };
      if (v.page > 0) l.page = Math.floor(v.page);
      serie(rel.split('/')[0]).livres.push(l);
    } else if (k.startsWith('fav.') && v.on){
      favoris.push({ serie: titreDe(k.slice(4)), dossier: k.slice(4), depuis: iso(+v.at || 0) });
    }
  }
  const ed = d.edstats && typeof d.edstats === 'object' ? d.edstats : {};
  for (const rel of Object.keys(ed).sort(naturel)){
    const s = ed[rel];
    if (s && typeof s === 'object' && s.j === 1) coeurs.push({ edit: rel, serie: titreDe(rel.split('/')[0]), le: iso(+s.jt || 0) });
  }
  const liste = [...series.values()].sort((a, b) => naturel(a.serie, b.serie));
  for (const s of liste){
    for (const champ of ['scans', 'livres']) if (!s[champ].length) delete s[champ];
    if (!s.episodes.length) delete s.episodes;
  }
  return {
    format: 'netflox-donnees', version: 1, exporte_le: new Date().toISOString(),
    compte: o.pseudo || null,
    resume: { episodes_vus: vus, episodes_en_cours: enCours, series: liste.length,
              favoris: favoris.length, notes: (o.notes || []).length, coups_de_coeur: coeurs.length },
    series: liste, favoris, notes: o.notes || [], coups_de_coeur_edits: coeurs,
    reglages: d.reglages && typeof d.reglages === 'object' ? d.reglages : {},
    brut: d,
  };
}
/** Propose le fichier au telechargement (un lien a[download] sur un blob). */
function telechargerJson(nom, objet){
  const url = URL.createObjectURL(new Blob([JSON.stringify(objet, null, 2)], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url; a.download = nom; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
/** « netflox-donnees-pseudo-2026-12-18.json »: sans caractere que Windows refuse. */
function nomExport(pseudo){
  const p = String(pseudo || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '');
  return 'netflox-donnees' + (p ? '-' + p.toLowerCase() : '') + '-' + new Date().toISOString().slice(0, 10) + '.json';
}
