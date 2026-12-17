# Netflox

Ta bibliothèque de séries, d'animes et de films, à regarder dans le navigateur comme sur une plateforme de streaming, mais avec tes propres fichiers.

- **Bibliothèque** : jaquettes, saisons, épisodes, reprise là où tu t'es arrêté, favoris, catégories, notes en étoiles et notes IMDb.
- **Lecteur vidéo** : sous-titres `.vtt` (sans fond, déplaçables à la souris), autres langues audio, passer le générique, épisode suivant automatique, aperçu au survol de la barre, raccourcis clavier.
- **Partage** : un lien pour regarder depuis le téléphone ou la télé sur la même box, ou depuis n'importe où via un tunnel Cloudflare.
- **Scans et documents** : lecteur de scans page par page (un clic zoome à 200 % là où tu vises, un second rend la page entière ; la molette tourne les pages, `Ctrl` + molette zoome, le clic droit passe en défilement et revient), PDF, Markdown et texte. Les EPUB, CBZ et CBR sont listés mais s'ouvrent dans une liseuse (aucun navigateur ne les affiche).
- **Edits** : un fil vertical façon téléphone, qui ne montre que les edits sans spoiler pour ce que tu as déjà vu. Il est rebattu à chaque ouverture et repart du premier. Le cœur range un edit dans tes **coups de cœur** : la pastille rose en haut du fil les rassemble, du plus récent au plus ancien.

## Démarrer

### Regarder sur cet ordinateur

Ouvre `index.html` dans Chrome (ou Edge / Opera), puis choisis ton dossier `videos/`. Le navigateur s'en souvient pour les fois suivantes.

Ou l'app **Netflox** (`app/target/release/Netflox.exe`, écrite en Rust) : la même page dans sa propre fenêtre, sans serveur ni partage. Elle tourne sur WebView2, le moteur de Chromium déjà installé avec Windows : un exe de quelques Mo au lieu d'un Chromium entier. Tu choisis ton dossier `videos/` une fois, puis il se rouvre tout seul ; RTX Video Super Resolution est allumée d'office. Au premier lancement, elle reprend ce que l'ancienne app gardait pour la page (edits vus, favoris…), sinon ce qu'en gardait Opera, Opera GX, Chrome ou Edge, lu sur une copie (`--sans-import` pour ne rien reprendre). Elle s'ouvre d'office sur ton compte d'hôte (celui coché « compte de l'hôte » dans `comptes.html`) : ce que tu y regardes part dans ce compte, et ce que tu as regardé par un lien de partage revient dans l'app (`--compte <pseudo>` pour en prendre un autre). `F11` plein écran, `F5` recharger, `F12` outils de développement ; le clic droit garde couper, copier, coller (sans les entrées de navigateur). Pour la refaire après avoir modifié `app/` : `cd app`, puis `cargo build --release` (Rust : [rustup.rs](https://rustup.rs)). Ce qui change dans `index.html` et `js/` y arrive sans rien refaire.

### Regarder depuis un autre appareil

Double-clique sur `partager.bat` (il te faut Python), ou lance `partager.bat local` / `partager.bat internet` pour sauter la question :

- **local** : un lien `http://192.168.x.x:8000` pour ton téléphone ou ta télé, sur la même box ;
- **internet** : un lien Cloudflare temporaire, valable tant que la fenêtre reste ouverte (il te faut `cloudflared` : `winget install --id Cloudflare.cloudflared`).

La fenêtre affiche le lien, le copie dans ton presse-papier, et dessine son QR code : scanne-le avec l'appareil photo de ton téléphone et Netflox s'ouvre. Tout en bas, une ligne en direct te dit combien d'appareils sont connectés, ce qui est en train d'être regardé et ce qui est parti.

Tes potes qui l'ouvrent peuvent noter les épisodes et, s'ils le veulent, créer un compte (pseudo + mot de passe de 8 caractères au moins) pour retrouver leur progression sur les liens suivants. Le lien ne donne accès qu'à la page, aux vidéos, images, sous-titres et pistes : jamais à tes fichiers de données (fiches des séries, comptes, notes).

En mode internet, tu n'as le lien qu'une fois vérifié joignable depuis internet : pas de lien mort envoyé à tes potes. Depuis le 15/12/2026, Cloudflare met plusieurs minutes à activer ses liens neufs (un bug de leur côté). La fenêtre attend 3 minutes ; si le lien n'est toujours pas actif, elle te le donne quand même, marqué « pas encore actif », et te prévient dès qu'il marche.

Sur ton téléphone, Netflox s'installe comme une application (« Ajouter à l'écran d'accueil »). Sans connexion, seule la page s'ouvre : la bibliothèque vient du partage.

L'adresse suit ce que tu as ouvert, sur le lien comme dans `index.html` ouvert directement : `#/mushoku-tensei` (la fiche), `#/mushoku-tensei/saison1/3` (l'épisode), `#/edits`, `#/edits/mushoku-tensei`, `#/series`, `#/recherche/…`. Colle-la ailleurs ou fais `F5` : elle rouvre le même endroit.

Pendant le partage, un épisode que tu ajoutes dans `videos/` apparaît sans relancer (l'index est refait toutes les 3 minutes). À chaque lancement, les fiches des séries, les notes des invités et les comptes sont copiés dans `sauvegardes-auto/` (les 60 dernières sont gardées). Ces copies sont sur le même disque que tes vidéos : pour une vraie sauvegarde, lance `outils/sauvegarder.py --vers <autre disque>` (voir Outils).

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
| Annoter les edits | Dans la bibliothèque, pour toi seul (l'hôte) : **Paramètres › Administration**, le bouton « Annoter » du fil d'edits, ou l'adresse `#/annoter`. Tu y dis, pour chaque edit, jusqu'à quel épisode il montre l'histoire (ou « aucun spoil », ou « la suite »). Le fil ne montre ensuite que ceux qui ne spoilent rien de ce que tu n'as pas vu (bouton « Spoilers » en haut à droite pour tout voir). Le son s'y règle comme dans le fil (jauge au-dessus du haut-parleur, `↑` `↓`), au même niveau. Marche aussi depuis le lien de partage, sur ton PC ou avec ton compte d'hôte. `annoter-edits.html` ne fait plus que renvoyer vers cet écran. |
| `Convertir-Video.bat` | Convertit n'importe quelle vidéo en MP4 lisible par le navigateur (ou en MKV pour archiver). Glisse-dépose des fichiers ou des dossiers dessus. |
| `outils/dedoublonner_sous_titres.py` | Repère les répliques affichées deux fois en même temps dans les `.vtt` (`--corriger` pour les fusionner ; les originaux vont dans `sauvegardes-sous-titres/`). Une phrase redite juste après n'est pas touchée. |
| `outils/sauvegarder.py` | Copie les fiches des séries (progression, notes, annotations des edits), les notes des invités et les comptes dans `sauvegardes-auto/`. `--vers E:\Sauvegardes\Netflox` les recopie sur un autre disque (les 60 dernières y sont gardées) ; `--edits` y ajoute les edits, qui n'existent nulle part ailleurs (seulement ce qui est nouveau, rien n'est jamais effacé là-bas). À mettre dans une tâche planifiée Windows pour que ça se fasse tout seul. |
| `outils/notes_imdb.py` | Remplit tout seul, à chaque lancement du partage, les notes IMDb des épisodes et des séries et les titres des nouveaux épisodes. Une nouvelle série est reconnue par son nom (vérifié chez TVmaze et dans la liste des épisodes d'IMDb). `--complet` refait tout, titres compris. |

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
- `python test/scripts/<nom>.py` : un scénario dans Chrome sans fenêtre (Playwright ; `ffmpeg` pour ceux qui fabriquent des vidéos). Chacun travaille sur une copie ou une fausse bibliothèque (ta vraie bibliothèque n'est pas touchée), et sort en erreur (code 1) au premier échec. `securite.py` pour le serveur de partage, `annoter_suite.py`, `spoilers.py`, `coups_de_coeur.py` et `edits_son_boucle.py` pour les edits, `scans_zoom.py` pour le lecteur de scans, `app_netflox.py` pour l'app (après `cargo build --release`).

## Crédits

Le lecteur des fichiers `.ts` utilise [mpegts.js](https://github.com/xqq/mpegts.js) (licence Apache 2.0, copie dans `assets/`).
