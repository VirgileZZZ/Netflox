# Netflox

Ta bibliothèque de séries, d'animes et de films, à regarder dans le navigateur comme sur une plateforme de streaming, mais avec tes propres fichiers.

- **Bibliothèque** : jaquettes, saisons, épisodes, reprise là où tu t'es arrêté, favoris, catégories, notes en étoiles et notes IMDb. Une pastille « Nouvel ép. » signale les épisodes arrivés depuis ton dernier passage, et la fiche d'une série montre ses notes IMDb en carte de chaleur, saison par épisode.
- **Recherche** : séries, catégories et épisodes, avec les fautes de frappe pardonnées (« tu voulais dire… »). Elle cherche aussi **dans les dialogues** : tape une réplique, tu tombes sur la scène à la seconde près.
- **Lecteur vidéo** : sous-titres `.vtt`, `.srt` ou `.ass` (sans fond, déplaçables à la souris), autres langues audio, passer le générique, épisode suivant automatique, aperçu au survol de la barre, raccourcis clavier.
- **Anti-spoiler** : pour les épisodes que tu n'as pas encore vus, miniatures floutées, titres et notes cachés (chacun se coupe dans les Paramètres).
- **Ton année** : tes heures devant tes séries, mois par mois, ta série la plus vue, ton plus gros jour, et une image à envoyer aux potes (Paramètres › Ton année, ou `#/bilan`). En décembre et en janvier, elle s'annonce sur l'accueil.
- **Partage** : un lien pour regarder depuis le téléphone ou la télé sur la même box, ou depuis n'importe où via un tunnel Cloudflare. Sur le lien internet, un épisode se **télécharge** pour être regardé sans réseau (train, avion), avec ses sous-titres (le navigateur ne le permet qu'en https : pas sur le lien de la box). Le menu d'un épisode (clic droit, ou appui long au doigt) propose aussi **Télécharger l'épisode** : un vrai fichier MP4 pour l'appareil (Fichiers sur iPhone), avec les sous-titres rangés dedans comme des pistes à allumer, pas incrustés dans l'image, et la VF quand elle vit à côté. Le partage l'assemble sans réencoder (ffmpeg) ; un gros épisode met un moment, la page te prévient quand il est prêt.
- **Comptes** : tes potes gardent leur progression d'un lien à l'autre, choisissent une jaquette comme avatar, et peuvent télécharger toutes leurs données dans un fichier.
- **Scans et documents** : lecteur de scans page par page (un clic zoome à 200 % là où tu vises, un second rend la page entière ; la molette tourne les pages, `Ctrl` + molette zoome, le clic droit passe en défilement et revient). Un manga se lit de droite à gauche tout seul, un webtoon ou une BD de gauche à droite ; le bouton « Manga » / « Classique » change le sens, retenu pour chaque série. Aussi PDF, Markdown et texte. Les EPUB, CBZ et CBR sont listés mais s'ouvrent dans une liseuse (aucun navigateur ne les affiche).
- **Edits** : un fil vertical façon téléphone, qui ne montre que les edits sans spoiler pour ce que tu as déjà vu. Il est rebattu à chaque ouverture et repart du premier ; un aller-retour (la fiche d'une œuvre, tes coups de cœur, l'écran Annoter, puis Retour) te rend le même fil à la même place. Le cœur range un edit dans tes **coups de cœur** : la pastille rose en haut du fil les rassemble, du plus récent au plus ancien. Ceux de l'hôte le suivent partout (l'app, Opera, le lien) : ils sont gardés dans la fiche de la série. Un film ou un OAV vu ne débloque que ses propres edits, jamais ceux de la série. Le son de chaque edit est mesuré tout seul (voir `outils/mesurer_edits.py`), pour qu'ils sonnent tous au même niveau ; `+` et `−` le règlent au clavier, `↑` `↓` changent d'edit. Le même edit en deux exemplaires (réencodé, recadré) est repéré, et Annoter les montre côte à côte.
- **Affichage** : un réglage « Noir pur » pour les écrans OLED, et des jaquettes à la taille de ton écran (légères sur un téléphone, nettes sur une télé).

## Démarrer

### Regarder sur cet ordinateur

Ouvre `index.html` dans Chrome (ou Edge / Opera), puis choisis ton dossier `videos/`. Le navigateur s'en souvient pour les fois suivantes.

Ou l'app **Netflox** (`app/target/release/Netflox.exe`, écrite en Rust) : la même page dans sa propre fenêtre, sans serveur ni partage. Elle tourne sur WebView2, le moteur de Chromium déjà installé avec Windows : un exe de quelques Mo au lieu d'un Chromium entier.

- **Au lancement** : tu choisis ton dossier `videos/` une fois, puis il se rouvre tout seul ; RTX Video Super Resolution est allumée d'office. Au premier lancement, elle reprend ce que l'ancienne app gardait pour la page (edits vus, favoris…), sinon ce qu'en gardait Opera, Opera GX, Chrome ou Edge, lu sur une copie (`--sans-import` pour ne rien reprendre).
- **Ton compte** : elle s'ouvre d'office sur ton compte d'hôte (celui coché « compte de l'hôte » dans `comptes.html`) : ce que tu y regardes part dans ce compte, et ce que tu as regardé par un lien de partage revient dans l'app (`--compte <pseudo>` pour en prendre un autre).
- **Raccourcis** : `F11` plein écran (`Échap` en sort), `F5` recharger, `Alt` + `←` / `→` précédent et suivant, `Ctrl` + molette zoom, `F12` outils de développement ; le clic droit garde couper, copier, coller (sans les entrées de navigateur).
- **Partager** : le bouton en haut lance le partage sans fenêtre console. Tu choisis « Sur ta box » ou « Sur internet » (avec un code d'accès si tu veux), puis le lien et son QR code s'affichent dans la page ; le partage s'arrête d'un clic, et quand tu fermes l'app.
- **Mises à jour** : dans **Paramètres › L'app Netflox**, l'app regarde deux fois par jour sur GitHub s'il y a une nouvelle version et te la propose. Un clic la télécharge, vérifie son empreinte, la pose et relance Netflox. Rien ne s'installe sans ton clic, et une version construite avec `cargo` n'est jamais remplacée : elle renvoie vers GitHub.
- **Installer sur ce PC** : l'app se copie dans `%LOCALAPPDATA%\Programs\Netflox`, avec un raccourci dans le menu Démarrer et une désinstallation propre depuis les Paramètres de Windows, sans droits d'administrateur ; ta bibliothèque et tes réglages ne bougent pas. L'exe n'est pas signé : à son premier lancement depuis internet, SmartScreen demande une confirmation (« Informations complémentaires », puis « Exécuter quand même »).
- **En cas de souci** : l'app l'écrit dans `%APPDATA%\Netflox\netflox.log` (version, moteur WebView2, compte, erreurs) ; sans WebView2, elle le dit et propose de l'installer.
- **La refaire** après avoir modifié `app/` : `cd app`, puis `cargo build --release --locked` (Rust 1.82 ou plus : [rustup.rs](https://rustup.rs)). Ce qui change dans `index.html` et `js/` y arrive sans rien refaire.

### Regarder depuis un autre appareil

Depuis l'app, le bouton **Partager** fait tout (voir plus haut). Sinon, double-clique sur `partager.bat` (il te faut Python 3.8 ou plus ; `py -m pip install -r requirements.txt` pour des jaquettes légères en 4G), ou lance `partager.bat local` / `partager.bat internet` pour sauter la question (`--sans-imdb` en plus pour démarrer sans passer par IMDb) :

- **local** : un lien `http://192.168.x.x:8000` pour ton téléphone ou ta télé, sur la même box ;
- **internet** : un lien Cloudflare temporaire, valable tant que la fenêtre reste ouverte (il te faut `cloudflared` : `winget install --id Cloudflare.cloudflared`).

La fenêtre affiche le lien, le copie dans ton presse-papier, et dessine son QR code : scanne-le avec l'appareil photo de ton téléphone et Netflox s'ouvre. Tout en bas, une ligne en direct te dit combien d'appareils sont connectés, ce qui est en train d'être regardé et ce qui est parti.

Tes potes qui l'ouvrent peuvent noter les épisodes et, s'ils le veulent, créer un compte (pseudo + mot de passe de 8 caractères au moins) pour retrouver leur progression sur les liens suivants. Le lien ne donne accès qu'à la page, aux vidéos, images, sous-titres et pistes : jamais à tes fichiers de données (fiches des séries, comptes, notes).

En mode internet, tu n'as le lien qu'une fois vérifié joignable depuis internet : pas de lien mort envoyé à tes potes. Depuis le 15/12/2026, Cloudflare met plusieurs minutes à activer ses liens neufs (un bug de leur côté). La fenêtre attend 3 minutes ; si le lien n'est toujours pas actif, elle te le donne quand même, marqué « pas encore actif », et te prévient dès qu'il marche. Ensuite, elle revérifie le lien toutes les 5 minutes et te dit s'il ne répond plus. Si le tunnel tombe (coupure, mise en veille), elle en rouvre un, sans jamais arrêter le partage : après quelques essais, un toutes les 3 minutes, seulement quand internet répond. Ce qui s'est passé (démarrage, liens, coupures, erreurs) est noté dans `journaux/partage-<date>.log`, et le détail d'une erreur dans `journaux/erreurs.log`.

Sur ton téléphone, Netflox s'installe comme une application (« Ajouter à l'écran d'accueil »). Sans connexion, la page s'ouvre sur les épisodes que tu as téléchargés (bouton « Télécharger » sur la page d'un épisode) ; le reste attend le partage. Paramètres › Tes données montre la place prise et efface tout d'un coup.

L'adresse suit ce que tu as ouvert, sur le lien comme dans `index.html` ouvert directement : `#/mushoku-tensei` (la fiche), `#/mushoku-tensei/saison1/3` (l'épisode), `#/edits`, `#/edits/mushoku-tensei`, `#/series`, `#/recherche/…`. Colle-la ailleurs ou fais `F5` : elle rouvre le même endroit.

Pendant le partage, un épisode que tu ajoutes dans `videos/` apparaît sans relancer (l'index est refait toutes les 3 minutes) ; une vidéo encore en cours d'écriture (conversion, copie, téléchargement) attend d'être finie. Les vignettes des épisodes sont faites une fois par le serveur (ffmpeg), plutôt que par chaque téléphone. À chaque lancement, les fiches des séries, les notes des invités et les comptes sont copiés dans `sauvegardes-auto/`, avec l'empreinte de chaque fichier (les 60 dernières sont gardées, plus une par semaine sur trois mois ; rien de neuf, pas de copie en double). Une fiche qui a perdu plus de la moitié de son poids depuis la copie d'avant est signalée. Ces copies sont sur le même disque que tes vidéos : pour une vraie sauvegarde, lance `outils/sauvegarder.py --vers <autre disque>` (voir Outils) ; la fenêtre du partage te rappelle depuis quand tu ne l'as pas fait.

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
- Les sous-titres se posent à côté, en `.vtt` (le mieux), `.srt` ou `.ass` (convertis à la volée) : ceux qui sont dans le MP4 ne s'affichent pas dans Chrome.
- Pour plusieurs pistes de la même langue : `.fr.vtt`, `.fr2.vtt`…
- Les edits vont dans `videos/<série>/edits/`. Le dossier `EDITS/` à la racine n'est pas lu : c'est une zone de transit.

## Outils

| Fichier | À quoi ça sert |
| :--- | :--- |
| `comptes.html` | Les comptes de tes potes : ce qu'ils ont vu et noté, nouveau mot de passe, déconnexion, renommage, suppression. Pendant que `partager.bat` tourne, ouvre `http://127.0.0.1:<port>/comptes.html` sur ton PC (jamais accessible par le lien). |
| Annoter les edits | Dans la bibliothèque, pour toi seul (l'hôte) : **Paramètres › Administration**, le bouton « Annoter » du fil d'edits, ou l'adresse `#/annoter`. Tu y dis, pour chaque edit, jusqu'à quel épisode il montre l'histoire (ou « aucun spoil », ou « la suite »). Le fil ne montre ensuite que ceux qui ne spoilent rien de ce que tu n'as pas vu (bouton « Spoilers » en haut à droite pour tout voir). Le son s'y règle comme dans le fil (jauge au-dessus du haut-parleur, `+` `−`, ou `↑` `↓` ici), au même niveau. Le menu « Voir » rassemble aussi les edits dont l'épisode a disparu (renommé ou supprimé : à réannoter) et ceux que le navigateur ne lit pas (à convertir). Retirer une annotation propose « Annuler » quelques secondes. Marche aussi depuis le lien de partage, sur ton PC ou avec ton compte d'hôte. `annoter-edits.html` ne fait plus que renvoyer vers cet écran. |
| `Convertir-Video.bat` | Convertit n'importe quelle vidéo en MP4 lisible par le navigateur (ou en MKV pour archiver). Glisse-dépose des fichiers ou des dossiers dessus (un dossier plutôt qu'un fichier dont le nom contient `&`). L'encodage se fait sous un nom de travail que le partage n'affiche pas. « Remplacer la source » vérifie la durée (à 2 s près) et les pistes, met la sortie en place, puis envoie l'original à la Corbeille ; notes, génériques, annotations et progression suivent le nouveau nom. Le code de sortie donne le nombre d'échecs. |
| `outils/renommer_cles.py` | Un fichier a changé de nom (`ancien` `nouveau`, `--essai` pour voir) : ses notes, génériques, titres, annotations d'edits, votes des invités et la progression des comptes le suivent. Convertir-Video l'appelle tout seul. |
| `outils/dedoublonner_sous_titres.py` | Repère les répliques affichées deux fois en même temps dans les `.vtt` (`--corriger` pour les fusionner ; les originaux vont dans `sauvegardes-sous-titres/` ; `--serie <dossier>` pour une seule série). Une phrase redite juste après n'est pas touchée. |
| `outils/sauvegarder.py` | Copie les fiches des séries (progression, notes, annotations des edits), les notes des invités et les comptes dans `sauvegardes-auto/`. `--vers E:\Sauvegardes\Netflox` les recopie sur un autre disque (même rotation qu'ici), relit chaque copie et la compare à son empreinte, et y ajoute les séries reconnues par les notes IMDb et les réglages de l'app ; `--edits` y ajoute les edits, qui n'existent nulle part ailleurs, `--lectures` les scans, romans et documents, `--pistes` les sous-titres et pistes audio (seulement ce qui est nouveau, rien n'est jamais effacé là-bas). `--lister` montre les sauvegardes ; `--restaurer <dossier> --essai` montre ce qu'une sauvegarde remettrait, puis sans `--essai` le fait, après une copie de l'état actuel. Code de sortie 1 au moindre souci : à mettre dans une tâche planifiée Windows pour que ça se fasse tout seul. |
| `outils/mesurer_edits.py` | Mesure le volume de chaque edit (ffmpeg, norme EBU R128) et l'écrit dans la fiche de la série (`gains_edits`) : le fil baisse les plus forts au même niveau que les autres. Le partage le lance tout seul, en fond, au démarrage et quand un nouvel épisode arrive ; seuls les edits nouveaux ou modifiés sont mesurés. Il prend aussi l'empreinte de quelques images de chaque edit, pour repérer les doublons (`doublons_edits`). `--tout` remesure tout, `--serie <dossier>` une seule série. |
| `outils/notes_imdb.py` | Remplit tout seul, à chaque lancement du partage, les notes IMDb des épisodes et des séries et les titres des nouveaux épisodes (pris chez TVmaze quand c'est sûr, sinon chez IMDb). Une nouvelle série est reconnue par son nom (vérifié chez TVmaze et dans la liste des épisodes d'IMDb). Rien de neuf depuis la dernière fois : il ne relit rien. Un téléchargement coupé reprend là où il s'était arrêté, et un fichier arrivé abîmé ne remplace jamais le bon. `--complet` refait tout, titres compris. |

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

Pour les tests, `py -m pip install -r requirements-dev.txt` puis `py -m playwright install chrome` (il te faut aussi `ffmpeg` et Node).

- `python test/lancer.py` : tout d'un coup, avec un résumé à la fin (quelques minutes). `python test/lancer.py edits` ne lance que les tests dont le nom contient « edits » ; `--exe=<chemin>` essaie un autre exe de l'app.
- `python -m unittest discover -s test/unitaires` : les outils Python (lecture de cloudflared, index, sauvegardes, tables IMDb, QR code…), en moins d'une seconde, sans navigateur ni réseau.
- `node outils/tests-algo-edits.js` : l'algorithme du fil d'edits (quelques secondes, sans navigateur).
- `python test/scripts/<nom>.py` : un scénario dans Chrome sans fenêtre (Playwright). Ceux que lance `test/lancer.py` travaillent sur une copie ou une fausse bibliothèque, et sortent en erreur (code 1) au premier échec : `securite.py` pour le serveur de partage, `sauvegardes_isole.py` pour les sauvegardes, `convertir_isole.py` pour Convertir-Video, `lecteurs_isole.py` pour les lecteurs vidéo, scans et documents, `edits_isole.py`, `annoter_suite.py`, `spoilers.py` et `coups_de_coeur.py` pour les edits, `ux_isole.py` pour l'interface, `scans_zoom.py` pour le lecteur de scans, `app_netflox.py` et `app_outils.py` pour l'app (après `cargo build --release`), `idees_isole.py` pour les fonctions récentes (dialogues, Ton année, hors-ligne, avatar…), `telecharger_isole.py` pour « Télécharger l'épisode » (le MP4 et ses pistes, vérifiés par ffprobe), `mobile_isole.py` pour le téléphone (dix écrans, de 280 px à l'iPad, deux iPhone à encoche ; chevauchements, textes coupés, cibles trop petites, rien sous l'encoche). D'autres lisent ta vraie bibliothèque (sans y écrire, mais en refaisant son index) : `python test/lancer.py --vraie` les lance, et refuse tant qu'un partage tourne. `test/sondes/` garde des explorations ponctuelles, pas des tests.
- Sur GitHub, chaque envoi relance le garde-fou, la syntaxe des scripts, ces tests sans navigateur, le serveur, les sauvegardes, la compilation et les tests de l'app (`.github/workflows/tests.yml`).
- `outils/garde_fou.py` refuse un commit qui contiendrait une adresse mail, un chemin personnel, un fichier de données ou un secret (le dépôt est public). Pour qu'il passe avant chaque commit : `git config core.hooksPath outils/hooks`.

Pour comprendre comment tout ça tient ensemble (ordre des scripts, où vivent les données, l'app) : [ARCHITECTURE.md](ARCHITECTURE.md). In English: [README.en.md](README.en.md).

## Crédits

Le lecteur des fichiers `.ts` utilise [mpegts.js](https://github.com/xqq/mpegts.js) (licence Apache 2.0, copie dans `assets/`).
