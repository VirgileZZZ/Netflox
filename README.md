# Netflox

Ma bibliothèque de séries et d'animes, à regarder dans le navigateur comme sur un site de streaming — mais avec mes propres fichiers.

- **Bibliothèque** : jaquettes, saisons, épisodes, reprise là où on s'est arrêté, favoris, catégories, notes en étoiles et notes IMDb.
- **Lecteur vidéo** : sous-titres `.vtt` (sans fond, déplaçables à la souris), autres langues audio, passer le générique, épisode suivant automatique, aperçu au survol de la barre, raccourcis clavier.
- **Partage** : un lien pour regarder depuis le téléphone ou la télé sur la même box, ou depuis n'importe où via un tunnel Cloudflare.
- **Scans et documents** : lecteur de scans page par page, PDF, Markdown et texte. Les EPUB, CBZ et CBR sont listés mais s'ouvrent dans une liseuse (aucun navigateur ne les affiche).
- **Edits** : un fil vertical façon téléphone, qui ne montre que les edits sans spoiler pour ce que tu as déjà vu.

## Démarrer

### Regarder sur cet ordinateur

Ouvrir `index.html` dans Chrome (ou Edge / Opera), puis choisir le dossier `videos/`. Le navigateur s'en souvient pour les fois suivantes.

Ou l'app **Netflox** (`app/dist/win-unpacked/Netflox.exe` ; le raccourci du menu Démarrer se crée à la main) : la même page dans sa propre fenêtre, sans serveur ni partage. Le dossier `videos/` se choisit une fois, puis se rouvre tout seul ; RTX Video Super Resolution est allumée d'office ; au premier lancement elle reprend ce que le navigateur gardait pour la page (edits vus, favoris…) : celui d'Opera, Opera GX, Chrome ou Edge qui en a le plus, lu sur une copie (`--sans-import` pour ne rien reprendre). Elle est d'office sur le compte de l'hôte (celui coché « compte de l'hôte » dans `comptes.html`) : ce qu'on y regarde part dans ce compte, et ce qu'il a appris sur un lien de partage revient dans l'app (`--compte <pseudo>` pour en prendre un autre). `F11` plein écran, `F5` recharger, `F12` outils de développement. Pour la refaire après une modification de `app/` : `cd app`, `npm install`, `npm run build` → `app/dist/win-unpacked/Netflox.exe`. Ce qui change dans `index.html` et `js/` y arrive sans rien refaire.

### Regarder depuis un autre appareil

Double-cliquer sur `partager.bat` (il faut Python) :

- **local** : un lien `http://192.168.x.x:8000` pour le téléphone ou la télé connectés à la même box ;
- **internet** : un lien Cloudflare temporaire, valable tant que la fenêtre reste ouverte (il faut `cloudflared`, sinon : `winget install --id Cloudflare.cloudflared`).

Ceux qui l'ouvrent peuvent noter les épisodes et, s'ils le veulent, créer un compte (pseudo + mot de passe de 8 caractères au moins) pour retrouver leur progression sur les liens suivants. Le lien ne donne accès qu'à la page, aux vidéos, images, sous-titres et pistes : jamais à tes fichiers de données (fiches des séries, comptes, notes).

En mode internet, le lien n'est affiché qu'une fois vérifié joignable depuis internet. Si Cloudflare tarde à le publier, le programme réessaie seul, puis le dit.

Sur téléphone, Netflox s'installe comme une application (« Ajouter à l'écran d'accueil »). Sans connexion, seule la page s'ouvre : la bibliothèque vient du partage.

L'adresse suit ce qui est ouvert, sur le lien comme dans `index.html` ouvert directement : `#/mushoku-tensei` (la fiche), `#/mushoku-tensei/saison1/3` (l'épisode), `#/edits`, `#/edits/mushoku-tensei`, `#/series`, `#/recherche/…`. Collée ailleurs ou après `F5`, elle rouvre le même endroit.

Pendant le partage, un épisode ajouté dans `videos/` apparaît sans relancer (l'index est refait toutes les 3 minutes). À chaque lancement, les fiches des séries, les notes des invités et les comptes sont copiés dans `sauvegardes-auto/` (les 60 dernières sont gardées). Ces copies sont sur le même disque que les vidéos : pour une vraie sauvegarde, `outils/sauvegarder.py --vers <autre disque>` (voir Outils).

## Ranger les fichiers

```
videos/
  nom-de-la-serie/
    nom-de-la-serie.jpg          ← la jaquette (facultatif)
    saison1/
      nom-de-la-serie_1.mp4
      nom-de-la-serie_2.mp4
      sous-titres/
        nom-de-la-serie_1.fr.vtt
        nom-de-la-serie_1.en.vtt
      audio/
        nom-de-la-serie_1.fr.m4a ← une autre langue, jouée à la place de celle de la vidéo
```

- Vidéos lisibles : `.mp4` (le mieux), `.webm`, `.ts` ; le `.mkv` ne passe pas dans un navigateur.
- Les sous-titres doivent être en `.vtt`, posés à côté : ceux qui sont dans le MP4 ne s'affichent pas dans Chrome.
- Pour plusieurs pistes de la même langue : `.fr.vtt`, `.fr2.vtt`…
- Les edits vont dans `videos/<série>/edits/`. Le dossier `EDITS/` à la racine n'est pas lu : c'est une zone de transit.

## Outils

| Fichier | À quoi ça sert |
| :--- | :--- |
| `comptes.html` | Les comptes de tes potes : ce qu'ils ont vu et noté, nouveau mot de passe, déconnexion, renommage, suppression. Pendant que `partager.bat` tourne, ouvre `http://127.0.0.1:<port>/comptes.html` sur ton PC (jamais accessible par le lien). |
| Annoter les edits | Dans la bibliothèque, pour l'hôte : **Paramètres › Administration**, le bouton « Annoter » du fil d'edits, ou l'adresse `#/annoter`. Dit, pour chaque edit, jusqu'à quel épisode il montre l'histoire (ou « aucun spoil », ou « la suite »). Le fil ne montre ensuite que ceux qui ne spoilent rien de ce que tu n'as pas vu (bouton « Spoilers » en haut à droite pour tout voir). Marche aussi depuis le lien de partage, sur la machine de l'hôte ou avec le compte de l'hôte. `annoter-edits.html` ne fait plus que renvoyer vers cet écran. |
| `Convertir-Video.bat` | Convertit n'importe quelle vidéo en MP4 lisible par le navigateur (ou en MKV pour archiver). Glisser-déposer des fichiers ou des dossiers dessus. |
| `outils/dedoublonner_sous_titres.py` | Repère les répliques affichées deux fois en même temps dans les `.vtt` (`--corriger` pour les fusionner ; les originaux vont dans `sauvegardes-sous-titres/`). Une phrase redite juste après n'est pas touchée. |
| `outils/sauvegarder.py` | Copie les fiches des séries (progression, notes, annotations des edits), les notes des invités et les comptes dans `sauvegardes-auto/`. `--vers E:\Sauvegardes\Netflox` les recopie sur un autre disque (les 60 dernières y sont gardées) ; `--edits` y ajoute les edits, qui n'existent nulle part ailleurs (seulement ce qui est nouveau, rien n'est jamais effacé là-bas). À mettre dans une tâche planifiée Windows. |
| `outils/notes_imdb.py` | Remplit les notes IMDb des épisodes (`--complet` pour les nouvelles séries et les titres). |

## Raccourcis du lecteur

| Touche | Action |
| :---: | :--- |
| `Espace` / `K` | Lecture / pause |
| `←` / `→` | 10 s en arrière / en avant (`Maj` : 60 s) |
| `↑` / `↓` | Volume |
| `M` | Couper le son |
| `F` | Plein écran |
| `N` | Épisode suivant |
| `<` / `>` | Ralentir / accélérer |
| `C` | Sous-titres : éteindre, ou rallumer les derniers |
| `0` … `9` | Aller à 0 %, 10 %… 90 % de l'épisode |
| `?` | Aide (touches et gestes) |
| `Échap` | Fermer un menu ouvert, puis quitter le plein écran, puis fermer le lecteur |

## Vérifier que tout marche

- `node outils/tests-algo-edits.js` : l'algorithme du fil d'edits (quelques secondes, sans navigateur).
- `python test/scripts/<nom>.py` : un scénario dans Chrome sans fenêtre (Playwright ; `ffmpeg` pour ceux qui fabriquent des vidéos). Chacun travaille sur une copie ou une fausse bibliothèque, et sort en erreur (code 1) au premier échec. `securite.py` pour le serveur de partage, `annoter_suite.py` et `spoilers.py` pour les edits, `app_electron.py` pour l'app.

## Crédits

Le lecteur des fichiers `.ts` utilise [mpegts.js](https://github.com/xqq/mpegts.js) (licence Apache 2.0, copie dans `assets/`).
