# -*- coding: utf-8 -*-
"""Tient a jour les notes IMDb des episodes, toute seule.

IMDb ferme sa porte aux robots — une requete sur une page d'episodes repond 403
— mais publie chaque jour les memes chiffres en clair sur datasets.imdbws.com.
On y prend deux tables:

    title.ratings.tsv.gz     ~8 Mo    la note de chaque titre
    title.episode.tsv.gz    ~52 Mo    a quel (saison, numero) correspond un titre
    title.basics.tsv.gz    ~220 Mo    les noms, pour identifier une serie

La grosse des trois ne sert qu'une fois par serie: on en garde le plan dans
cache-imdb/episodes.json. Un lancement ordinaire ne telecharge donc que les
8 Mo des notes, et rien du tout si le fichier n'a pas bouge depuis la veille.
Un episode 16 apparu depuis la derniere fois suffit a redemander le plan.

Ce qui est ecrit, dans le bibliotheque.json de chaque serie:

    notes_episodes_imdb    seulement si la case est vide
    titres_episodes        seulement si la case est vide, et en mode complet

Ce qui n'est jamais touche: une note deja ecrite, quoi qu'IMDb en dise
aujourd'hui — un episode special ou une correction a la main valent mieux
qu'une correspondance automatique — notes_episodes, qui sont tes notes a toi,
et tout le reste du fichier, relu et reecrit tel quel.

    python outils/notes_imdb.py              tourne vite, notes seulement
    python outils/notes_imdb.py --complet    identifie les nouvelles series
                                             et remplit les titres manquants
"""
import contextlib
import difflib
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import zlib
import urllib.error
import urllib.parse
import urllib.request

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache-imdb")
ACCOMPAGNEMENT = "bibliotheque.json"
DOSSIERS_MEDIA = ("videos", "video")
VIDEO_EXT = {"mp4", "m4v", "webm", "mov", "mkv", "ts", "m2ts", "avi", "flv", "ogv"}
HORS_EPISODES = {"edits", "edit", "amv", "amvs"}     # la meme liste que partager.HORS_EPISODES
SANS_VIDEOS = {"scan", "scans"}                     # des dizaines de milliers de pages: pas un episode dedans

# 06.12: les etiquettes qu'un nom de dossier porte en plus du titre, pour la
# recherche IMDb et pour l'affichage du partage (partager.titre_lisible)
ETIQUETTES = re.compile(r"[-_ .]?(?:2160p|1080p|720p|576p|480p|4k|uhd|hdr10|hdr|dv|x265|x264|h265|h264|hevc|10bits?|"
                        r"bluray|bdrip|web-?dl|webrip|vostfr|vostf|vf|vo|multi-?subs?|multi|dual-?audio)(?=$|[-_ .])", re.I)


def nom_propre(dossier):
    """« mushoku-tensei-1080p-vostfr-multisub » -> « mushoku tensei »."""
    t = dossier
    while True:
        u = ETIQUETTES.sub(" ", t)
        if u == t:
            break
        t = u
    return re.sub(r"[-_. ]+", " ", t).strip() or dossier

_CURL = shutil.which("curl")

BASE = "https://datasets.imdbws.com/"
NOTES = "title.ratings.tsv.gz"
EPISODES = "title.episode.tsv.gz"
NOMS = "title.basics.tsv.gz"

# Passe ce delai sans rien redemander: IMDb ne publie qu'une fois par jour, et
# on lance le serveur bien plus souvent que ca.
FRAICHEUR = 20 * 3600

# Un titre que la note doit depasser pour etre consideree comme differente.
# Les notes bougent au dixieme; en dessous ce n'est que du bruit d'arrondi.
ECART = 0.051

SAISON = re.compile(r"^saison\s*(\d+)$", re.I)
NUMERO = re.compile(r"_(\d+)\.[a-z0-9]+$", re.I)
# IMDb nomme « Episode #4.15 » un episode sans titre annonce: un bouche-trou
# qui vaut moins que le « Episode 15 » que la page sait deja ecrire.
BOUCHE_TROU = re.compile(r"^(?:episode|épisode)\s*#?\s*\d+(?:[.\-x]\d+)?$", re.I)


# --------------------------------------------------------------- outils ----

def couleur(txt, code):
    return "\033[%sm%s\033[0m" % (code, txt)


def normaliser(s):
    """Un nom reduit a l'os, pour comparer « Re:Zero » et « re zero »."""
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def saison_episode(rel):
    """« saison4/re-zero_15.mp4 » -> (4, 15). None des que le doute s'installe:
    un film, un hors-serie ou un nom qui ne dit pas son numero n'a pas de place
    dans une grille de saisons, et lui en inventer une serait pire que rien."""
    parts = rel.split("/")
    if len(parts) < 2:
        return None
    s = SAISON.match(parts[0])
    n = NUMERO.search(parts[-1])
    return (int(s.group(1)), int(n.group(1))) if s and n else None


def dossier_videos():
    for nom in DOSSIERS_MEDIA:
        chemin = os.path.join(RACINE, nom)
        if os.path.isdir(chemin):
            return chemin
    return None


def episodes_locaux(dossier_serie):
    """Les chemins relatifs des episodes d'une serie, edits exclus."""
    out = []
    for base, dirs, fichiers in os.walk(dossier_serie):
        dirs[:] = [d for d in dirs if d.lower() not in HORS_EPISODES and d.lower() not in SANS_VIDEOS]
        for f in fichiers:
            ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
            if ext in VIDEO_EXT:
                rel = os.path.relpath(os.path.join(base, f), dossier_serie)
                out.append(rel.replace(os.sep, "/"))
    return sorted(out)


# ---------------------------------------------------------- le cache ------

def lire_json(chemin, defaut):
    try:
        with io.open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defaut


def ecrire_json(chemin, donnees):
    """Comme partager._ecrire: un temporaire propre a ce processus et a ce
    fil, pousse sur le disque, puis mis en place d'un coup. Une coupure de
    courant ne laisse pas une fiche vide, et deux mises a jour en meme temps
    ne se marchent plus dessus."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (chemin, os.getpid(), threading.get_ident())
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(donnees, ensure_ascii=False, indent=2))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, chemin)


# Le partage (partager.py) ecrit aussi dans les bibliotheque.json pendant
# qu'il tourne — une note, un generique, un edit annote. Il passe ici son
# verrou, pris le temps de relire la fiche et de la reecrire.
VERROU_FICHES = None


def ecrire_cles(chemin, cles, base):
    """Pose ces cles dans la fiche relue a l'instant, sous le verrou du partage:
    ce que l'hote y a ecrit pendant le calcul reste. Une fiche devenue
    illisible entre-temps n'est pas remplacee."""
    with (VERROU_FICHES or contextlib.nullcontext()):
        frais = lire_json(chemin, None)
        if frais is None and os.path.exists(chemin):
            return False
        if not isinstance(frais, dict):
            frais = dict(base)
        frais.update(cles)
        ecrire_json(chemin, frais)
    return True


def _par_curl(url, depuis, tmp):
    """Telecharge avec curl. Renvoie (code HTTP, Last-Modified) ou leve.

    Pourquoi curl et pas urllib: sur une machine ou un antivirus s'interpose, le
    certificat qu'il presente est signe par une autorite ajoutee au magasin de
    Windows. curl s'y fie, OpenSSL — donc Python — la refuse et ne telecharge
    plus rien. curl est livre avec Windows depuis la 10, il fait donc l'affaire
    partout ou ce script tourne."""
    entetes = tmp + ".head"
    # pas de duree maximale (220 Mo sous 3 Mbit/s depassaient 10 min et
    # repartaient de zero): on abandonne seulement une connexion qui ne
    # s'etablit pas ou qui tombe sous 20 Ko/s pendant 45 s, et un morceau deja
    # recu (.part) est repris la ou il s'etait arrete
    cmd = [_CURL, "-sS", "-L", "--connect-timeout", "15", "--speed-limit", "20000", "--speed-time", "45",
           "-o", tmp, "-D", entetes, "-w", "%{http_code}", "-A", "bibliotheque/1.0"]
    if os.path.isfile(tmp) and os.path.getsize(tmp) > 0:
        cmd += ["-C", "-"]
    if depuis:
        cmd += ["-H", "If-Modified-Since: " + depuis]
    cmd.append(url)
    code = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    date = None
    try:
        with io.open(entetes, encoding="utf-8", errors="replace") as f:
            for ligne in f:
                if ligne.lower().startswith("last-modified:"):
                    date = ligne.split(":", 1)[1].strip()
    except Exception:
        pass
    finally:
        try:
            os.remove(entetes)
        except OSError:
            pass
    return int(code or 0), date


def _par_urllib(url, depuis, tmp):
    req = urllib.request.Request(url, headers={"User-Agent": "bibliotheque/1.0"})
    if depuis:
        req.add_header("If-Modified-Since", depuis)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            with open(tmp, "wb") as f:
                while True:
                    bloc = r.read(1 << 20)
                    if not bloc:
                        break
                    f.write(bloc)
            return r.status, r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None
        raise


def gzip_entier(chemin):
    """Le fichier est-il une table IMDb entiere ? (en-tete « tconst », et le
    controle de fin du gzip, qui ne se verifie qu'en lisant jusqu'au bout)"""
    try:
        with gzip.open(chemin, "rb") as f:
            if not f.readline().startswith(b"tconst\t"):
                return False
            while f.read(1 << 24):
                pass
        return True
    except (OSError, EOFError, ValueError, zlib.error):
        return False


def telecharger(nom, log):
    """Rapporte le fichier, ou la copie locale si IMDb dit qu'elle est a jour.

    Le cache retient la date annoncee par le serveur; on la lui repropose et il
    repond 304 sans rien envoyer quand rien n'a bouge. Renvoie le chemin local,
    ou None si le reseau n'a pas repondu et qu'on n'a rien en reserve."""
    dest = os.path.join(CACHE, nom)
    meta = lire_json(os.path.join(CACHE, "meta.json"), {})
    dispo = os.path.exists(dest)

    if dispo and time.time() - meta.get(nom + ":vu", 0) < FRAICHEUR:
        return dest                              # regarde il y a moins d'un jour

    os.makedirs(CACHE, exist_ok=True)
    tmp = dest + ".part"
    prendre = _par_curl if _CURL else _par_urllib
    try:
        code, date = prendre(BASE + nom, meta.get(nom) if dispo else None, tmp)
    except Exception as e:
        log("%s : %s" % (nom, e))
        return dest if dispo else None

    if code == 304:
        log("%s : deja a jour" % nom)
        try:
            os.remove(tmp)
        except OSError:
            pass
    elif code in (200, 206) and os.path.getsize(tmp) > 0:
        if not gzip_entier(tmp):
            # coupe en route, ou repris sur un fichier qui avait change: le
            # bon cache reste, et le morceau part (le prochain essai repart de zero)
            log("%s : arrive abime, l'ancien est garde" % nom)
            try:
                os.remove(tmp)
            except OSError:
                pass
            return dest if dispo else None
        log("%s : %.0f Mo recuperes" % (nom, os.path.getsize(tmp) / 1048576.0))
        os.replace(tmp, dest)
        if date:
            meta[nom] = date
    else:
        log("%s : reponse %s" % (nom, code))
        try:
            os.remove(tmp)
        except OSError:
            pass
        return dest if dispo else None

    meta[nom + ":vu"] = time.time()
    ecrire_json(os.path.join(CACHE, "meta.json"), meta)
    return dest


# ------------------------------------------------------- les tables -------

def charger_notes(chemin, garder=None):
    """{ tconst : (note, nombre de votes) } — les votes servent a departager.
    Avec garder (un ensemble de tconst), seulement ceux-la: 1,5 million de
    lignes en memoire a chaque passe, pour quelques milliers d'utiles."""
    notes = {}
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        next(f, None)
        for ligne in f:
            if garder is not None and ligne[:ligne.find("\t")] not in garder:
                continue
            c = ligne.rstrip("\n").split("\t")
            if len(c) >= 3:
                try:
                    notes[c[0]] = (float(c[1]), int(c[2]))
                except ValueError:
                    pass
    return notes


def note_de(notes, tconst):
    v = notes.get(tconst)
    return v[0] if v else None


def plan_episodes(chemin, parents):
    """{ tconst de la serie : { "saison.numero" : tconst de l'episode } }"""
    plan = {}
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        next(f, None)
        for ligne in f:
            c = ligne.rstrip("\n").split("\t")
            if len(c) < 4 or c[1] not in parents:
                continue
            if not c[2].isdigit() or not c[3].isdigit():
                continue
            plan.setdefault(c[1], {})["%s.%s" % (c[2], c[3])] = c[0]
    return plan


def index_series(chemin, notes):
    """Toutes les series notees, rangees par nom normalise."""
    index = {}
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        next(f, None)
        for ligne in f:
            c = ligne.split("\t")
            if len(c) < 6 or c[1] not in ("tvSeries", "tvMiniSeries") or c[0] not in notes:
                continue
            fiche = (c[0], c[2], notes[c[0]][0], notes[c[0]][1])
            for brut in {normaliser(c[2]), normaliser(c[3])}:
                if brut:
                    index.setdefault(brut, []).append(fiche)
    return index


# ------------------------------------------------------- le travail -------

MAX_CANDIDATS = 25
# Monte quand la facon de reconnaitre change: les dossiers deja essayes en vain
# sont alors retentes une fois, sans attendre la semaine.
ESSAIS_VERSION = 2

def a_identifier(videos, series):
    """Les dossiers qui portent des episodes mais n'ont pas encore de fiche."""
    out = {}
    for dossier in sorted(os.listdir(videos)):
        chemin = os.path.join(videos, dossier)
        if dossier in series or not os.path.isdir(chemin):
            continue
        eps = episodes_locaux(chemin)
        if not eps:
            continue                              # que des edits: rien a noter
        # Des films, sans saison: aucune grille d'episodes ou les ranger, et la
        # seule preuve restante — la note de l'oeuvre — ne vaut rien ici. Le
        # Hobbit, note 7,7 (la moyenne de ses films), etait sorti « The Vampire
        # Diaries ». Leurs notes se posent a la main, film par film.
        if not any(saison_episode(r) for r in eps):
            continue

        # « mushoku-tensei-720p-vostfr-multisub » -> « mushoku tensei »
        out[dossier] = normaliser(nom_propre(dossier))
    return out


def candidats_series(chemin_noms, manquantes, notes, exacts=None):
    """Pour chaque dossier, les fiches IMDb qui pourraient etre la sienne.

    On ratisse large, exprès. Un dossier ne porte presque jamais le titre exact:
    « frieren » pour « Frieren: Beyond Journey's End », « rick et morty » pour
    « Rick and Morty », « parasite » pour « Parasyte: The Maxim », et parfois une
    faute de frappe franche comme « invicible ». Quatre filets, donc: le nom
    exact, les titres qui commencent par lui, ceux dont le premier mot est le
    meme, et enfin la simple ressemblance.

    Etre trop genereux ici ne coute rien: c'est trancher() qui decide, et il ne
    retient un candidat que si les notes de ses episodes retombent sur celles
    deja inscrites. Etre trop avare, en revanche, laisse la serie de cote."""
    index = index_series(chemin_noms, notes)
    cles = list(index)
    debuts = {}
    for cle in cles:
        debuts.setdefault(cle.split(" ", 1)[0], []).append(cle)

    lots = {}
    for dossier, nom in manquantes.items():
        if exacts is not None:                    # celles qui portent exactement ce nom
            exacts[dossier] = {f[0] for f in index.get(nom, [])}
        premier = nom.split(" ", 1)[0]
        proches = set()
        proches.update(cle for cle in cles
                       if cle == nom or cle.startswith(nom + " ") or nom.startswith(cle + " "))
        proches.update(debuts.get(premier, []))
        proches.update(difflib.get_close_matches(nom, cles, n=6, cutoff=0.7))
        for mot in difflib.get_close_matches(premier, list(debuts), n=3, cutoff=0.8):
            proches.update(debuts[mot])

        lot = [f for cle in proches for f in index[cle]]
        # les mieux votes d'abord: une serie qu'on regarde n'est pas une obscurite
        lot.sort(key=lambda f: -f[3])
        vus, garde = set(), []
        for f in lot:
            if f[0] not in vus:
                vus.add(f[0])
                garde.append(f)
        lots[dossier] = garde[:MAX_CANDIDATS]
    return lots


# Une note relevee il y a des semaines a pu glisser; au-dela c'est une autre serie.
TOLERANCE_EMPREINTE = 0.4
MIN_EMPREINTE = 5


def trancher(manquantes, lots, series, plan, notes, videos, log, exacts=None, tvmaze=None):
    """Choisit la fiche de chaque dossier, ou n'en choisit aucune.

    Deux preuves possibles, dans cet ordre:

      - l'empreinte. Les notes d'episodes deja inscrites sont une signature: si
        les notes IMDb d'une fiche retombent dessus episode par episode, c'est
        elle. Aucune autre serie ne peut y arriver par hasard.
      - a defaut — un dossier tout neuf n'a aucune note a comparer — la note de
        la serie elle-meme, si elle ne designe qu'un seul candidat.
      - sinon, le nom: une seule fiche qui porte exactement le nom du dossier
        (ou que TVmaze donne pour ce nom), et dont la grille d'IMDb contient
        tous les episodes du dossier. Ou, si IMDb n'a pas encore la liste des
        episodes d'une serie toute neuve, le meme nom exact ET la meme fiche
        chez TVmaze: deux sources qui s'accordent. Avant, un dossier tout neuf
        restait « a identifier a la main » a chaque lancement.

    Sans preuve on ne decide rien et on le dit. Une note posee sur la mauvaise
    serie serait bien pire qu'une case vide: elle ne se verrait pas."""
    retenus = 0
    for dossier in sorted(manquantes):
        sc = lire_json(os.path.join(videos, dossier, ACCOMPAGNEMENT), {})
        stock = sc.get("notes_episodes_imdb") or {}
        attendue = sc.get("note_imdb")

        scores = []
        for tconst, titre, note, votes in lots.get(dossier, []):
            grille = plan.get(tconst, {})
            bons = compares = 0
            for rel, val in stock.items():
                se = saison_episode(rel)
                r = note_de(notes, grille.get("%d.%d" % se)) if se else None
                if r is None:
                    continue
                compares += 1
                if abs(r - val) < TOLERANCE_EMPREINTE:
                    bons += 1
            scores.append((bons, compares, tconst, titre, note))
        scores.sort(reverse=True)

        choix = None
        if scores and scores[0][0] >= MIN_EMPREINTE and scores[0][0] >= scores[0][1] * 0.8:
            second = scores[1][0] if len(scores) > 1 else 0
            if scores[0][0] > second:
                choix = scores[0][2:4]
                preuve = "%d/%d episodes concordent" % (scores[0][0], scores[0][1])
        if choix is None and attendue is not None:
            sur = [f for f in lots.get(dossier, []) if abs(f[2] - attendue) < ECART]
            if len(sur) == 1:
                choix = (sur[0][0], sur[0][1])
                preuve = "note de la serie"
        if choix is None and not stock and attendue is None:
            choix, preuve = par_le_nom(dossier, lots.get(dossier, []), plan, videos,
                                       (exacts or {}).get(dossier, set()), (tvmaze or {}).get(dossier))
        if choix:
            series[dossier] = {"tconst": choix[0], "titre": choix[1]}
            log("identifiee : %-38s %-11s %s  (%s)"
                % (dossier[:38], choix[0], choix[1][:34], preuve))
            retenus += 1
        else:
            n = len(lots.get(dossier, []))
            log(couleur("a la main :", "93") + " %-38s %s"
                % (dossier[:38], "%d fiche(s) possible(s), aucune ne se confirme" % n
                   if n else "aucune fiche trouvee"))
    return retenus


def par_le_nom(dossier, lot, plan, videos, exacts, tv):
    """(tconst, titre), preuve — ou (None, None). Voir trancher()."""
    locaux = [se for se in (saison_episode(r) for r in episodes_locaux(os.path.join(videos, dossier))) if se]
    if not locaux:
        return None, None

    def couvre(tc):
        grille = plan.get(tc) or {}
        return all("%d.%d" % se in grille for se in locaux)

    nommes = [f for f in lot if f[0] in exacts or f[0] == tv]
    sur = [f for f in nommes if couvre(f[0])]
    if len(sur) > 1 and tv in {f[0] for f in sur}:
        sur = [f for f in sur if f[0] == tv]     # deux homonymes (un remake): TVmaze departage
    if len(sur) == 1:
        return (sur[0][0], sur[0][1]), "nom et liste des episodes" + (" (TVmaze)" if sur[0][0] == tv else "")
    # serie trop neuve pour qu'IMDb ait ses episodes: le nom exact et TVmaze d'accord
    if tv and tv in exacts and not any(couvre(f[0]) for f in nommes):
        f = next(f for f in lot if f[0] == tv)
        return (f[0], f[1]), "meme nom chez IMDb et TVmaze"
    return None, None


def appliquer(videos, series, plan, notes, titres, log, bavard=False):
    """Ecrit les notes manquantes dans les bibliotheque.json.

    Une case deja remplie n'est jamais retouchee, meme si IMDb annonce autre
    chose aujourd'hui. Les notes du fichier ne viennent pas toutes d'ici: un
    episode special, un hors-serie, une note corrigee a la main valent mieux que
    ce qu'une correspondance automatique irait chercher, et rien ne permet de
    les distinguer une fois ecrites. On ne comble donc que les trous.

    Renvoie (ajoutees, laissees telles quelles, titres, sans correspondance) —
    « laissees » compte les cases ou IMDb dit autre chose et ou l'on n'a rien
    touche, histoire que ce silence soit visible."""
    a = r = t = sans = 0
    for dossier, fiche in sorted(series.items()):
        try:
            n = _appliquer_serie(videos, dossier, fiche, plan, notes, titres, log, bavard)
        except Exception as e:
            # une fiche de forme inattendue (une valeur qui n'est pas un nombre...):
            # cette serie est sautee, les autres passent
            log(couleur("laissee de cote :", "93") + " %s (%s)" % (dossier, e))
            continue
        if n:
            a, r, t, sans = a + n[0], r + n[1], t + n[2], sans + n[3]
    return a, r, t, sans


def _appliquer_serie(videos, dossier, fiche, plan, notes, titres, log, bavard):
    a = r = t = sans = 0
    chemin = os.path.join(videos, dossier)
    if not os.path.isdir(chemin):
        return None
    grille = plan.get(fiche["tconst"], {})
    sc_chemin = os.path.join(chemin, ACCOMPAGNEMENT)
    sc = lire_json(sc_chemin, None)
    if sc is None and os.path.exists(sc_chemin):
        # present mais illisible: le recreer vide effacerait tout le reste
        log(couleur("illisible, laisse tel quel :", "91") + " " + dossier)
        return None
    if sc is None:
        sc = {"version": 1, "serie": dossier}
    elif not isinstance(sc, dict):
        log(couleur("illisible, laisse tel quel :", "91") + " " + dossier)
        return None

    # la note de la serie elle-meme: seulement si la case est vide
    note_serie = None
    if not isinstance(sc.get("note_imdb"), (int, float)):
        note_serie = note_de(notes, fiche["tconst"])
        if note_serie is not None:
            a += 1

    stock = {k: v for k, v in dict(sc.get("notes_episodes_imdb") or {}).items()
             if isinstance(v, (int, float)) and not isinstance(v, bool)}
    noms = dict(sc.get("titres_episodes") or {})
    avant_n, avant_t = dict(stock), dict(noms)
    orphelins = 0

    for rel in (episodes_locaux(chemin) if grille else ()):
        se = saison_episode(rel)
        tc = grille.get("%d.%d" % se) if se else None
        note = note_de(notes, tc) if tc else None
        if note is None:
            if rel not in stock:
                sans += 1
                orphelins += 1
            continue
        if rel not in stock:
            stock[rel] = note
            a += 1
        elif abs(stock[rel] - note) >= ECART:
            r += 1                            # differente, et on n'y touche pas
        titre = titres.get(tc)
        if titre and rel not in noms and not BOUCHE_TROU.match(titre.strip()):
            noms[rel] = titre.strip()
            t += 1

    # Une saison entiere sans correspondance, c'est presque toujours une
    # suite qu'IMDb compte comme une autre serie (Tokyo Ghoul √A,
    # Steins;Gate 0). Autant le dire plutot que de laisser un trou muet.
    if orphelins >= 5 and bavard:
        log(couleur("sans note :", "93") + " %-38s %d episode(s) hors de la fiche %s"
            % (dossier[:38], orphelins, fiche["tconst"]))

    if stock == avant_n and noms == avant_t and note_serie is None:
        return a, r, t, sans
    cles = {}
    if stock != avant_n:
        cles["notes_episodes_imdb"] = {k: stock[k] for k in sorted(stock)}
    if noms != avant_t:
        cles["titres_episodes"] = {k: noms[k] for k in sorted(noms)}
    if note_serie is not None:
        cles["note_imdb"] = note_serie
    ecrire_cles(sc_chemin, cles, sc)
    return a, r, t, sans


def nouveaux_episodes(videos, series, plan, notes):
    """Les tconst des episodes presents, notes sur IMDb, et pas encore dans
    leur bibliotheque.json: ceux qu'on vient d'ajouter."""
    out = []
    for dossier, fiche in series.items():
        chemin = os.path.join(videos, dossier)
        grille = plan.get(fiche["tconst"], {})
        if not grille or not os.path.isdir(chemin):
            continue
        stock = (lire_json(os.path.join(chemin, ACCOMPAGNEMENT), {}) or {}).get("notes_episodes_imdb") or {}
        for rel in episodes_locaux(chemin):
            se = saison_episode(rel)
            tc = grille.get("%d.%d" % se) if se else None
            if tc and rel not in stock and note_de(notes, tc) is not None:
                out.append(tc)
    return out


# ------------------------------------------------- titres en anglais ------
# IMDb donne parfois le titre japonais en lettres latines (« Moe yo Kyoken »)
# tant que personne n'y a saisi l'anglais: toute la saison 3 de Mushoku Tensei
# par exemple. TVmaze, lui, a l'anglais, et se cherche par l'identifiant IMDb.
#
# On ne remplace qu'un titre qui ressemble a du japonais romanise, et
# seulement si la numerotation de TVmaze est la meme que la notre: les titres
# deja en anglais de la serie doivent y retomber sur le meme episode. Un titre
# anglais deja en place — y compris corrige a la main — n'est jamais touche.
TVMAZE = "https://api.tvmaze.com"
_VOYELLES = "aeiouāēīōūâêîôû"
_SYLLABE = (r"(?:(?:ch|sh|ts|[kgsztdnhbpmrfjwy])y?)?[%s]+|n(?![%sy])|([kgsztdhbpmcfj])(?=\1)|[tc](?=ch)"
            % (_VOYELLES, _VOYELLES))
_MOT_ROMAJI = re.compile(r"(?:%s)+" % _SYLLABE)
# des mots anglais qui s'ecrivent aussi en syllabes japonaises (« Takaoka Time »)
_ANGLAIS = {"time", "home", "one", "hope", "name", "game", "side", "make", "take", "note", "more", "some",
            "come", "ride", "tide", "here", "were", "are", "your", "may", "say", "day", "way", "mine", "save",
            "rise", "fire", "wire", "hide", "bye", "hero", "demon", "sin", "pain", "future", "sage", "omen",
            "arise", "ken"}
# les petits mots d'une phrase anglaise: un seul, et le titre est anglais
_LIAISONS = {"the", "of", "and", "with", "for", "is", "my", "your", "from", "this", "that", "an", "at",
             "are", "it", "its", "his", "her", "their", "will", "was", "in", "on", "who", "what", "how"}
_COURTS = {"a", "i", "no", "so", "to", "go", "me", "be", "he", "we", "do"}


def _mots(texte):
    return re.findall(r"[^\W\d_]+", str(texte).lower())


def _romaji_morceau(texte):
    """La plupart des mots en syllabes japonaises (un nom propre etranger,
    « Quain », ou un mot anglais glisse, « Step », n'y change rien), aucun
    petit mot de phrase anglaise, aucun mot anglais qui s'y deguise."""
    mots = _mots(texte)
    if not mots or any(m in _LIAISONS or m in _ANGLAIS for m in mots):
        return False
    if sum(bool(_MOT_ROMAJI.fullmatch(m)) for m in mots) < 0.7 * len(mots):
        return False
    return any(c in texte.lower() for c in "āēīōūâêîôû") or any(m not in _COURTS for m in mots)


def romaji(titre):
    """« Moe yo Kyōken » oui, « Life Back at Home » non. Un titre double
    (« Kimi o Tsuredasu Riyû / Gorgeous Tiger Reloaded ») l'est des qu'une
    de ses moities l'est."""
    return any(_romaji_morceau(m) for m in str(titre).split("/"))


def latin(titre):
    """Rien que des lettres latines: TVmaze donne parfois les kanji."""
    return all(unicodedata.name(c, "").startswith("LATIN") for c in str(titre) if c.isalpha())


def anglais_sur(titre):
    """Un titre qui ne peut etre qu'anglais: il porte un petit mot de phrase."""
    return any(m in _LIAISONS for m in _mots(titre))


def _tvmaze(chemin):
    req = urllib.request.Request(TVMAZE + chemin, headers={"User-Agent": "netflox-notes/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def fiche_tvmaze(nom):
    """Le tconst que TVmaze donne pour ce nom (son premier resultat qui en a
    un) et son titre, ou (None, None). TVmaze cherche large et connait les
    titres romanises des animes: « seitokai ni mo ana wa aru » -> tt43650242."""
    try:
        for r in _tvmaze("/search/shows?q=" + urllib.parse.quote(nom))[:3]:
            show = r.get("show") or {}
            tc = (show.get("externals") or {}).get("imdb")
            if tc and re.fullmatch(r"tt\d+", tc):
                return tc, show.get("name") or nom
    except Exception:
        pass
    return None, None


def titres_tvmaze(tconst, cache):
    """{"3.1": "Burn Bright, Mad Dog", ...}, garde trois jours. {} si TVmaze
    ne connait pas la serie; None si le reseau n'a pas repondu."""
    c = cache.get(tconst)
    if c and time.time() - c.get("vu", 0) < 3 * 86400:
        return c.get("eps", {})
    try:
        show = _tvmaze("/lookup/shows?imdb=" + tconst)
        eps = _tvmaze("/shows/%d/episodes" % show["id"])
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return None
        eps = []
    except Exception:
        return None
    out = {}
    for e in eps:
        if isinstance(e.get("season"), int) and isinstance(e.get("number"), int) and e.get("name"):
            if not BOUCHE_TROU.match(e["name"]):
                out["%d.%d" % (e["season"], e["number"])] = e["name"]
    cache[tconst] = {"vu": time.time(), "eps": out}
    return out


def titres_anglais(videos, series, log):
    """Remplace les titres romanises par l'anglais de TVmaze. Renvoie le nombre."""
    fichier = os.path.join(CACHE, "tvmaze.json")
    cache = lire_json(fichier, {})
    total = 0
    for dossier, fiche in sorted(series.items()):
        sc_chemin = os.path.join(videos, dossier, ACCOMPAGNEMENT)
        sc = lire_json(sc_chemin, None)
        if not isinstance(sc, dict):
            continue
        noms = dict(sc.get("titres_episodes") or {})
        a_traduire = [rel for rel, t in noms.items() if saison_episode(rel) and romaji(t) and not anglais_sur(t)]
        if not a_traduire:
            continue
        en = titres_tvmaze(fiche["tconst"], cache)
        if not en:
            continue
        # la meme numerotation: les titres deja anglais retombent au meme
        # endroit. Saison par saison quand elle a de quoi juger, sinon sur
        # toute la serie; un desaccord, et la saison (ou la serie) reste telle quelle.
        # Ne temoignent que les titres surement anglais, ou deja identiques a
        # TVmaze: un titre japonais que la regle n'a pas reconnu ne prouve rien.
        def accord(temoins):
            pareils = sum(normaliser(t) == normaliser(en["%d.%d" % saison_episode(rel)]) for rel, t in temoins)
            return None if len(temoins) < 3 else pareils >= len(temoins) / 2
        temoins = [(rel, t) for rel, t in noms.items()
                   if saison_episode(rel) and not romaji(t) and "%d.%d" % saison_episode(rel) in en
                   and (anglais_sur(t) or normaliser(t) == normaliser(en["%d.%d" % saison_episode(rel)]))]
        serie_ok = accord(temoins)
        refusees = set()
        changes = 0
        for rel in a_traduire:
            saison = saison_episode(rel)[0]
            ok = accord([x for x in temoins if saison_episode(x[0])[0] == saison])
            if ok is None:
                ok = serie_ok is not False
            if not ok:
                refusees.add(saison)
                continue
            anglais = en.get("%d.%d" % saison_episode(rel))
            if anglais and latin(anglais) and not romaji(anglais) and anglais != noms[rel]:
                noms[rel] = anglais
                changes += 1
        if changes:
            ecrire_cles(sc_chemin, {"titres_episodes": {k: noms[k] for k in sorted(noms)}}, sc)
            log("titres anglais : %s (%d)" % (dossier, changes))
            total += changes
        # dit une fois, pas a chaque lancement
        deja = set(cache.get("_refus", {}).get(dossier, []))
        if refusees - deja:
            log("titres anglais : %s, saison(s) %s numerotee(s) autrement sur TVmaze, laissee(s) telle(s) quelle(s)"
                % (dossier, ", ".join(map(str, sorted(refusees)))))
            cache.setdefault("_refus", {})[dossier] = sorted(refusees | deja)
    if cache:
        ecrire_json(fichier, cache)
    return total


def moitie_anglaise(titre):
    """« My Moon My Man / Watashi no tsuki, watashi no koi » -> « My Moon My
    Man ». IMDb donne parfois les deux langues d'un coup; on garde l'anglais
    quand une moitie l'est surement et que l'autre est du japonais romanise.
    Sinon le titre reste tel quel (TVmaze s'en chargera s'il est romanise)."""
    moities = [m.strip() for m in str(titre).split(" / ")]
    if len(moities) != 2 or not all(moities):
        return titre
    for en, jp in (moities, moities[::-1]):
        if anglais_sur(en) and not romaji(en) and romaji(jp) and not anglais_sur(jp):
            return en
    return titre


def titres_par_tvmaze(videos, series, plan, voulus):
    """Les titres des episodes voulus, pris chez TVmaze (deux petits appels par
    serie, gardes trois jours) quand sa numerotation est la notre: au moins
    trois titres deja en place y retombent, pour moitie, au meme endroit.
    Rend ({tconst: titre}, les voulus qu'il reste a chercher chez IMDb)."""
    fichier = os.path.join(CACHE, "tvmaze.json")
    cache = lire_json(fichier, {})
    titres, reste = {}, set(voulus)
    for dossier, fiche in series.items():
        ici = {tc: cle for cle, tc in plan.get(fiche["tconst"], {}).items() if tc in reste}
        if not ici:
            continue
        en = titres_tvmaze(fiche["tconst"], cache)
        if not en:
            continue
        sc = lire_json(os.path.join(videos, dossier, ACCOMPAGNEMENT), {})
        deja = sc.get("titres_episodes") if isinstance(sc, dict) else None
        temoins = []
        for rel, t in (deja or {}).items():
            se = saison_episode(rel)
            if se and "%d.%d" % se in en:
                temoins.append((t, en["%d.%d" % se]))
        pareils = sum(normaliser(a) == normaliser(b) for a, b in temoins)
        if len(temoins) < 3 or pareils < len(temoins) / 2:
            continue                              # numerotee autrement: la table d'IMDb tranchera
        for tc, cle in ici.items():
            if en.get(cle):
                titres[tc] = en[cle]
                reste.discard(tc)
    if cache:
        ecrire_json(fichier, cache)
    return titres, reste


def signature_passe(videos, chemin_notes, fichier_series):
    """Ce dont depend une passe: la table des notes, les series reconnues, les
    episodes presents, la semaine (les dossiers essayes en vain sont
    retentes chaque semaine). Inchangee: rien a faire."""
    h = hashlib.sha1()
    for chemin in (chemin_notes, fichier_series):
        try:
            st = os.stat(chemin)
            h.update(("%s|%d|%d;" % (chemin, st.st_size, st.st_mtime_ns)).encode("utf-8"))
        except OSError:
            h.update(b"-;")
    h.update(("%d|%d;" % (int(time.time() // (7 * 86400)), ESSAIS_VERSION)).encode("utf-8"))
    for d in sorted(os.listdir(videos)):
        chemin = os.path.join(videos, d)
        if os.path.isdir(chemin):
            h.update(("%s:%s;" % (d, ",".join(episodes_locaux(chemin)))).encode("utf-8"))
    return h.hexdigest()


def charger_titres(chemin, voulus):
    out = {}
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        next(f, None)
        for ligne in f:
            c = ligne.split("\t")
            if c and c[0] in voulus:
                out[c[0]] = moitie_anglaise(c[2])
    return out


def maj(complet=False, log=print):
    """Le tour complet. Ne leve jamais: un lancement de serveur ne doit pas
    echouer parce qu'IMDb tousse."""
    videos = dossier_videos()
    if not videos:
        return None

    chemin_notes = telecharger(NOTES, log)
    if not chemin_notes:
        log("pas de notes disponibles, on passe")
        return None

    fichier_series = os.path.join(CACHE, "series.json")
    # 06.9: rien n'a change depuis la derniere passe (meme table, memes
    # episodes): le lancement ne relit pas 1,5 million de lignes pour rien
    signature = signature_passe(videos, chemin_notes, fichier_series)
    if not complet and lire_json(os.path.join(CACHE, "meta.json"), {}).get("passe") == signature:
        return 0, 0, 0, 0
    fichier_plan = os.path.join(CACHE, "episodes.json")
    series = lire_json(fichier_series, {})
    plan = lire_json(fichier_plan, {})

    # Un dossier renomme laisse une fiche orpheline. On la jette plutot que de
    # la trainer: le prochain --complet reconnaitra le dossier a son empreinte.
    # Le garde-fou sur la liste evite de tout effacer si le disque est absent.
    presents = {d for d in os.listdir(videos) if os.path.isdir(os.path.join(videos, d))}
    if presents:
        orphelines = [d for d in series if d not in presents]
        if orphelines:
            for d in orphelines:
                log("dossier disparu, fiche oubliee : " + d)
                del series[d]
            ecrire_json(fichier_series, series)

    # On rassemble d'abord les fiches possibles des dossiers inconnus: leurs
    # episodes doivent entrer dans le plan pour qu'on puisse les confronter aux
    # notes deja inscrites. Avant, seul --complet le faisait — une serie
    # ajoutee restait sans note a chaque lancement, sous un « deja a jour ».
    # Un dossier deja essaye sans succes n'est retente que s'il a change
    # (episodes en plus) ou au bout d'une semaine: la table des noms pese
    # 220 Mo, pas question de la reprendre a chaque lancement pour rien.
    fichier_essais = os.path.join(CACHE, "essais.json")
    essais = lire_json(fichier_essais, {})
    lots = {}
    manquantes = a_identifier(videos, series)
    if not complet:
        for d in list(manquantes):
            e = essais.get(d)
            if e and e.get("v") == ESSAIS_VERSION and e.get("eps") == len(episodes_locaux(os.path.join(videos, d))) \
                    and time.time() - e.get("vu", 0) < 7 * 86400:
                del manquantes[d]
    exacts, par_tvmaze = {}, {}
    # toute la table seulement pour reconnaitre une serie; sinon ses series et
    # leurs episodes suffisent (charges plus bas, une fois le plan connu)
    notes = charger_notes(chemin_notes) if manquantes else None
    noms_ok = plan_ok = True
    if manquantes:
        log("nouvelle(s) serie(s) : %s" % ", ".join(sorted(manquantes)))
        chemin_noms = telecharger(NOMS, log)
        noms_ok = bool(chemin_noms)
        if chemin_noms:
            lots = candidats_series(chemin_noms, manquantes, notes, exacts)
        # TVmaze, interroge sur le nom du dossier: sa fiche rejoint les candidates
        for d, nom in manquantes.items():
            tc, titre = fiche_tvmaze(nom)
            if not tc:
                continue
            par_tvmaze[d] = tc
            lot = lots.setdefault(d, [])
            if tc not in {f[0] for f in lot}:
                n, v = notes.get(tc, (None, 0))
                lot.append((tc, titre, n if n is not None else -1.0, v))

    if not series and not lots:
        log("aucune serie identifiee — lance une fois "
            + couleur("python outils/notes_imdb.py --complet", "96"))
        return None

    # Un episode que le plan ne connait pas encore, c'est peut-etre un nouveau:
    # seule occasion de redemander la grosse table.
    #
    # « Peut-etre », parce que beaucoup n'y seront jamais: les hors-series
    # numerotes a la suite d'une saison, un OAV range dans saison1. Sans
    # memoire, ceux-la relanceraient un telechargement de 52 Mo a chaque
    # lancement, pour rien. On note donc ce qu'IMDb n'a pas su nous dire, et on
    # ne le redemande qu'une fois par semaine — au cas ou la fiche s'etoffe.
    fichier_absents = os.path.join(CACHE, "absents.json")
    absents = lire_json(fichier_absents, {})
    if time.time() - absents.get("_vu", 0) > 7 * 86400:
        absents = {}

    inconnus = []
    for dossier, fiche in series.items():
        grille = plan.get(fiche["tconst"])
        if grille is None:
            inconnus.append(dossier)
            continue
        connus_absents = set(absents.get(fiche["tconst"], ()))
        for rel in episodes_locaux(os.path.join(videos, dossier)):
            se = saison_episode(rel)
            if not se:
                continue
            cle = "%d.%d" % se
            if cle not in grille and cle not in connus_absents:
                inconnus.append(dossier)
                break
    if inconnus or lots:
        quoi = sorted(set(inconnus)) or sorted(lots)
        log("a revoir (%d) : %s%s" % (len(quoi), ", ".join(quoi[:4]), " ..." if len(quoi) > 4 else ""))
        chemin_eps = telecharger(EPISODES, log)
        plan_ok = bool(chemin_eps)
        if chemin_eps:
            parents = {f["tconst"] for f in series.values()}
            parents |= {f[0] for lot in lots.values() for f in lot}
            plan = plan_episodes(chemin_eps, parents)
            try:
                os.remove(chemin_eps)             # 52 Mo qui ne resservent pas
            except OSError:
                pass

    if lots:
        if trancher(manquantes, lots, series, plan, notes, videos, log, exacts, par_tvmaze):
            ecrire_json(fichier_series, series)
        for d in manquantes:
            if d in series:
                essais.pop(d, None)
            elif noms_ok and plan_ok:
                # 06.39: un telechargement rate n'est pas un essai: pas une semaine d'attente pour ca
                essais[d] = {"eps": len(episodes_locaux(os.path.join(videos, d))), "vu": time.time(), "v": ESSAIS_VERSION}
        ecrire_json(fichier_essais, essais)
        # le plan a servi a departager: on n'en garde que les series retenues
        gardes = {f["tconst"] for f in series.values()}
        plan = {k: v for k, v in plan.items() if k in gardes}
    if inconnus or lots:
        ecrire_json(fichier_plan, plan)
        # ce qu'IMDb ne connait pas malgre un plan tout frais: on s'en souvient
        neufs = {"_vu": time.time()}
        for dossier, fiche in series.items():
            grille = plan.get(fiche["tconst"], {})
            hors = sorted({"%d.%d" % se for se in (
                saison_episode(rel) for rel in episodes_locaux(os.path.join(videos, dossier))
            ) if se and "%d.%d" % se not in grille})
            if hors:
                neufs[fiche["tconst"]] = hors
        ecrire_json(fichier_absents, neufs)

    # Les titres: tous en mode complet; sinon ceux des episodes qui n'ont pas
    # encore de note — les nouveaux. Avant, un episode ajoute recevait sa note
    # mais jamais son titre. Une fois note il sort du lot: pas de seconde fois.
    if notes is None:
        notes = charger_notes(chemin_notes, {f["tconst"] for f in series.values()} |
                              {tc for g in plan.values() for tc in g.values()})
    titres = {}
    if complet:
        voulus = {tc for g in plan.values() for tc in g.values()}
    else:
        voulus = set(nouveaux_episodes(videos, series, plan, notes))
        if voulus:
            try:
                titres, voulus = titres_par_tvmaze(videos, series, plan, voulus)
            except Exception:
                titres = {}
    noms_pris = False
    if voulus:
        chemin_noms = telecharger(NOMS, log)
        if chemin_noms:
            noms_pris = True
            titres.update(charger_titres(chemin_noms, voulus))

    res = appliquer(videos, series, plan, notes, titres, log, bavard=complet)
    # les titres qu'IMDb n'a qu'en japonais romanise: l'anglais de TVmaze
    try:
        anglais = titres_anglais(videos, series, log)
    except Exception:
        anglais = 0
    if anglais:
        res = (res[0], res[1], res[2] + anglais, res[3])
    if complet or noms_pris or lots:
        # 220 Mo qui ne resservent qu'a la prochaine serie inconnue: on les rend
        try:
            os.remove(os.path.join(CACHE, NOMS))
        except OSError:
            pass
    # la passe est faite: la prochaine, sans rien de neuf, n'aura rien a relire
    # (pas si une serie reste a reconnaitre: elle a ses propres essais)
    if not a_identifier(videos, series) or all(d in essais for d in a_identifier(videos, series)):
        meta = lire_json(os.path.join(CACHE, "meta.json"), {})
        meta["passe"] = signature_passe(videos, chemin_notes, fichier_series)
        ecrire_json(os.path.join(CACHE, "meta.json"), meta)
    return res


# ------------------------------------------------------------ entree ------

def main():
    os.system("")
    for flux in (sys.stdout, sys.stderr):        # 06.17: un nom japonais dans une sortie redirigee
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    complet = "--complet" in sys.argv
    print()
    print(couleur("  Notes IMDb des episodes", "1;95"))
    print("  " + "-" * 42)
    debut = time.time()
    try:
        res = maj(complet=complet, log=print)
    except Exception as e:
        print("  " + couleur("interrompu : %s" % e, "91"))
        return 1
    if res is None:
        print("  rien a faire.")
        return 0
    a, laissees, t, sans = res
    print()
    print("  %s note(s) ajoutee(s)%s en %.1fs"
          % (couleur(a, "92"), (", %s titre(s)" % couleur(t, "92")) if t else "",
             time.time() - debut))
    if laissees:
        print("  %d note(s) deja en place different de celle d'IMDb aujourd'hui : "
              "laissees telles quelles." % laissees)
    if sans:
        print("  %d fichier(s) sans episode IMDb correspondant "
              "(films, OAV, hors-series : ils ont leur propre fiche)." % sans)
    return 0


if __name__ == "__main__":
    sys.exit(main())
