# Comment Netflox est construit

Ce fichier explique qui charge quoi, dans quel ordre, et où vivent les données. Le [README](README.md) dit comment s'en servir ; ici, c'est pour qui veut changer le code.

## Trois façons d'ouvrir la même page

Il n'y a qu'une page, `index.html`. Elle tourne de trois façons, sans rien changer à son code :

| Comment | Adresse | D'où viennent les fichiers |
| :--- | :--- | :--- |
| Double-clic sur `index.html` | `file:///…/index.html` | Le dossier `videos/` que tu choisis (File System Access API), retrouvé d'une fois sur l'autre. |
| L'app Netflox (`app/`, Rust) | `file:///…/index.html` dans WebView2 | Pareil, plus ce que l'app ajoute (voir plus bas). |
| Un lien de partage (`partager.bat`) | `http://192.168.x.x:8000` ou `https://….trycloudflare.com` | Le serveur `outils/partager.py`, qui sert la page, l'index de la bibliothèque et les médias. |

La page sait où elle est par `S.mode` : `'fs'` pour un dossier ouvert, `'http'` pour un lien de partage.

## Pourquoi des scripts classiques, et pas des modules

Une page ouverte en `file://` ne peut pas charger de module ES : le navigateur y voit une autre origine et refuse. Les fichiers de `js/` sont donc des scripts classiques, chargés dans l'ordre par `index.html`, qui partagent une seule portée globale. Une fonction de `07-rendu.js` appelle une fonction de `21-bilan.js` sans import ; quand l'ordre ne le garantit pas, l'appel est gardé par `typeof f === 'function'`.

Pas d'outil de build non plus : ce qui est sur le disque est ce qui tourne. `outils/versionner.py` ajoute à chaque `<script>` et `<link>` un `?v=<empreinte>` (les 10 premiers caractères du SHA-1 du fichier), pour qu'un navigateur ne garde jamais un vieux script après une modification. À relancer après chaque changement dans `js/` ou `css/`.

## L'ordre de chargement

`css/jetons.css` (couleurs, rayons, ombres, typo de base), puis `css/netflox.css` (toute la mise en page), puis `js/00-tete.js` dans `<head>` : il choisit entre l'écran de chargement et l'accueil avant le premier affichage, pour éviter un flash.

En bas de `<body>`, dans cet ordre :

| Fichier | Rôle |
| :--- | :--- |
| `01-outils.js` | Fonctions pures : formats, chemins, titres, tri, sous-titres (`.vtt`, `.srt`, `.ass`), export des données. |
| `02-algo-edits.js` | L'algorithme du fil d'edits (attrait, priorité, placement). Testé par `outils/tests-algo-edits.js`. |
| `03-etat.js` | L'état `S` et le stockage du navigateur (`store`), les messages (`toast`). |
| `04-dossier.js` | Choisir le dossier, le retrouver ; la bibliothèque hors ligne. |
| `05-scan.js` | Parcourir le dossier et en tirer la bibliothèque. |
| `06-accompagnement.js` | Les `bibliotheque.json` de chaque série : lecture, fusion, écriture ; la source d'un média. |
| `07-rendu.js` | Le rendu général et l'accueil. |
| `08-partage.js` | Adopter une bibliothèque reçue par un lien de partage. |
| `09-fiches.js` | La fiche d'une série, les listes, la recherche, les filtres. |
| `10-vignettes.js` | Jaquettes et vignettes d'épisodes. |
| `11-documents.js` | PDF, EPUB, CBZ, textes. |
| `12-lecteur-scans.js` | Le lecteur de scans (sens manga, zoom, défilement). |
| `13-fil-edits.js` | Le fil des edits. |
| `14-lecteur.js` | Le lecteur vidéo. |
| `15-demarrage.js` | Le démarrage : un dossier voisin, puis un dossier déjà autorisé. |
| `16-compte.js` | Le compte léger (pseudo, mot de passe, avatar) et sa synchronisation. |
| `17-reglages.js` | Le panneau des paramètres. |
| `18-retour.js` | Le bouton retour et les adresses (`#/serie/saison1/3`). |
| `19-annoter.js` | Annoter les edits (jusqu'à quel épisode chacun spoile). |
| `20-dialogues.js` | La recherche dans les dialogues. |
| `21-bilan.js` | « Ton année ». |
| `22-hors-ligne.js` | Télécharger des épisodes pour les regarder sans réseau. |
| `23-app.js` | Ce que l'app ajoute : partage d'un clic, mises à jour, installation. Ne fait rien hors de l'app. |

`comptes.html` charge `css/jetons.css` et `js/comptes.js` : la gestion des comptes, réservée à l'hôte, servie seulement à ce PC.

## Où vivent les données

**Dans le navigateur** (propres à chaque navigateur, et à l'app, qui a son propre profil) :

- `localStorage`, clés préfixées `ad2.` (par `store` dans `03-etat.js`) : progression `pg.<chemin>` → `{t, d, done, at}`, scans `sc.<série>`, lectures `rd.<chemin>`, favoris `fav.<série>`, le journal de « Ton année » `bilan.AAAA-MM.<appareil>`, l'avatar, les réglages, le volume…
- IndexedDB : la poignée du dossier choisi, pour le retrouver sans le redemander.
- Le stockage privé (OPFS), dossier `netflox-hors-ligne` : les épisodes téléchargés pour le hors-ligne, avec leur liste dans `localStorage`.
- Le cache du service worker (`sw.js`) : le code de la page, sur un lien de partage, pour qu'elle s'ouvre même sans réseau.

**Dans le dossier de la bibliothèque** (à côté des vidéos, et sauvegardé) :

- `videos/<série>/bibliotheque.json` : la fiche de la série. Catégories, favori, notes (les tiennes et celles d'IMDb), titres des épisodes, génériques à passer, progression de l'hôte, annotations et coups de cœur des edits, et ce que les outils calculent : le volume de chaque edit (`gains_edits`) et les edits en double (`doublons_edits`). L'écriture fusionne avec ce qui est sur le disque : un champ que la page ne connaît pas n'est jamais effacé.
- `videos/<série>/notes-invites.json` : les notes de tes potes, à part (ils n'écrivent jamais dans la fiche).
- `comptes/<sha256 du pseudo>.json` : un compte (sel et empreinte du mot de passe, sessions, et les mêmes clés que `localStorage` côté données).
- `bibliotheque-index.json` : l'index que le partage fabrique pour les invités. Regénéré à chaque lancement et toutes les 3 minutes : ne jamais l'effacer à la main pendant un partage (les invités verraient l'accueil et croiraient leurs données perdues).
- `journaux/` : ce que fait le partage (`partage-<date>.log`, `erreurs.log`), et `partage-actif.json` quand l'app l'a lancé.
- `sauvegardes-auto/` : les copies faites à chaque lancement du partage.

Rien de tout ça n'est jamais servi par le lien de partage : le serveur ne sert que la page, `js/`, `css/`, `icones/`, `assets/` et, sous `videos/`, ce qui se regarde ou se lit (voir `autorise()` dans `partager.py`).

**Dans le profil Windows**, pour l'app : `%APPDATA%\Netflox\` garde `netflox.json` (le dossier du projet, le compte choisi, la place de la fenêtre, les réglages des mises à jour), `netflox.log`, et le profil WebView2. Installée, l'app vit dans `%LOCALAPPDATA%\Programs\Netflox\`.

## Le serveur de partage

`outils/partager.py` est un seul fichier, en Python standard (Pillow en option pour des jaquettes légères). Au lancement : notes IMDb (`notes_imdb.py`), index de la bibliothèque, sauvegarde, puis un serveur HTTP sur la box (`local`) ou derrière un tunnel Cloudflare (`internet`). En fond, il refait l'index toutes les 3 minutes et mesure le son des nouveaux edits (`mesurer_edits.py`).

La sécurité tient en quelques règles, testées par `test/scripts/securite.py` : une liste blanche de ce qui est servi, chaque morceau de chemin vérifié, les comptes et l'administration (`/__admin/*`) seulement depuis ce PC et avec la clé du lien « Comptes », une politique de contenu (`script-src 'self'`, donc aucun gestionnaire `onclick=` dans le HTML).

## L'app

`app/` est un exe Rust d'environ 1,5 Mo qui ouvre la vraie page du projet dans WebView2. Il n'a pas de copie de la page : ce qui change dans `js/` arrive tel quel dans l'app.

| Fichier | Rôle |
| :--- | :--- |
| `main.rs` | La fenêtre, le script injecté avant la page (`window.netfloxApp`), le canal page ↔ app, la fermeture propre. |
| `compte.rs` | Le compte de l'hôte, lu et écrit dans le même `comptes/<id>.json` que le partage, avec les mêmes règles de fusion. |
| `reprise.rs` | Au premier lancement, reprendre ce que gardaient l'ancienne app ou le navigateur. |
| `appli.rs` | Le partage lancé d'un clic (sans fenêtre console) et l'installation pour l'utilisateur. |
| `maj.rs` | Les mises à jour depuis les releases GitHub, vérifiées par leur empreinte SHA-256. |
| `journal.rs` | `netflox.log`. |

La page parle à l'app par `window.netfloxApp` : `compte.lire()` et `etat()` sont des lectures synchrones (une requête vers `http://netflox.localhost/`, protégée par un jeton du lancement), `compte.sauver()` et `agir()` partent par `postMessage`. L'app répond plus tard par l'événement `netflox-app` de `window`.

## Les tests

`python test/lancer.py` lance tout : les tests unitaires Python (`test/unitaires/`), l'algorithme des edits, puis les scénarios de `test/scripts/` dans Chrome sans fenêtre. Ceux de la liste « isolés » travaillent sur une fausse bibliothèque dans un dossier temporaire ; `--vraie` ajoute ceux qui lisent la tienne. `app_netflox.py` et `app_outils.py` pilotent l'app, fenêtre hors de l'écran (`--essai`).

Avant chaque commit, `outils/garde_fou.py` refuse une adresse mail, un chemin personnel, un fichier de données ou un secret : le dépôt est public. Pour l'activer : `git config core.hooksPath outils/hooks`.
