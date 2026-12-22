# -*- coding: utf-8 -*-
"""Partage la bibliotheque par un lien Cloudflare temporaire.

Trois etapes:
  1. on ecrit un index de tous les fichiers, pour que la page n'ait pas a
     explorer 26 000 fichiers a coups de requetes une fois en ligne;
  2. on sert le dossier en HTTP, avec le support des requetes partielles
     (sans quoi on ne peut pas se deplacer dans une video);
  3. on ouvre un tunnel cloudflared et on affiche le lien a partager.

Le lien vit le temps que cette fenetre reste ouverte. Ctrl+C pour tout fermer.
"""
import atexit
import gzip
import hashlib
import hmac
import io
import ipaddress
import http.cookies
import http.server
import json
import math
import queue
import secrets
import ssl
import mimetypes
import os
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFESTE = "bibliotheque-index.json"
VERSION = "1.1.0"                                # la meme que NETFLOX_VERSION (js/01-outils.js) et app/Cargo.toml
ACCOMPAGNEMENT = "bibliotheque.json"            # depose par la page dans chaque serie
NOTES_INVITES = "notes-invites.json"            # les notes des invites, a part: ils n'ecrivent jamais dans le fichier de l'hote
DOSSIERS_MEDIA = ("videos", "video")

VIDEO_EXT = {"mp4", "m4v", "webm", "mov", "mkv", "ts", "m2ts", "avi", "flv", "ogv"}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "avif", "gif", "bmp"}
DOC_EXT = {"pdf", "epub", "cbz", "cbr", "md", "txt"}
MEDIA_EXT = VIDEO_EXT | IMAGE_EXT | DOC_EXT

# Les cotes: les sous-titres, que le navigateur ne lit qu'en .vtt separe, et les
# autres langues, qu'il ne sait pas aller chercher dans un MP4 a plusieurs
# pistes. Elles ne figuraient pas au manifeste — servables mais jamais listees,
# donc invisibles pour l'invite, qui se retrouvait sans choix de langue ni de
# sous-titres. Elles ne comptent que dans un dossier prevu pour, sous une
# saison ou directement sous la serie (un film n'a pas de saison): la meme
# regle que la page applique de son cote.
DOSSIERS_COTE = {"sous-titres", "sous titres", "subs", "subtitles", "audio", "pistes"}
# le .srt et l'.ass sont convertis en .vtt par la page, a la volee
SUB_EXT = {"vtt", "srt", "ass", "ssa"}
AUD_EXT = {"m4a", "mp3", "aac", "opus", "ogg", "wav"}


# Le code de la page, dossier par dossier, et ce qu'on y sert: rien d'autre
# qu'un script, une icone ou une feuille de style ne sort de ces dossiers.
CODE_PAGE = {"js": {"js"}, "css": {"css"}, "assets": {"js", "css", "wasm", "map"},
             "icones": {"svg", "png", "ico", "webp"}}


def _sous_racine(chemin):
    """Le fichier qu'on s'apprete a servir est-il bien sous le dossier du
    projet ? Les liens symboliques et les jonctions sont suivis jusqu'au bout."""
    try:
        reel = os.path.realpath(chemin)
        return os.path.commonpath([reel, os.path.realpath(RACINE)]) == os.path.realpath(RACINE)
    except (OSError, ValueError):
        return False


def est_cote(rel, ext):
    """rel est le chemin sous videos/: serie/[saison/]dossier/fichier.
    Exiger une saison laissait Le Hobbit et Le Seigneur des Anneaux sans
    sous-titres ni VF une fois partages."""
    parts = rel.split("/")
    if len(parts) < 3:
        return False

    if parts[-2].lower() not in DOSSIERS_COTE:
        return False
    return ext in (SUB_EXT | AUD_EXT)
SAUTER = {"node_modules", ".git", "__pycache__", "$recycle.bin",
          "system volume information", "outils", "converti"}
# les dossiers dont les videos ne sont pas des episodes (edits, AMV): la meme
# liste pour l'index, la ligne « en direct », les comptes et les outils
HORS_EPISODES = ("edits", "edit", "amv", "amvs")
# 06.19: ce qu'un outil est en train d'ecrire (Convertir-Video, un
# telechargement, une copie): jamais montre aux invites a moitie fait
EN_COURS_D_ECRITURE = re.compile(r"\.tmp-encode\.|\.(?:part|tmp|crdownload|copie|restaure)$|\.copie\.", re.I)
FRAIS = 60                       # s: un fichier plus recent est peut-etre encore en ecriture
IGNORES = {"n": 0, "exemple": ""}   # le dernier index: fichiers ecartes (nom illisible, chemin trop long)

# Types que Windows ne connait pas toujours: sans eux le navigateur refuse de lire
mimetypes.add_type("video/mp2t", ".ts")
mimetypes.add_type("video/mp4", ".m4v")
mimetypes.add_type("video/x-matroska", ".mkv")
mimetypes.add_type("text/markdown", ".md")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/vtt", ".vtt")
# lus par la page puis convertis: du texte, que fetch() lit tel quel
mimetypes.add_type("text/plain", ".srt")
mimetypes.add_type("text/plain", ".ass")
mimetypes.add_type("text/plain", ".ssa")
# Le registre de Windows annonce parfois .js en text/plain: avec nosniff (plus
# bas), le navigateur refuserait alors d'executer le code de la page.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/html", ".html")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/manifest+json", ".webmanifest")


_COULEURS = []


def couleur(txt, code):
    """Le texte en couleur dans une vraie console; brut dans un fichier ou
    avec NO_COLOR (avant, le fichier se remplissait de « [92m »)."""
    if not _COULEURS:
        try:
            _COULEURS.append(sys.stdout.isatty() and not os.environ.get("NO_COLOR"))
        except (AttributeError, ValueError):
            _COULEURS.append(False)
    if not _COULEURS[0]:
        return str(txt)
    return "\033[%sm%s\033[0m" % (code, txt)


# --------------------------------------------------------------- index ----
def _note(v):
    """Une note de 1 a 10 a une decimale, ou 0 si ce n en est pas une. Les
    booleens comptent comme des entiers en Python: on les ecarte a la main."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    return round(float(v), 1) if 1 <= v <= 10 else 0


def _titres_episodes(v):
    """Le tableau chemin d episode -> titre, debarrasse de ce qui n en est pas."""
    if not isinstance(v, dict):
        return {}
    propre = {}
    for rel, t in v.items():
        if isinstance(rel, str) and isinstance(t, str) and t.strip():
            propre[rel] = t.strip()[:200]
    return propre


def _notes_episodes(v):
    """Le tableau chemin d episode -> note, debarrasse de ce qui n en est pas."""
    if not isinstance(v, dict):
        return {}
    propre = {}
    for rel, x in v.items():
        n = _note(x)
        if isinstance(rel, str) and n:
            propre[rel] = n
    return propre


def lire_accompagnement(chemin):
    """Ce que l hote a range dans une serie: categories, description, notes
    (la sienne et celle d IMDb), titres d episodes, generiques.

    Ni sa progression ni ses favoris ne partent avec le lien: l'un le ferait
    regarder au rythme d'un autre, l'autre ne regarde que lui."""
    try:
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    fiche = {}
    cats = d.get("categories")
    if isinstance(cats, list):
        cats = [c for c in cats if isinstance(c, str)]
        if cats:
            fiche["categories"] = cats
    texte = d.get("description")
    if isinstance(texte, str) and texte.strip():
        fiche["description"] = texte.strip()[:1200]
    x = d.get("affiche_x")                       # le cadrage de l'affiche, 0-100
    if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 100:
        fiche["affiche_x"] = round(x)
    for champ in ("note", "note_imdb"):
        note = _note(d.get(champ))
        if note:
            fiche[champ] = note
    for champ in ("notes_episodes", "notes_episodes_imdb"):
        propre = _notes_episodes(d.get(champ))
        if propre:
            fiche[champ] = propre
    titres = _titres_episodes(d.get("titres_episodes"))
    if titres:
        fiche["titres_episodes"] = titres
    for champ in ("generiques", "generiques_fin"):    # debut d episode, puis fin
        gen = d.get(champ)
        if not isinstance(gen, dict):
            continue
        propre = {}
        for rel, seg in gen.items():
            if not isinstance(rel, str) or not isinstance(seg, dict):
                continue
            a, b = seg.get("start"), seg.get("end")
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > a:
                propre[rel] = {"start": a, "end": b}
        if propre:
            fiche[champ] = propre
    # jusqu'ou chaque edit montre l'histoire: sans elles, l'invite ne verrait
    # aucun edit tant qu'il n'a pas fini la serie
    spoils = d.get("spoil_edits")
    if isinstance(spoils, dict):
        propre = {k: v for k, v in spoils.items() if isinstance(k, str) and isinstance(v, str) and v}
        if propre:
            fiche["spoil_edits"] = propre
    # le niveau sonore de chaque edit (outils/mesurer_edits.py): seulement le volume a poser.
    # Les coups de coeur (coeurs_edits) ne partent pas: ils sont a l'hote seul (/__moi).
    gains = d.get("gains_edits")
    if isinstance(gains, dict):
        propre = {}
        for k, m in gains.items():
            g = m.get("g") if isinstance(m, dict) else None
            if isinstance(k, str) and isinstance(g, (int, float)) and not isinstance(g, bool) and 0 < g <= 4:
                propre[k] = {"g": round(g, 3)}
        if propre:
            fiche["gains_edits"] = propre
    # les edits en double (mesurer_edits): des noms de fichiers, deja dans l'index
    doubles = d.get("doublons_edits")
    if isinstance(doubles, list):
        propre = [[k for k in g if isinstance(k, str)] for g in doubles[:500] if isinstance(g, list)]
        propre = [g for g in propre if len(g) > 1]
        if propre:
            fiche["doublons_edits"] = propre
    return fiche or None


def _note_valide(v):
    """Une note de 1 a 10, au dixieme. None pour tout le reste."""
    if isinstance(v, bool):
        return None
    try:
        n = round(float(v), 1)
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 10 else None


def _votes(d):
    if not isinstance(d, dict):
        return {}
    out = {}
    for qui, v in d.items():
        n = _note_valide(v)
        if isinstance(qui, str) and n:
            out[qui] = n
    return out


def lire_notes_invites(dossier):
    """{"serie": {invite: note}, "episodes": {chemin: {invite: note}}}, nettoye."""
    try:
        with open(os.path.join(dossier, NOTES_INVITES), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    propre = {}
    serie = _votes(d.get("serie"))
    if serie:
        propre["serie"] = serie
    eps = {}
    for rel, votes in (d.get("episodes") or {}).items() if isinstance(d.get("episodes"), dict) else []:
        v = _votes(votes)
        if isinstance(rel, str) and v:
            eps[rel] = v
    if eps:
        propre["episodes"] = eps
    return propre or None


def hache_invite(iid):
    """L'identifiant de vote d'un invite, tel qu'il est publie. L'index est lu
    par tout le monde: y mettre les vrais identifiants permettait de voter a la
    place d'un ami, ou de lui prendre ses votes. Le vrai ne quitte jamais son
    navigateur et ce serveur; la page apprend son empreinte par /__moi."""
    return hashlib.sha256(("netflox-invite:" + str(iid)).encode("utf-8")).hexdigest()[:16]


def _votes_publies(votes):
    return {hache_invite(k): v for k, v in votes.items()}


def fiche_serie(dossier):
    """Ce que la page recoit d'une serie: la fiche de l'hote et les notes des
    invites, sous leurs identifiants publies."""
    fiche = None
    chemin = os.path.join(dossier, ACCOMPAGNEMENT)
    if os.path.isfile(chemin):
        fiche = lire_accompagnement(chemin)
    invites = lire_notes_invites(dossier)
    if invites:
        publie = {}
        if invites.get("serie"):
            publie["serie"] = _votes_publies(invites["serie"])
        if invites.get("episodes"):
            publie["episodes"] = {rel: _votes_publies(v) for rel, v in invites["episodes"].items()}
        fiche = dict(fiche or {})
        fiche["notes_invites"] = publie
    return fiche


_verrou_index = threading.Lock()
_fiches_lues = {}                               # dossier -> (dates des deux fichiers, fiche)


def _fiche_en_cache(dossier):
    """La fiche d'une serie, relue seulement si un de ses deux fichiers a
    bouge: chaque demande de l'index relisait toute la bibliotheque."""
    dates = []
    for nom in (ACCOMPAGNEMENT, NOTES_INVITES):
        try:
            st = os.stat(os.path.join(dossier, nom))
            dates.append((st.st_mtime_ns, st.st_size))
        except OSError:
            dates.append(None)
    dates = tuple(dates)
    deja = _fiches_lues.get(dossier)
    if deja and deja[0] == dates:
        return deja[1]
    fiche = fiche_serie(dossier) if any(dates) else None
    _fiches_lues[dossier] = (dates, fiche)
    return fiche


def _tmp_unique(cible):
    """Un fichier temporaire a ce processus et a ce fil: deux partages (ou un
    test) qui refaisaient l'index en meme temps ecrivaient dans le meme
    « .tmp » et pouvaient laisser un index illisible. Le remplacement final
    (os.replace) est atomique: le dernier gagne, et l'index reste entier."""
    return "%s.%d.%d.tmp" % (cible, os.getpid(), threading.get_ident())


_index_valide = {"cle": None, "ok": True}
def index_lisible():
    """L'index se relit-il? Verifie une fois par version du fichier (date,
    taille): un index abime etait servi tel quel, et l'invite retombait sur
    l'accueil « choisis ton dossier »."""
    chemin = os.path.join(RACINE, MANIFESTE)
    try:
        st = os.stat(chemin)
    except OSError:
        return False
    cle = (st.st_mtime_ns, st.st_size)
    if _index_valide["cle"] != cle:
        try:
            with open(chemin, encoding="utf-8") as f:
                ok = isinstance(json.load(f).get("files"), list)
        except (OSError, ValueError, AttributeError):
            ok = False
        _index_valide.update(cle=cle, ok=ok)
    return _index_valide["ok"]


_index_lu = {"cle": None, "data": None}
def _index_en_memoire(cible):
    """L'index decode, garde tant que le fichier ne bouge pas (date, taille):
    chaque demande relisait et decodait ~900 Ko de JSON."""
    st = os.stat(cible)
    cle = (st.st_mtime_ns, st.st_size)
    if _index_lu["cle"] != cle:
        with open(cible, encoding="utf-8") as f:
            data = json.load(f)
        _index_lu.update(cle=cle, data=data)
    return _index_lu["data"]


def rafraichir_fiches():
    """Les fiches bougent pendant que le partage tourne: une note, une
    categorie, des edits annotes. On les relit a chaque demande de l'index —
    une trentaine de petits fichiers, seulement ceux qui ont bouge — sans
    reparcourir toute la bibliotheque ni redecoder l'index."""
    cible = os.path.join(RACINE, MANIFESTE)
    with _verrou_index:
        try:
            data = _index_en_memoire(cible)
            if not isinstance(data, dict):
                return
            base = os.path.join(RACINE, str(data.get("base", "videos/")).strip("/"))
            series = os.listdir(base)
        except (OSError, ValueError):
            return
        fiches = {}
        for serie in series:
            if serie.lower() in SAUTER or not os.path.isdir(os.path.join(base, serie)):
                continue
            fiche = _fiche_en_cache(os.path.join(base, serie))
            if fiche:
                fiches[serie] = fiche
        if fiches == data.get("fiches"):
            return
        data = dict(data, fiches=fiches)                 # la copie en memoire reste celle du disque
        tmp = _tmp_unique(cible)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        # l'index peut etre en cours d'envoi a un invite: Windows refuse alors
        # de le remplacer. On reessaie un peu; sinon la prochaine demande le fera.
        for essai in range(5):
            try:
                os.replace(tmp, cible)
                return
            except PermissionError:
                time.sleep(0.3)
        try:
            os.remove(tmp)
        except OSError:
            pass


def construire_index(ignorer_frais=False):
    """Liste les media d'un dossier de la bibliotheque: [chemin, taille, date].
    ignorer_frais (la reindexation en cours de partage): une video modifiee il
    y a moins d'une minute attend le tour suivant, elle s'ecrit peut-etre."""
    for nom in DOSSIERS_MEDIA:
        base = os.path.join(RACINE, nom)
        if os.path.isdir(base):
            break
    else:
        return None, 0

    # os.scandir plutot que os.walk + os.stat: sous Windows, la taille et la
    # date viennent avec la liste du dossier. Plus de 80 000 miniatures: un
    # appel systeme par fichier coutait 3 s, il en reste 0,25.
    fichiers = []
    accompagnements = {}
    pile = [(base, "")]
    ignores, exemple = 0, ""
    maintenant = time.time()
    while pile:
        dossier, prefixe = pile.pop()
        try:
            it = os.scandir(dossier)
        except OSError:
            # chemin trop long (plus de 260 caracteres sans les chemins longs de
            # Windows) ou dossier illisible: compte, plus saute en silence
            ignores += 1
            exemple = exemple or prefixe
            continue
        a_fiche = False
        with it:
            for d in it:
                n = d.name
                try:
                    if d.is_dir(follow_symlinks=False):
                        if n.lower() not in SAUTER:
                            pile.append((d.path, prefixe + n + "/"))
                        continue
                except OSError:
                    continue
                if n == ACCOMPAGNEMENT or n == NOTES_INVITES:
                    a_fiche = True
                ext = n.rsplit(".", 1)[-1].lower() if "." in n else ""
                rel = prefixe + n
                if ext not in MEDIA_EXT and not est_cote(rel, ext):
                    continue
                if EN_COURS_D_ECRITURE.search(n):
                    continue
                try:
                    rel.encode("utf-8")
                except UnicodeEncodeError:
                    # un demi-emoji laisse par un outil qui a coupe le nom: il
                    # faisait planter l'ecriture de l'index, donc le partage
                    ignores += 1
                    exemple = exemple or rel.encode("utf-8", "replace").decode("utf-8")
                    continue
                # taille et date ne servent qu'aux videos et aux documents (taille
                # affichee, « Nouveau »): un sous-titre, une piste ou une image
                # n'envoie que son chemin. Plus de la moitie des lignes de l'index.
                if ext not in VIDEO_EXT and ext not in DOC_EXT:
                    fichiers.append([rel])
                    continue
                try:
                    st = d.stat()
                except OSError:
                    ignores += 1
                    exemple = exemple or rel
                    continue
                if ignorer_frais and ext in VIDEO_EXT and maintenant - st.st_mtime < FRAIS:
                    continue
                fichiers.append([rel, st.st_size, int(st.st_mtime * 1000)])
        if a_fiche and prefixe.count("/") == 1:     # un seul par serie, a sa racine
            fiche = fiche_serie(dossier)
            if fiche:
                accompagnements[prefixe[:-1]] = fiche

    IGNORES.update(n=ignores, exemple=exemple)
    fichiers.sort(key=lambda f: f[0])
    global _videos_indexees, _sous_titres
    _videos_indexees = {f[0] for f in fichiers if f[0].rsplit(".", 1)[-1].lower() in VIDEO_EXT}
    _sous_titres = [f[0] for f in fichiers if f[0].rsplit(".", 1)[-1].lower() in SUB_EXT]
    fichiers, suites = compacter_pages(fichiers)
    data = {"version": 2, "base": nom + "/", "genere": int(time.time() * 1000),
            "partage": True, "fiches": accompagnements, "files": fichiers, "suites": suites}
    cible = os.path.join(RACINE, MANIFESTE)
    # rien n'a bouge: le fichier reste tel quel, et avec lui l'empreinte que
    # les navigateurs gardent — ils ne retelechargent pas l'index pour rien
    try:
        with open(cible, encoding="utf-8") as f:
            ancien = json.load(f)
        ancien["genere"] = data["genere"]
        if ancien == data:
            return cible, len(fichiers) + sum(s[2] for s in suites)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    tmp = _tmp_unique(cible)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, cible)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return cible, len(fichiers) + sum(s[2] for s in suites)


def compacter_pages(fichiers):
    """Les pages de scans font 96 % de l'index, presque toutes nommees 1.jpg,
    2.jpg ... N.jpg dans leur chapitre. Un chapitre ainsi numerote tient en une
    ligne [dossier, extension, N] que la page redeplie: l'index passe d'1 Mo a
    moins de 100 Ko a travers le tunnel. Taille et date d'une page ne servent
    a rien a la page; un chapitre numerote autrement reste ligne a ligne."""
    par_dossier = {}
    for i, f in enumerate(fichiers):
        rel = f[0]
        if rel.count("/") < 2:                      # sous un dossier de la serie
            continue
        dossier, nom = rel.rsplit("/", 1)
        base, _, ext = nom.rpartition(".")
        if ext.lower() not in IMAGE_EXT or not base.isdigit():
            continue
        par_dossier.setdefault(dossier, []).append((i, base, ext))
    retirer, suites = set(), []
    for dossier, pages in par_dossier.items():
        n = len(pages)
        if n < 3 or len({e for _, _, e in pages}) != 1:
            continue
        if {b for _, b, _ in pages} != {str(k) for k in range(1, n + 1)}:
            continue
        suites.append([dossier, pages[0][2], n])
        retirer.update(i for i, _, _ in pages)
    suites.sort()
    return [f for i, f in enumerate(fichiers) if i not in retirer], suites


# ----------------------------------------------------------- les notes -----
_verrou_notes = threading.Lock()
_ADRESSES_HOTE = None
_ADRESSES_DATE = 0


def est_hote(handler):
    """L'hote: cette machine, ou un compte qu'il a declare comme le sien depuis
    elle. Sans ce second cas, l'hote connecte par le lien partage notait en
    invite, et sa note comptait deux fois: dans sa fiche et chez les invites."""
    if est_machine_hote(handler):
        return True
    compte = _session(handler)[0]
    return bool(compte and compte.get("hote"))


def est_machine_hote(handler):
    """Cette machine. Le tunnel Cloudflare arrive lui aussi de 127.0.0.1, mais
    il signe ses requetes: une requete signee vient d'ailleurs. Un telephone
    sur la box arrive de sa propre adresse: il note en invite."""
    if handler.headers.get("Cf-Connecting-Ip") or handler.headers.get("Cf-Ray"):
        return False
    ip = handler.client_address[0]
    if ip.startswith("::ffff:"):
        ip = ip[7:]
    if ip in ("127.0.0.1", "::1"):
        return True
    return ip in _adresses_hote()


def _relever_adresses():
    a = {"127.0.0.1", "::1", adresse_locale()}
    try:
        a.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return a


def _adresses_hote():
    """Les adresses de ce PC. Relevees chaque minute dans un fil a part:
    l'adresse sur la box peut changer (DHCP, VPN), et avec un VPN la releve
    peut trainer quelques secondes — la requete qui tombait dessus attendait."""
    global _ADRESSES_HOTE, _ADRESSES_DATE
    if _ADRESSES_HOTE is None:
        _ADRESSES_HOTE = _relever_adresses()
        _ADRESSES_DATE = time.time()

        def suivre():
            global _ADRESSES_HOTE, _ADRESSES_DATE
            while True:
                time.sleep(60)
                _ADRESSES_HOTE = _relever_adresses()
                _ADRESSES_DATE = time.time()
        threading.Thread(target=suivre, daemon=True).start()
    return _ADRESSES_HOTE


def nom_demande(handler):
    """Le nom de site que le navigateur croit visiter (en-tete Host), sans le port."""
    h = (handler.headers.get("Host") or "").strip().lower()
    if h.startswith("["):                       # [::1]:8000
        return h[1:h.find("]")] if "]" in h else ""
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _noms_de_la_machine():
    n = socket.gethostname().lower()
    return {n, n + ".local", n + ".lan", n + ".home"}


# Des noms en plus, pour qui passe par un autre relais (Tailscale...):
# NETFLOX_NOMS=pc.tailnet.ts.net,autre.nom
NOMS_EN_PLUS = {n.strip().lower() for n in os.environ.get("NETFLOX_NOMS", "").split(",") if n.strip()}


def nom_autorise(handler):
    """Contre le « DNS rebinding »: une page piegee (quiz.exemple) dont le nom
    se met a designer 127.0.0.1 parlait au partage avec le cookie et les droits
    de cette machine. Le nom demande doit etre une adresse IP (personne ne peut
    la faire pointer ailleurs), localhost, le nom de ce PC, ou celui du tunnel
    Cloudflare — qu'un autre site ne peut pas faire mener ici."""
    nom = nom_demande(handler)
    if not nom:
        return False
    try:
        ipaddress.ip_address(nom)
        return True
    except ValueError:
        pass
    return (nom == "localhost" or nom in _noms_de_la_machine() or nom in NOMS_EN_PLUS
            or bool(re.fullmatch(r"[-a-z0-9]+\.trycloudflare\.com", nom)))


def est_boucle_locale(handler):
    """Strictement ce PC, par son adresse de bouclage: c'est la que vit la
    gestion des comptes. Pas l'adresse sur la box (un autre appareil peut en
    heriter), pas le tunnel, et un nom demande qui est bien celui de ce PC."""
    if handler.headers.get("Cf-Connecting-Ip") or handler.headers.get("Cf-Ray"):
        return False
    ip = handler.client_address[0]
    if ip.startswith("::ffff:"):
        ip = ip[7:]
    return ip in ("127.0.0.1", "::1") and nom_demande(handler) in ("127.0.0.1", "localhost", "::1")


# ------------------------------------------- la cle de la gestion des comptes
"""Etre sur ce PC ne suffit pas pour gerer les comptes: un autre relais
(ngrok, un port SSH...) arrive lui aussi de 127.0.0.1. La gestion demande donc
une cle, tiree une fois et gardee dans comptes/ (jamais servi). Le lien
« Comptes » de la fenetre du partage la porte; la page la pose dans un cookie
reserve a 127.0.0.1, et ce navigateur n'a plus a la redonner pendant 30 jours."""
COOKIE_ADMIN = "netflox_admin"
ADMIN_DUREE = 30 * 86400
_cle_admin = {"valeur": None}


def cle_admin():
    if _cle_admin["valeur"]:
        return _cle_admin["valeur"]
    chemin = os.path.join(RACINE, "comptes", ".cle-admin")
    try:
        with open(chemin, encoding="utf-8") as f:
            v = f.read().strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{24,64}", v):
            _cle_admin["valeur"] = v
            return v
    except OSError:
        pass
    v = secrets.token_urlsafe(18)
    try:
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(v)
    except OSError:
        pass                                    # gardee en memoire le temps du partage
    _cle_admin["valeur"] = v
    return v


def lien_comptes(port):
    return "http://127.0.0.1:%d/comptes.html#cle=%s" % (port, cle_admin())


def _valeur_cookie(handler, nom):
    brut = handler.headers.get("Cookie")
    if not brut:
        return None
    try:
        c = http.cookies.SimpleCookie(brut)
    except http.cookies.CookieError:
        return None
    v = c.get(nom)
    return v.value if v else None


# --------------------------------------------------- le code du partage --
"""Facultatif: partager.bat internet --code 4815 (ou NETFLOX_CODE=4815).
Le lien seul ne suffit plus: la page demande le code une fois, et le
navigateur le garde 30 jours (un cookie qui en porte l'empreinte). Sans lui,
seuls la page et son code repondent: ni l'index, ni les videos, ni les
notes, ni les comptes. Ce PC n'a jamais a le donner."""
CODE_PARTAGE = {"valeur": None}
COOKIE_CODE = "netflox_code"
_echecs_code = {}


def code_demande():
    a = sys.argv[1:]
    for i, x in enumerate(a):
        if x.lower().startswith("--code="):
            return x.split("=", 1)[1].strip() or None
        if x.lower() == "--code" and i + 1 < len(a):
            return a[i + 1].strip() or None
    return (os.environ.get("NETFLOX_CODE") or "").strip() or None


def _jeton_code():
    return hmac.new(cle_admin().encode(), ("code:" + CODE_PARTAGE["valeur"]).encode("utf-8"),
                    hashlib.sha256).hexdigest()[:40]


def code_ok(handler):
    if not CODE_PARTAGE["valeur"] or est_machine_hote(handler):
        return True
    v = _valeur_cookie(handler, COOKIE_CODE) or ""
    return hmac.compare_digest(v.encode(), _jeton_code().encode())


def admin_autorise(handler):
    v = _valeur_cookie(handler, COOKIE_ADMIN) or ""
    return est_boucle_locale(handler) and hmac.compare_digest(v.encode(), cle_admin().encode())


# ------------------------------------------------------------- le journal
"""Ce qui touche aux comptes, aux notes et aux reperes, ligne par ligne, dans
journaux/partage-<date>.log (hors de tout dossier servi): qui, quand, quoi,
et la reponse. Sans lui, impossible de savoir apres coup qui a change quoi.
Les mots de passe et le contenu des envois n'y vont jamais."""
JOURNAUX = "journaux"
JOURNAUX_GARDES = 30                            # jours
_verrou_journal = threading.Lock()


def journal(quoi, qui, detail=""):
    ligne = "%s\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), qui, quoi,
                                   str(detail).replace("\n", " ").replace("\t", " ")[:300])
    try:
        dossier = os.path.join(RACINE, JOURNAUX)
        with _verrou_journal:
            os.makedirs(dossier, exist_ok=True)
            with open(os.path.join(dossier, "partage-%s.log" % time.strftime("%Y-%m-%d")), "a", encoding="utf-8") as f:
                f.write(ligne)
    except OSError:
        pass


ETAT_PARTAGE = "partage-actif.json"
ARRET_PARTAGE = "partage-arreter"
# lance par l'app Netflox: pas de fenetre (donc ni Ctrl+C ni croix), la page
# montre tout, et l'app demande l'arret (surveiller_l_app)
DEPUIS_APP = "--depuis-app" in sys.argv[1:]
_ETAT = {}
_etat_suivi = []                                # vide: rien n'est ecrit (mode pas encore choisi)
_etat_ecrit = [0.0, None]
_verrou_etat = threading.Lock()
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def etat_partage(**champs):
    """Ce que fait le partage, pour l'app Netflox (son bouton « Partager »
    montre l'etape en cours, puis le lien et son QR code): un petit fichier,
    journaux/partage-actif.json, hors de tout dossier servi. Il apparait
    quand le mode est choisi, et part avec le partage (retirer_etat_partage).
    Une fenetre de partage lancee a la main l'ecrit aussi: l'app la montre."""
    with _verrou_etat:
        if "lien" in champs and champs["lien"] != _ETAT.get("lien"):
            _ETAT.pop("qr", None)
            if champs["lien"]:
                try:
                    import qr
                    _ETAT["qr"] = ["".join("1" if m else "0" for m in ligne) for ligne in qr.modules(champs["lien"])]
                except Exception:
                    pass
        _ETAT.update(champs)
        _ETAT["pid"] = os.getpid()
        _ETAT["code"] = CODE_PARTAGE.get("valeur") or None
        _ETAT.setdefault("depuis", int(time.time()))
        if not _etat_suivi:
            return
        _etat_ecrit[0] = time.time()
        try:
            dossier = os.path.join(RACINE, JOURNAUX)
            os.makedirs(dossier, exist_ok=True)
            tmp = os.path.join(dossier, ETAT_PARTAGE + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_ETAT, f, ensure_ascii=False)
            os.replace(tmp, os.path.join(dossier, ETAT_PARTAGE))
        except OSError:
            pass


def suivre_etat_partage(mode):
    """Le mode est choisi: le fichier d'etat commence a vivre."""
    _etat_suivi[:] = [True]
    etat_partage(mode=mode, lien=None, actif=False, note=None, etape="Démarrage", detail="", fait=False)


def _etape_pour_l_app(nom, texte, fait=False):
    """L'etape en cours, dans le fichier d'etat: au plus deux fois par seconde
    (l'index compte ses series une a une), sauf quand l'etape change."""
    if not _etat_suivi or _ETAT.get("lien"):
        return
    if nom == _etat_ecrit[1] and not fait and time.time() - _etat_ecrit[0] < 0.5:
        return
    _etat_ecrit[1] = nom
    etat_partage(etape=nom, detail=_ANSI.sub("", str(texte)).strip(), fait=fait)


def ecrire_etat_partage(url, mode, actif):
    """Le lien est la (raccourci des appels d'etat_partage)."""
    etat_partage(lien=url, mode=mode, actif=bool(actif), note=None, etape=None, detail="")


def processus_vivant(pid):
    """Ce processus tourne-t-il encore ? (Windows: sans le deranger.)"""
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5             # refuse: il existe, il n'est pas a nous
    try:
        code = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259
    finally:
        k.CloseHandle(h)


def surveiller_l_app():
    """Lance par l'app (--depuis-app --parent=<pid>), le partage n'a pas de
    fenetre: l'app demande l'arret en posant journaux/partage-arreter, et si
    elle disparait (fermee, plantee, PC eteint), le partage s'arrete avec elle.
    Un partage que plus rien ne montre ne doit pas rester ouvert. L'arret passe
    par le meme chemin que Ctrl+C: le tunnel ferme, le journal note l'arret."""
    import _thread
    parent = None
    for a in sys.argv[1:]:
        if a.startswith("--parent="):
            try:
                parent = int(a.split("=", 1)[1])
            except ValueError:
                pass
    arret = os.path.join(RACINE, JOURNAUX, ARRET_PARTAGE)
    try:
        os.remove(arret)                        # une demande d'avant ne vaut pas pour ce partage-ci
    except OSError:
        pass

    def guet():
        while True:
            time.sleep(0.5)
            demande = os.path.exists(arret)
            if demande or (parent and not processus_vivant(parent)):
                try:
                    os.remove(arret)
                except OSError:
                    pass
                journal("arret", "partage", "demande par l'app" if demande else "l'app est fermee")
                _thread.interrupt_main()
                return
    threading.Thread(target=guet, daemon=True).start()


def retirer_etat_partage():
    """Seulement le sien: un autre partage lance depuis a pu ecrire le sien."""
    chemin = os.path.join(RACINE, JOURNAUX, ETAT_PARTAGE)
    try:
        with open(chemin, encoding="utf-8") as f:
            if json.load(f).get("pid") != os.getpid():
                return
        os.remove(chemin)
    except (OSError, ValueError):
        pass


atexit.register(retirer_etat_partage)


def purger_journaux():
    dossier = os.path.join(RACINE, JOURNAUX)
    try:
        for nom in os.listdir(dossier):
            chemin = os.path.join(dossier, nom)
            if nom.endswith(".log") and time.time() - os.path.getmtime(chemin) > JOURNAUX_GARDES * 86400:
                os.remove(chemin)
    except OSError:
        pass


def _base_media():
    for nom in DOSSIERS_MEDIA:
        base = os.path.join(RACINE, nom)
        if os.path.isdir(base):
            return base
    return None


def _morceau_sur(m):
    """Un morceau de chemin qui reste ou il est: ni vide, ni « . » ou « .. »,
    ni barre, ni « : » (sous Windows, « E: » jetait le dossier des videos et
    designait un autre disque), ni fin en point ou espace (Windows les ignore)."""
    return (isinstance(m, str) and m not in ("", ".", "..") and not any(c in m for c in "/\\:\x00")
            and not m.endswith((".", " ")))


def dossier_serie(serie):
    """Le dossier d'une serie de la bibliotheque, ou None. Une seule regle
    pour les notes, les reperes et les annotations: avant, les notes
    acceptaient « E: » et ecrivaient a la racine d'un autre disque."""
    if not _morceau_sur(serie):
        return None
    base = _base_media()
    if not base:
        return None
    dossier = os.path.join(base, serie)
    return dossier if os.path.isdir(dossier) else None


class FichierAbime(Exception):
    """Un fichier qui existe mais ne se lit pas: on n'y ecrit pas par-dessus."""


def _lire_ou(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else defaut
    except (OSError, ValueError):
        return defaut


def _lire_pour_ecrire(chemin, defaut):
    """Comme _lire_ou, mais un fichier present et illisible (abime, a moitie
    ecrit) leve FichierAbime au lieu de rendre le defaut: le rendre, c'etait le
    remplacer par une fiche presque vide a la prochaine note."""
    if not os.path.exists(chemin):
        return defaut
    try:
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        raise FichierAbime(chemin)
    if not isinstance(d, dict):
        raise FichierAbime(chemin)
    return d


def _ecrire(chemin, data):
    """Ecriture atomique et durable: un fichier temporaire propre a ce fil,
    pousse sur le disque, puis mis en place d'un coup."""
    tmp = _tmp_unique(chemin)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, chemin)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def purger_temporaires():
    """Au lancement: les « .tmp » de plus d'un jour laisses par une ecriture
    coupee (coupure de courant, disque plein) dans les fiches, les comptes et
    l'index. Jamais un fichier recent: un autre partage ecrit peut-etre."""
    limite = time.time() - 86400
    dossiers = [RACINE, _dossier_comptes()]
    base = _base_media()
    if base:
        try:
            dossiers += [os.path.join(base, s) for s in os.listdir(base)]
        except OSError:
            pass
    for d in dossiers:
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.endswith(".tmp") and e.is_file() and e.stat().st_mtime < limite:
                        try:
                            os.remove(e.path)
                        except OSError:
                            pass
        except OSError:
            pass


def noter(d, hote):
    """Pose ou retire une note. cible: « s:serie » ou « e:serie/chemin.mp4 »,
    note: 1 a 10, ou 0 pour retirer. L'hote ecrit dans bibliotheque.json, comme
    depuis la page ouverte sur le dossier; un invite, sous son identifiant de
    navigateur, dans notes-invites.json. Renvoie (ok, raison)."""
    cible, note, invite = d.get("cible"), d.get("note"), d.get("invite")
    if not isinstance(cible, str) or cible[:2] not in ("s:", "e:"):
        return False, "cible"
    n = 0 if note in (0, None) else _note_valide(note)
    if n is None:
        return False, "note"
    chemin = cible[2:]
    morceaux = chemin.split("/")
    if not all(_morceau_sur(m) for m in morceaux):
        return False, "cible"
    dossier = dossier_serie(morceaux[0])
    if not dossier:
        return False, "serie inconnue"
    court = None
    if cible[0] == "e":
        court = "/".join(morceaux[1:])
        ext = court.rsplit(".", 1)[-1].lower() if "." in court else ""
        if not court or ext not in VIDEO_EXT or not os.path.isfile(os.path.join(dossier, *morceaux[1:])):
            return False, "episode inconnu"
    if not hote and (not isinstance(invite, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", invite)):
        return False, "invite"

    with _verrou_notes:
        if hote:
            fichier = os.path.join(dossier, ACCOMPAGNEMENT)
            try:
                data = _lire_pour_ecrire(fichier, {"version": 1, "serie": morceaux[0]})
            except FichierAbime:
                return False, "fiche de la serie illisible: rien n'est ecrit"
            if court is None:
                if n: data["note"] = n
                else: data.pop("note", None)
            else:
                t = data.get("notes_episodes") if isinstance(data.get("notes_episodes"), dict) else {}
                if n: t[court] = n
                else: t.pop(court, None)
                if t: data["notes_episodes"] = t
                else: data.pop("notes_episodes", None)
        else:
            fichier = os.path.join(dossier, NOTES_INVITES)
            try:
                data = _lire_pour_ecrire(fichier, {"version": 1})
            except FichierAbime:
                return False, "notes des invites illisibles: rien n'est ecrit"
            if court is None:
                votes = data.get("serie") if isinstance(data.get("serie"), dict) else {}
                if n and invite not in votes and len(votes) >= VOTANTS_MAX:
                    return False, "trop de votants"
                if n: votes[invite] = n
                else: votes.pop(invite, None)
                if votes: data["serie"] = votes
                else: data.pop("serie", None)
            else:
                eps = data.get("episodes") if isinstance(data.get("episodes"), dict) else {}
                votes = eps.get(court) if isinstance(eps.get(court), dict) else {}
                if n and invite not in votes and len(votes) >= VOTANTS_MAX:
                    return False, "trop de votants"
                if n: votes[invite] = n
                else: votes.pop(invite, None)
                if votes: eps[court] = votes
                else: eps.pop(court, None)
                if eps: data["episodes"] = eps
                else: data.pop("episodes", None)
        _ecrire(fichier, data)
    return True, ""


REPERES = {"intro": "generiques", "fin": "generiques_fin"}
# Au-dela, un nouvel identifiant ne vote plus sur cette serie ou cet episode:
# fabriquer des milliers d'invites pour fausser une note ne mene plus loin.
VOTANTS_MAX = 50


def _nombre(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def reperer(d):
    """Pose ou retire des reperes de generique, au nom de l'hote, dans le
    bibliotheque.json de la serie — la ou la page ouverte sur le dossier les
    range: « generiques » pour le debut, « generiques_fin » pour la fin, par
    chemin d'episode sous la serie. d = {"genre": "intro" | "fin", "serie": "...",
    "segs": {"saison1/x_1.mp4": {"start": s, "end": e} ou null pour retirer}}.
    Plusieurs episodes d'un coup: « appliquer a la saison ». Renvoie (ok, raison)."""
    champ = REPERES.get(d.get("genre"))
    serie, segs = d.get("serie"), d.get("segs")
    if not champ:
        return False, "genre"
    # « C: » ou « .. »: une serie ne sort jamais du dossier des videos
    if not _morceau_sur(serie):
        return False, "serie"
    dossier = dossier_serie(serie)
    if not dossier:
        return False, "serie inconnue"
    if not isinstance(segs, dict) or not 1 <= len(segs) <= 1000:
        return False, "reperes"
    propres = {}
    for court, seg in segs.items():
        morceaux = court.split("/") if isinstance(court, str) else []
        if not morceaux or not all(_morceau_sur(m) for m in morceaux):
            return False, "episode"
        ext = court.rsplit(".", 1)[-1].lower() if "." in morceaux[-1] else ""
        if ext not in VIDEO_EXT or not os.path.isfile(os.path.join(dossier, *morceaux)):
            return False, "episode inconnu"
        if seg is None:
            propres[court] = None
            continue
        a, b = (seg.get("start"), seg.get("end")) if isinstance(seg, dict) else (None, None)
        if not (_nombre(a) and _nombre(b) and 0 <= a < b <= 86400):
            return False, "repere"
        propres[court] = {"start": round(a, 2), "end": round(b, 2)}

    with _verrou_notes:
        fichier = os.path.join(dossier, ACCOMPAGNEMENT)
        try:
            data = _lire_pour_ecrire(fichier, {"version": 1, "serie": serie})
        except FichierAbime:
            return False, "fiche de la serie illisible: rien n'est ecrit"
        t = data.get(champ) if isinstance(data.get(champ), dict) else {}
        for court, seg in propres.items():
            if seg is None:
                t.pop(court, None)
            else:
                t[court] = seg
        if t:
            data[champ] = t
        else:
            data.pop(champ, None)
        _ecrire(fichier, data)
    return True, ""


def _chemin_sous_serie(dossier, court, exts):
    """Un chemin sous la serie (« edits/x.mov », « saison1/x_5.mp4 ») qui
    designe bien un fichier existant de ce genre, ou None."""
    morceaux = court.split("/") if isinstance(court, str) else []
    if not morceaux or not all(_morceau_sur(m) for m in morceaux):
        return None
    ext = morceaux[-1].rsplit(".", 1)[-1].lower() if "." in morceaux[-1] else ""
    if ext not in exts or not os.path.isfile(os.path.join(dossier, *morceaux)):
        return None
    return court


def coeurs_hote():
    """Les coups de coeur de l'hote, ranges dans les fiches (« coeurs_edits »)
    par l'app, par Opera ou depuis le lien: rendus a l'hote seul, par /__moi.
    {serie: {"edits/x.mov": {"j": heure du like ou 0, "jt": heure de la decision}}}"""
    base = _base_media()
    out = {}
    if not base:
        return out
    try:
        series = os.listdir(base)
    except OSError:
        return out
    for serie in series:
        chemin = os.path.join(base, serie, ACCOMPAGNEMENT)
        if not os.path.isfile(chemin):
            continue
        try:
            with open(chemin, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        t = d.get("coeurs_edits") if isinstance(d, dict) else None
        if not isinstance(t, dict):
            continue
        propre = {}
        for k, c in t.items():
            if isinstance(k, str) and isinstance(c, dict):
                j, jt = c.get("j") or 0, c.get("jt") or c.get("j") or 0
                if isinstance(j, (int, float)) and isinstance(jt, (int, float)):
                    propre[k] = {"j": j, "jt": jt}
        if propre:
            out[serie] = propre
    return out


def poser_coeur(d):
    """Un coup de coeur pose (ou retire) par l'hote depuis le lien, dans la
    fiche de la serie. La decision la plus recente (jt) gagne: un coeur pose
    entre-temps dans l'app n'est pas defait par une vieille requete.
    d = {"serie": "...", "edit": "edits/x.mov", "j": heure ou 0, "jt": heure}."""
    serie, court = d.get("serie"), d.get("edit")
    j, jt = d.get("j"), d.get("jt")
    if not _morceau_sur(serie):
        return False, "serie"
    dossier = dossier_serie(serie)
    if not dossier:
        return False, "serie inconnue"
    if not _chemin_sous_serie(dossier, court, VIDEO_EXT):
        return False, "edit inconnu"
    if (not isinstance(j, (int, float)) or isinstance(j, bool) or not isinstance(jt, (int, float))
            or isinstance(jt, bool) or j < 0 or jt <= 0 or jt > time.time() * 1000 + 86400000):
        return False, "coeur"
    with _verrou_notes:
        fichier = os.path.join(dossier, ACCOMPAGNEMENT)
        try:
            data = _lire_pour_ecrire(fichier, {"version": 1, "serie": serie})
        except FichierAbime:
            return False, "fiche de la serie illisible: rien n'est ecrit"
        t = data.get("coeurs_edits") if isinstance(data.get("coeurs_edits"), dict) else {}
        deja = t.get(court) if isinstance(t.get(court), dict) else {}
        if (deja.get("jt") or deja.get("j") or 0) > jt:
            return True, ""                      # plus recent deja la
        t[court] = {"j": j, "jt": jt}
        data["coeurs_edits"] = t
        _ecrire(fichier, data)
    return True, ""


def annoter_edits(d):
    """Jusqu'ou chaque edit montre l'histoire, pose par l'hote depuis la page
    (meme depuis son lien de partage), dans le bibliotheque.json de la serie:
    « spoil_edits »: {"edits/x.mov": "saison1/x_5.mp4" | "aucun" | "suite"}.
    d = {"serie": "...", "edits": {"edits/x.mov": valeur, ou null pour retirer}}.
    C'est ce qu'ecrivait annoter-edits.html, qui exigeait d'etre devant le PC."""
    serie, edits = d.get("serie"), d.get("edits")
    if not _morceau_sur(serie):
        return False, "serie"
    dossier = dossier_serie(serie)
    if not dossier:
        return False, "serie inconnue"
    if not isinstance(edits, dict) or not 1 <= len(edits) <= 2000:
        return False, "edits"
    propres = {}
    for court, v in edits.items():
        if not _chemin_sous_serie(dossier, court, VIDEO_EXT):
            return False, "edit inconnu"
        if v is None or v == "":
            propres[court] = None
        elif v in ("aucun", "suite") or _chemin_sous_serie(dossier, v, VIDEO_EXT):
            propres[court] = v
        else:
            return False, "episode inconnu"
    with _verrou_notes:
        fichier = os.path.join(dossier, ACCOMPAGNEMENT)
        try:
            data = _lire_pour_ecrire(fichier, {"version": 1, "serie": serie})
        except FichierAbime:
            return False, "fiche de la serie illisible: rien n'est ecrit"
        t = data.get("spoil_edits") if isinstance(data.get("spoil_edits"), dict) else {}
        for court, v in propres.items():
            if v is None:
                t.pop(court, None)
            else:
                t[court] = v
        if t:
            data["spoil_edits"] = t
        else:
            data.pop("spoil_edits", None)
        _ecrire(fichier, data)
    return True, ""


# ----------------------------------------------------------- les comptes ---
"""Un compte leger pour les invites: un pseudo et un mot de passe, rien d'autre.

Un lien Cloudflare temporaire est, pour le navigateur, un site neuf a chaque
lancement: tout ce qu'il rangeait (progression, edits vus, reglages) restait
sur l'ancien. Le compte garde ces infos ici, sur la machine de l'hote, et les
rend sur n'importe quel lien. Il est facultatif: sans lui, tout marche, mais
rien ne suit d'un lien a l'autre.

Rangement: comptes/<empreinte du pseudo>.json, hors de videos/ — jamais servi.
Le mot de passe n'y est pas: seulement son empreinte (PBKDF2, 200 000 tours,
avec un sel). La session tient dans un cookie HttpOnly, que la page ne lit pas;
le fichier n'en garde que l'empreinte."""
COOKIE = "netflox_session"
PSEUDO = re.compile(r"[A-Za-z0-9_.\- ]{3,24}$")
class _VerrouComptes:
    """Le verrou des comptes: celui des fils de ce partage, plus un fichier
    comptes/.verrou cree en exclusif, que l'app Netflox prend aussi (meme
    nom, memes regles, app/src/compte.rs). Sans lui, l'app et le partage
    relisaient le meme compte en meme temps, et le second effacait ce que le
    premier venait d'ecrire. Un verrou de plus de 10 s est un reste: il est
    repris. Au bout de 3 s on ecrit quand meme: jamais bloque pour de bon."""

    def __init__(self):
        self._fils = threading.Lock()
        self._fichier = None

    def __enter__(self):
        self._fils.acquire()
        self._fichier = None
        chemin = os.path.join(_dossier_comptes(), ".verrou")
        for _ in range(60):
            try:
                fd = os.open(chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, ("partage %d" % os.getpid()).encode("ascii"))
                os.close(fd)
                self._fichier = chemin
                break
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(chemin) > 10:
                        os.remove(chemin)
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
            except OSError:
                break                               # pas de dossier comptes/: rien a proteger
        return self

    def __exit__(self, *exc):
        if self._fichier:
            try:
                os.remove(self._fichier)
            except OSError:
                pass
            self._fichier = None
        self._fils.release()
        return False


_verrou_comptes = _VerrouComptes()
_verrou_essais = threading.Lock()               # les compteurs ci-dessous, lus et changes ensemble
_echecs = {}                                    # adresse -> heures des mots de passe rates
ECHECS_MAX, ECHECS_FENETRE = 8, 600             # 8 essais rates en 10 minutes: on fait attendre
_echecs_compte = {}                             # compte -> heures des essais rates, d'ou qu'ils viennent
COMPTES_MAX = 100                               # au-dela, plus d'inscription: demande a l'hote
DONNEES_MAX = 2 * 1024 * 1024                   # ce qu'un compte garde, au plus (apres fusion)
SAUVER_MAX, SAUVER_FENETRE = 60, 60             # envois par minute et par compte
_envois = {}


def _dossier_comptes():
    return os.path.join(RACINE, "comptes")


def _id_compte(pseudo):
    return hashlib.sha256(pseudo.strip().lower().encode("utf-8")).hexdigest()[:32]


def _hacher(mdp, sel):
    return hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), bytes.fromhex(sel), 200000).hex()


def _empreinte(jeton):
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


# Une session sert tant qu'elle sert: chaque passage (au plus une fois par
# jour) repousse son terme. Restee 120 jours sans servir, elle ne vaut plus
# rien — un cookie oublie sur un appareil prete ou vole finit par mourir.
SESSION_DUREE = 120 * 86400
MDP_MIN = 8                                     # pour les nouveaux mots de passe: les anciens restent valables


def _ouvrir_session(compte):
    """Un jeton neuf; on garde les 20 dernieres sessions (un compte, plusieurs appareils)."""
    jeton = secrets.token_urlsafe(32)
    s = compte.setdefault("sessions", {})
    s[_empreinte(jeton)] = int(time.time())
    for vieux in sorted(s, key=s.get)[:-20]:
        del s[vieux]
    return jeton


def _purger(table, fenetre):
    """Les adresses venues une fois ne restent pas en memoire indefiniment."""
    if len(table) < 200:
        return
    maintenant = time.time()
    for ip in [ip for ip, l in table.items() if not l or maintenant - max(l) > fenetre]:
        table.pop(ip, None)


def _qui(handler):
    """L'adresse de celui qui demande. L'en-tete du tunnel n'est cru que s'il
    arrive de cette machine (c'est la que tourne cloudflared): sur la box, un
    invite pouvait l'inventer et changer d'adresse a chaque essai. Une adresse
    IPv6 compte pour tout son bloc /64: chez soi, on en a des milliards, et
    en changer a chaque essai effacait les limites."""
    ip = handler.client_address[0]
    if ip in ("127.0.0.1", "::1") and handler.headers.get("Cf-Connecting-Ip"):
        ip = handler.headers.get("Cf-Connecting-Ip").strip()
    try:
        a = ipaddress.ip_address(ip)
        if a.version == 6 and not a.ipv4_mapped:
            return str(ipaddress.ip_network(ip + "/64", strict=False))
    except ValueError:
        pass
    return ip


_inscriptions = {}                              # adresse -> heures des comptes crees
INSCRIPTIONS_MAX, INSCRIPTIONS_FENETRE = 5, 3600


def _trop(table, handler, maximum, fenetre, compter=False, qui=None):
    """Trop d'essais recents ? Avec compter, l'essai est inscrit dans le meme
    geste, sous le verrou: avant, cent requetes lancees ensemble passaient
    toutes le controle avant que la premiere ne soit comptee."""
    qui = qui or _qui(handler)
    with _verrou_essais:
        maintenant = time.time()
        _purger(table, fenetre)
        l = [t for t in table.get(qui, []) if maintenant - t < fenetre]
        trop = len(l) >= maximum
        if compter and not trop:
            l.append(maintenant)
        table[qui] = l
        return trop


def _retirer_essai(table, qui):
    with _verrou_essais:
        l = table.get(qui)
        if l:
            l.pop()


def _trop_d_inscriptions(handler):
    return _trop(_inscriptions, handler, INSCRIPTIONS_MAX, INSCRIPTIONS_FENETRE)


def _trop_d_echecs(handler):
    return _trop(_echecs, handler, ECHECS_MAX, ECHECS_FENETRE, compter=True)


def _attente_compte(fid):
    """Un compte vise depuis mille adresses: apres 4 essais rates, chaque
    nouvel essai attend un peu plus (2 s, 4 s, 8 s... jusqu'a 2 min), quelle
    que soit l'adresse. Renvoie les secondes a attendre encore, ou 0."""
    with _verrou_essais:
        maintenant = time.time()
        l = [t for t in _echecs_compte.get(fid, []) if maintenant - t < 3600]
        _echecs_compte[fid] = l
        if len(l) < 4:
            return 0
        reste = min(120, 2 ** (len(l) - 3)) - (maintenant - l[-1])
        return max(0, int(math.ceil(reste)))


# Les votes: un invite qui note toute une saison d'affilee reste loin du
# plafond; un script qui inonde les fiches de faux votes s'y heurte.
_votes_recents = {}
VOTES_MAX, VOTES_FENETRE = 240, 600


def _trop_de_votes(handler):
    return _trop(_votes_recents, handler, VOTES_MAX, VOTES_FENETRE, compter=True)


def _nombre_de_comptes():
    try:
        return sum(1 for n in os.listdir(_dossier_comptes()) if n.endswith(".json") and FID.match(n[:-5]))
    except OSError:
        return 0


# Les cles qu'un compte garde: les memes que COMPTE_PREFIXES et COMPTE_CLES de
# js/16-compte.js (a changer ensemble). Le reste d'un envoi est ignore: un
# compte ne sert plus de disque a qui veut y ranger n'importe quoi.
COMPTE_PREFIXES = re.compile(r"(pg|rd|sc|oubli|fav|bilan)\.")
BILAN_CLE = re.compile(r"bilan\.\d{4}-\d{2}\.[a-z0-9]{6,12}$")
BILAN_JOUR = re.compile(r"\d\d$")
BILAN_MAX = {"j": 31, "s": 400, "n": 800}       # jours du mois, series, episodes relances


def _bilan_propre(v):
    """Le journal d'un mois sur un appareil (« Ton annee »): trois tables de
    nombres positifs, bornees, et ses deux dates."""
    if not isinstance(v, dict):
        return None
    out = {}
    for champ, maxi in BILAN_MAX.items():
        d = v.get(champ)
        if not isinstance(d, dict):
            continue
        propre = {}
        for k, x in d.items():
            if len(propre) >= maxi:
                break
            if isinstance(k, str) and 0 < len(k) <= 600 and _fini(x) and 0 <= x <= 86400 * 31 \
                    and (champ != "j" or BILAN_JOUR.match(k)):
                propre[k] = x
        out[champ] = propre
    for champ in ("d", "at"):
        if _fini(v.get(champ)):
            out[champ] = v[champ]
    return _horloge(out)
COMPTE_CLES = {"edvus", "edstats", "inviteId", "sublang", "subpos", "vol", "rate", "edMute", "edVol",
               "edRate", "svMode", "svDir", "rsize", "reglages", "avatar"}


def _avatar_propre(v):
    """L'avatar: une serie, le chemin de son affiche, un cadrage. Rien d'autre."""
    if v is None:
        return None
    if not isinstance(v, dict) or not isinstance(v.get("k"), str) or not 0 < len(v["k"]) <= 200:
        return False
    out = {"k": v["k"]}
    rel = v.get("rel")
    if isinstance(rel, str) and 0 < len(rel) <= 600 and ".." not in rel.split("/") and not rel.startswith("/") and ":" not in rel:
        out["rel"] = rel
    if _fini(v.get("y")):
        out["y"] = max(0, min(100, round(v["y"])))
    return out


def _fini(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _date(v):
    return v if _fini(v) else 0


AVANCE_MAX = 86400 * 1000                       # une horloge en avance de plus d'un jour: ramenee


def _horloge(fiche):
    """Un appareil dont l'horloge avance (un telephone regle a la main)
    gagnait toutes les fusions pendant des mois: son « at » venu du futur est
    ramene a l'heure du serveur."""
    maintenant = time.time() * 1000
    at = fiche.get("at")
    if _fini(at) and at > maintenant + AVANCE_MAX:
        fiche = dict(fiche, at=int(maintenant))
    return fiche


def donnees_propres(d):
    """Ce qu'un envoi apporte de valable: les cles connues, et pour les
    positions des objets aux nombres finis. Une valeur mal typee cassait la
    page des comptes (un « t » en texte, un « at » infini)."""
    out = {}
    for k, v in d.items():
        if not isinstance(k, str) or len(k) > 600:
            continue
        if k.startswith("bilan."):
            if BILAN_CLE.match(k):
                b = _bilan_propre(v) if v is not None else None
                if b is not None or v is None:
                    out[k] = b
        elif COMPTE_PREFIXES.match(k):
            if v is None:
                out[k] = None
            elif k.startswith("oubli."):
                if _fini(v):
                    out[k] = v
            elif isinstance(v, dict) and all(_fini(x) or isinstance(x, bool) for x in v.values()) and len(v) <= 12:
                out[k] = _horloge(v)
        elif k == "avatar":
            av = _avatar_propre(v)
            if av is not False:
                out[k] = av
        elif k in COMPTE_CLES:
            out[k] = v
    return out


def compte_inscrire(pseudo, mdp, donnees, handler=None):
    if handler is not None and _trop_d_inscriptions(handler):
        return None, "Trop de comptes créés d'ici : réessaie plus tard"
    if not isinstance(pseudo, str) or not PSEUDO.match(pseudo.strip()):
        return None, "Pseudo : 3 à 24 lettres, chiffres, espaces, . _ -"
    if not isinstance(mdp, str) or not MDP_MIN <= len(mdp) <= 200:
        return None, "Mot de passe : %d caractères au moins" % MDP_MIN
    fid = _id_compte(pseudo)
    fichier = os.path.join(_dossier_comptes(), fid + ".json")
    if handler is not None:
        # chaque essai compte, meme « deja pris »: sinon on sondait les pseudos a volonte
        _inscriptions.setdefault(_qui(handler), []).append(time.time())
    if os.path.exists(fichier):
        return None, "Ce pseudo est déjà pris"
    if _nombre_de_comptes() >= COMPTES_MAX:
        return None, "Ce partage a déjà tous les comptes qu'il peut garder : demande à l'hôte"
    donnees = donnees_propres(donnees) if isinstance(donnees, dict) else {}
    # 200 000 tours de PBKDF2 avant le verrou: sous lui, une rafale de
    # connexions bloquait les sauvegardes de tous les comptes
    sel = secrets.token_hex(16)
    empreinte = _hacher(mdp, sel)
    with _verrou_comptes:
        os.makedirs(_dossier_comptes(), exist_ok=True)
        if os.path.exists(fichier):
            return None, "Ce pseudo est déjà pris"
        maintenant = int(time.time())
        compte = {"pseudo": pseudo.strip(), "sel": sel, "hash": empreinte,
                  "cree": maintenant, "maj": maintenant,
                  "donnees": donnees if isinstance(donnees, dict) else {}, "sessions": {}}
        jeton = _ouvrir_session(compte)
        _ecrire(fichier, compte)
    return (compte, fid + "." + jeton), ""


SEL_FACTICE = secrets.token_hex(16)


def compte_connecter(handler, pseudo, mdp):
    if not isinstance(pseudo, str) or not isinstance(mdp, str) or not PSEUDO.match(pseudo.strip()) or len(mdp) > 200:
        return None, "Pseudo ou mot de passe incorrect"
    fid = _id_compte(pseudo)
    attente = _attente_compte(fid)
    if attente:
        return None, "Trop d'essais sur ce compte : réessaie dans %d s" % attente
    # l'essai est compte avant le calcul, et retire s'il est bon
    if _trop_d_echecs(handler):
        return None, "Trop d'essais : réessaie dans quelques minutes"
    fichier = os.path.join(_dossier_comptes(), fid + ".json")
    lu = _lire_ou(fichier, None)                # le calcul se fait hors du verrou
    # un pseudo inconnu coute le meme calcul: la duree ne dit plus s'il existe
    calcule = _hacher(mdp, lu.get("sel", "00") if lu else SEL_FACTICE)
    bon = bool(lu) and hmac.compare_digest(lu.get("hash", ""), calcule)
    if not bon:
        with _verrou_essais:
            _echecs_compte.setdefault(fid, []).append(time.time())
        journal("connexion ratee", _qui(handler), pseudo.strip())
        return None, "Pseudo ou mot de passe incorrect"
    # un ancien mot de passe trop court: plus accepte pour le compte de l'hote,
    # qui ecrit dans les fiches; signale pour les autres
    if len(mdp) < MDP_MIN and lu.get("hote"):
        journal("connexion refusee (mot de passe court)", _qui(handler), pseudo.strip())
        return None, ("Ce compte d'hôte a un mot de passe trop court (%d caractères au moins) : "
                      "change-le depuis la page des comptes, sur ton PC" % MDP_MIN)
    with _verrou_comptes:
        compte = _lire_ou(fichier, None)
        # le mot de passe a pu changer entre-temps (panneau des comptes)
        if not compte or compte.get("hash") != lu.get("hash"):
            return None, "Pseudo ou mot de passe incorrect"
        if len(mdp) < MDP_MIN:
            compte["faible"] = True
        jeton = _ouvrir_session(compte)
        _ecrire(fichier, compte)
    _retirer_essai(_echecs, _qui(handler))      # la bonne reponse ne compte pas comme un essai rate
    with _verrou_essais:
        _echecs_compte.pop(fid, None)
    journal("connexion", _qui(handler), compte.get("pseudo"))
    return (compte, fid + "." + jeton), ""


def moment_du_coeur(s):
    """Quand le coeur d'un edit a ete decide: jt (pose ou retire), sinon le
    like lui-meme (j est son heure), sinon jamais."""
    if not isinstance(s, dict):
        return 0
    return s.get("jt") or s.get("j") or 0


def fusionner_edstats(ancien, recent):
    """Les mesures d'un edit: celles de l'envoi recent, comme avant. Mais le
    coeur suit la decision la plus recente, d'ou qu'elle vienne: un appareil
    qui n'avait jamais vu le like l'effacait en renvoyant sa vieille fiche de
    l'edit, et les coups de coeur disparaissaient."""
    out = dict(ancien, **recent)
    for rel, s in out.items():
        a, r = ancien.get(rel), recent.get(rel)
        if not (isinstance(a, dict) and isinstance(r, dict)):
            continue
        gagnant = a if moment_du_coeur(a) > moment_du_coeur(r) else r
        if gagnant is not s:
            s = dict(s, j=gagnant.get("j") or 0)
            if gagnant.get("jt"):
                s["jt"] = gagnant["jt"]
            out[rel] = s
    return out


def fusionner_donnees(serveur, recu):
    """Ce que garde un compte quand plusieurs appareils l'envoient: avant,
    le dernier arrive ecrasait tout, et un telephone reste ouvert effacait
    ce qu'on venait de regarder sur l'ordinateur. Les positions datees: la
    plus recente. Les edits vus et leurs mesures: les deux, l'envoi recent
    l'emportant sur un meme edit. Les reglages: ceux de l'envoi."""
    out = dict(serveur) if isinstance(serveur, dict) else {}
    for k, v in recu.items():
        ici = out.get(k)
        if ici is None or v is None:
            if v is not None:
                out[k] = v
            continue
        if re.match(r"(pg|rd|sc|fav|bilan)\.", k) and isinstance(v, dict) and isinstance(ici, dict):
            # une date mal formee (texte, infini) dans un ancien compte comptait
            # comme une erreur et bloquait toutes ses sauvegardes: elle vaut 0
            if _date(v.get("at")) >= _date(ici.get("at")):
                out[k] = v
        elif k.startswith("oubli.") and isinstance(v, (int, float)) and isinstance(ici, (int, float)):
            out[k] = max(v, ici)
        elif k == "edstats" and isinstance(v, dict) and isinstance(ici, dict):
            out[k] = fusionner_edstats(ici, v)
        elif k == "edvus" and isinstance(v, dict) and isinstance(ici, dict):
            # les deux listes; pour chaque edit le plus fort (2: vu quand il etait permis)
            t = dict(ici, **v)
            for r, x in ici.items():
                if isinstance(x, (int, float)) and x > (t.get(r) if isinstance(t.get(r), (int, float)) else 0):
                    t[r] = x
            out[k] = t
        else:
            out[k] = v
    # une serie retiree de « Reprendre »: ses positions d'avant l'oubli partent.
    # L'appareil qui l'a retiree ne les envoie plus, mais le compte les gardait
    # et les rendait au prochain chargement.
    for k in list(out):
        m = re.match(r"(pg|rd|sc)\.(.+)", k)
        if not m or not isinstance(out[k], dict):
            continue
        serie = m.group(2).split("|" if m.group(1) == "sc" else "/")[0]
        oubli = out.get("oubli." + serie)
        if isinstance(oubli, (int, float)) and (out[k].get("at") or 0) <= oubli:
            del out[k]
    return out


def _session(handler):
    """Le compte du cookie, son fichier et son jeton; (None, None, None) sinon."""
    brut = handler.headers.get("Cookie")
    if not brut:
        return None, None, None
    try:
        c = http.cookies.SimpleCookie(brut)
    except http.cookies.CookieError:
        return None, None, None
    v = c.get(COOKIE)
    if not v or "." not in v.value:
        return None, None, None
    fid, jeton = v.value.split(".", 1)
    if not re.fullmatch(r"[0-9a-f]{32}", fid):
        return None, None, None
    fichier = os.path.join(_dossier_comptes(), fid + ".json")
    compte = _lire_ou(fichier, None)
    emp = _empreinte(jeton)
    sessions = (compte or {}).get("sessions") or {}
    if not compte or emp not in sessions:
        return None, None, None
    vu = sessions.get(emp) if isinstance(sessions.get(emp), (int, float)) else 0
    maintenant = int(time.time())
    if maintenant - vu > SESSION_DUREE:
        return None, None, None
    if maintenant - vu > 86400:                # elle sert encore: son terme recule
        try:
            with _verrou_comptes:
                frais = _lire_ou(fichier, None)
                if frais and emp in (frais.get("sessions") or {}):
                    frais["sessions"][emp] = maintenant
                    _ecrire(fichier, frais)
                    compte = frais
        except OSError:
            pass
    return compte, fichier, jeton


INVITE = re.compile(r"[A-Za-z0-9_-]{8,64}$")


def _invite_d_un_autre(iid, sauf_fid):
    """Cet identifiant de vote est-il celui d'un autre compte ?"""
    dossier = _dossier_comptes()
    try:
        noms = os.listdir(dossier)
    except OSError:
        return False
    for nom in noms:
        if not nom.endswith(".json") or not FID.match(nom[:-5]) or nom[:-5] == sauf_fid:
            continue
        c = _lire_ou(os.path.join(dossier, nom), None) or {}
        if (c.get("donnees") or {}).get("inviteId") == iid:
            return True
    return False


def _deplacer_votes(ancien, vers_hote=False, nouveau=None):
    try:
        return _deplacer_votes_(ancien, vers_hote, nouveau)
    except (OSError, ValueError, TypeError, AttributeError, FichierAbime):
        return 0


def _deplacer_votes_(ancien, vers_hote=False, nouveau=None):
    """Les votes d'invite d'un identifiant, dans toute la bibliotheque: rendus
    a un autre identifiant (le compte qui vient de se connecter), ou portes dans
    la fiche de l'hote. Une case deja prise chez le destinataire garde sa note:
    on retire seulement le vote en double. Renvoie le nombre de votes touches."""
    base = _base_media()
    if not base:
        return 0
    touches = 0
    with _verrou_notes:
        for serie in os.listdir(base):
            dossier = os.path.join(base, serie)
            f_inv = os.path.join(dossier, NOTES_INVITES)
            if not os.path.isfile(f_inv):
                continue
            try:
                inv = _lire_pour_ecrire(f_inv, {})
                fiche = _lire_pour_ecrire(os.path.join(dossier, ACCOMPAGNEMENT), {"version": 1, "serie": serie}) if vers_hote else None
            except FichierAbime:
                continue                          # un fichier abime: on n'y touche pas
            if not isinstance(inv.get("episodes", {}), dict):
                continue
            cibles = [("serie", None, inv.get("serie"))] + \
                     [("ep", rel, v) for rel, v in (inv.get("episodes") or {}).items()]
            change = fiche_change = False
            for genre, rel, votes in cibles:
                if not isinstance(votes, dict) or ancien not in votes:
                    continue
                note = votes.pop(ancien)
                touches += 1
                change = True
                if vers_hote:
                    if genre == "serie":
                        if not fiche.get("note"):
                            fiche["note"] = note; fiche_change = True
                    else:
                        t = fiche.get("notes_episodes") if isinstance(fiche.get("notes_episodes"), dict) else {}
                        if not t.get(rel):
                            t[rel] = note; fiche["notes_episodes"] = t; fiche_change = True
                elif nouveau and nouveau not in votes:
                    votes[nouveau] = note
            if not change:
                continue
            if isinstance(inv.get("serie"), dict) and not inv["serie"]:
                inv.pop("serie")
            eps = inv.get("episodes")
            if isinstance(eps, dict):
                for rel in [r for r, v in eps.items() if not v]:
                    del eps[rel]
                if not eps:
                    inv.pop("episodes")
            _ecrire(f_inv, inv)
            if fiche_change:
                _ecrire(os.path.join(dossier, ACCOMPAGNEMENT), fiche)
    return touches


# ------------------------------------------------- gestion des comptes -----
"""La page comptes.html, servie a la seule machine de l'hote: qui a un compte,
ce qu'il a regarde et note, et de quoi l'aider — nouveau mot de passe,
deconnecter ses appareils, renommer, supprimer. Rien n'est jamais efface pour
de bon: un compte supprime part dans comptes/supprimes/."""
FID = re.compile(r"[0-9a-f]{32}$")


def _episodes_par_serie():
    """Le nombre d'episodes de chaque serie, d'apres l'index (edits exclus)."""
    data = _lire_ou(os.path.join(RACINE, MANIFESTE), {})
    out = {}
    for f in data.get("files") or []:
        rel = f[0] if isinstance(f, list) and f else ""
        parts = rel.split("/")
        ext = rel.rsplit(".", 1)[-1].lower() if "." in rel else ""
        if len(parts) < 2 or ext not in VIDEO_EXT or any(p.lower() in HORS_EPISODES for p in parts[1:-1]):
            continue
        out[parts[0]] = out.get(parts[0], 0) + 1
    return out


POSITIONS_OUBLI = 180 * 86400 * 1000             # une position d'episode disparu depuis six mois


def purger_positions():
    """Au lancement: dans chaque compte, les positions d'episodes qui ne sont
    plus dans la bibliotheque (renommes, supprimes) et n'ont pas bouge depuis
    six mois partent. Le compte ne faisait que grossir, et chaque appareil le
    retelechargeait. Un episode encore la, ou vu recemment, ne bouge pas.
    Rend le nombre de positions retirees."""
    data = _lire_ou(os.path.join(RACINE, MANIFESTE), {})
    connus = {f[0] for f in data.get("files") or [] if isinstance(f, list) and f and isinstance(f[0], str)}
    if not connus:
        return 0                                  # pas d'index: on ne sait pas ce qui existe
    limite = time.time() * 1000 - POSITIONS_OUBLI
    dossier = _dossier_comptes()
    try:
        noms = [n for n in os.listdir(dossier) if n.endswith(".json") and FID.match(n[:-5])]
    except OSError:
        return 0
    retirees = 0
    for nom in noms:
        fichier = os.path.join(dossier, nom)
        try:
            with _verrou_comptes:
                compte = _lire_ou(fichier, None)
                donnees = (compte or {}).get("donnees")
                if not isinstance(donnees, dict):
                    continue
                vieilles = [k for k, v in donnees.items()
                            if k.startswith("pg.") and k[3:] not in connus
                            and isinstance(v, dict) and _date(v.get("at")) < limite]
                if vieilles:
                    for k in vieilles:
                        del donnees[k]
                    _ecrire(fichier, compte)
                    retirees += len(vieilles)
        except OSError:
            continue
    return retirees


def _votes_de(iid):
    """Les notes posees par un identifiant d'invite, serie par serie."""
    base = _base_media()
    out = []
    if not base or not iid:
        return out
    for serie in sorted(os.listdir(base)):
        inv = lire_notes_invites(os.path.join(base, serie)) or {}
        if iid in (inv.get("serie") or {}):
            out.append({"serie": serie, "episode": None, "note": inv["serie"][iid]})
        for rel, votes in (inv.get("episodes") or {}).items():
            if iid in votes:
                out.append({"serie": serie, "episode": rel, "note": votes[iid]})
    return out


def _nb(v):
    """Un nombre fini, sinon 0: une valeur mal typee ne casse plus la page."""
    return v if _fini(v) else 0


def _resume_compte(fid, c):
    d = c.get("donnees") if isinstance(c.get("donnees"), dict) else {}
    vus = en_cours = 0
    dernier = _nb(c.get("maj"))
    series = set()
    for k, v in d.items():
        if k.startswith("pg.") and isinstance(v, dict):
            series.add(k[3:].split("/", 1)[0])
            if v.get("done"): vus += 1
            elif _nb(v.get("t")) > 20: en_cours += 1
            dernier = max(dernier, int(_nb(v.get("at")) / 1000))
    return {"id": fid, "pseudo": str(c.get("pseudo") or "?"), "cree": _nb(c.get("cree")), "actif": dernier,
            "hote": bool(c.get("hote")), "faible": bool(c.get("faible")),
            "appareils": len(c.get("sessions") or {}) if isinstance(c.get("sessions"), dict) else 0,
            "vus": vus, "enCours": en_cours, "series": len(series),
            "avatar": _avatar_propre(d.get("avatar")) or None}


def admin(action, d):
    dossier = _dossier_comptes()
    if action == "liste":
        out = []
        if os.path.isdir(dossier):
            for nom in os.listdir(dossier):
                if nom.endswith(".json") and FID.match(nom[:-5]):
                    c = _lire_ou(os.path.join(dossier, nom), None)
                    try:
                        if c:
                            out.append(_resume_compte(nom[:-5], c))
                        else:
                            raise ValueError
                    except Exception:
                        # un compte illisible a sa ligne (et son bouton Supprimer), au lieu de tout casser
                        out.append({"id": nom[:-5], "pseudo": "compte illisible", "cree": 0, "actif": 0,
                                    "hote": False, "faible": False, "appareils": 0, "vus": 0, "enCours": 0,
                                    "series": 0, "illisible": True})
        out.sort(key=lambda x: -(x["actif"] or 0))
        base = _base_media()
        return {"ok": True, "comptes": out, "base": (os.path.basename(base.rstrip("/\\")) + "/") if base else "videos/"}

    fid = d.get("id")
    if not isinstance(fid, str) or not FID.match(fid):
        return {"ok": False, "erreur": "compte inconnu"}
    fichier = os.path.join(dossier, fid + ".json")
    with _verrou_comptes:
        c = _lire_ou(fichier, None)
        if not c and action == "supprimer" and os.path.isfile(fichier):
            c = {}                                  # un compte illisible se supprime quand meme
        if c is None:
            return {"ok": False, "erreur": "compte inconnu"}

        if action == "detail":
            totaux = _episodes_par_serie()
            par = {}
            for k, v in (c.get("donnees") or {}).items():
                if not (k.startswith("pg.") and isinstance(v, dict)):
                    continue
                rel = k[3:]
                serie = rel.split("/", 1)[0]
                s = par.setdefault(serie, {"serie": serie, "total": totaux.get(serie, 0), "vus": 0, "episodes": []})
                pct = round(100 * _nb(v.get("t")) / _nb(v.get("d"))) if _nb(v.get("d")) > 0 else 0
                s["episodes"].append({"rel": rel.split("/", 1)[1] if "/" in rel else rel,
                                      "vu": bool(v.get("done")), "pct": max(0, min(100, pct)), "at": _nb(v.get("at"))})
                if v.get("done"):
                    s["vus"] += 1
            for s in par.values():
                s["episodes"].sort(key=lambda e: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", e["rel"])])
            iid = (c.get("donnees") or {}).get("inviteId")
            return {"ok": True, "compte": _resume_compte(fid, c),
                    "series": sorted(par.values(), key=lambda s: -max([e["at"] or 0 for e in s["episodes"]] or [0])),
                    "notes": _votes_de(iid) if isinstance(iid, str) else []}

        if action == "donnees":
            # « Telecharger ses donnees » (comptes.html): ce que le compte garde,
            # sans le mot de passe ni les sessions
            iid = (c.get("donnees") or {}).get("inviteId")
            return {"ok": True, "pseudo": str(c.get("pseudo") or ""), "donnees": c.get("donnees") or {},
                    "notes": _votes_de(iid) if isinstance(iid, str) else []}

        if action == "mdp":
            mdp = d.get("mdp")
            if not isinstance(mdp, str) or not MDP_MIN <= len(mdp) <= 200:
                return {"ok": False, "erreur": "Mot de passe : %d caractères au moins" % MDP_MIN}
            c["sel"] = secrets.token_hex(16)
            c["hash"] = _hacher(mdp, c["sel"])
            c.pop("faible", None)
            c["sessions"] = {}                     # un nouveau mot de passe deconnecte partout
            _ecrire(fichier, c)
            return {"ok": True}
        if action == "deconnecter":
            c["sessions"] = {}
            _ecrire(fichier, c)
            return {"ok": True}
        if action == "hote":
            if d.get("actif"): c["hote"] = True
            else: c.pop("hote", None)
            _ecrire(fichier, c)
            return {"ok": True}
        if action == "renommer":
            pseudo = d.get("pseudo")
            if not isinstance(pseudo, str) or not PSEUDO.match(pseudo.strip()):
                return {"ok": False, "erreur": "Pseudo : 3 à 24 lettres, chiffres, espaces, . _ -"}
            nouveau = _id_compte(pseudo)
            cible = os.path.join(dossier, nouveau + ".json")
            if nouveau != fid and os.path.exists(cible):
                return {"ok": False, "erreur": "Ce pseudo est déjà pris"}
            c["pseudo"] = pseudo.strip()
            c["sessions"] = {}                     # le cookie porte l'ancien nom de fichier
            _ecrire(cible, c)
            if nouveau != fid:
                os.remove(fichier)
            return {"ok": True, "id": nouveau}
        if action == "supprimer":
            corbeille = os.path.join(dossier, "supprimes")
            os.makedirs(corbeille, exist_ok=True)
            os.replace(fichier, os.path.join(corbeille, "%s-%d.json" % (fid, int(time.time()))))
            return {"ok": True}
    return {"ok": False, "erreur": "action inconnue"}


def _cookie(handler, valeur, age):

    """HttpOnly: la page ne le voit pas. Secure des qu'on arrive en https
    (le tunnel): un cookie de session ne voyage pas en clair."""
    https = "https" in (handler.headers.get("Cf-Visitor") or "") or \
            handler.headers.get("X-Forwarded-Proto") == "https"
    return "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax%s" % (
        COOKIE, valeur, age, "; Secure" if https else "")


def purger_supprimes():
    """Un compte supprime reste un mois dans comptes/supprimes/ (une erreur se
    rattrape), puis disparait pour de bon."""
    dossier = os.path.join(_dossier_comptes(), "supprimes")
    try:
        for nom in os.listdir(dossier):
            chemin = os.path.join(dossier, nom)
            if os.path.isfile(chemin) and time.time() - os.path.getmtime(chemin) > 30 * 86400:
                os.remove(chemin)
    except OSError:
        pass


# ------------------------------------------------ l'index tenu a jour -----
REINDEX_DELAI = 180


_videos_indexees = set()
_sous_titres = []            # les sous-titres de l'index: ou chercher une replique
_repliques = None


def chercher_repliques(q, langue):
    """La recherche dans les dialogues (outils/repliques.py), sur les
    sous-titres de l'index. Lus a la premiere recherche, puis gardes."""
    global _repliques
    base = _base_media()
    if base is None:
        return {"resultats": [], "total": 0, "tronque": False}
    if _repliques is None or _repliques.racine != base:
        import repliques
        _repliques = repliques.Repliques(base, lambda: list(_sous_titres))
    return _repliques.chercher(q, langue)


def noter_nouveaux_episodes():
    """Passe notes_imdb sur la bibliotheque, sans rien afficher: la page
    reprend les fiches a la prochaine demande de l'index."""
    try:
        import notes_imdb
        notes_imdb.VERROU_FICHES = _verrou_notes   # l'hote peut noter pendant ce temps
        notes_imdb.maj(log=lambda m: None)
    except Exception:
        pass
    mesurer_edits_en_fond()


_mesure_en_cours = threading.Lock()


def mesurer_edits_en_fond():
    """Le niveau sonore des edits pas encore mesures (outils/mesurer_edits.py),
    dans un fil a part: ffmpeg prend quelques secondes par edit, et le partage
    ne doit pas attendre. Deja mesures (meme taille, meme date): sautes.
    La page reprend les fiches a la prochaine demande de l'index."""
    def tourner():
        if not _mesure_en_cours.acquire(blocking=False):
            return                               # une mesure tourne deja
        try:
            import mesurer_edits
            mesurer_edits.RACINE = RACINE
            mesurer_edits.VERROU_FICHES = _verrou_notes
            mesurer_edits.maj(log=lambda m: None)
        except Exception:
            pass
        finally:
            _mesure_en_cours.release()
    threading.Thread(target=tourner, daemon=True).start()


def reindexer_en_continu():
    """Toutes les 3 minutes, l'index est refait: un episode ajoute pendant le
    partage apparait sans relancer (la page relit l'index quand on revient
    sur l'onglet, ou au rechargement). Le fichier peut etre en cours d'envoi
    a un invite — Windows refuse alors de le remplacer: on reessaie."""
    while True:
        time.sleep(REINDEX_DELAI)
        # un echec se dit dans la console: avant, l'index pouvait cesser de
        # suivre le disque pendant tout le partage sans un mot
        for essai in range(5):
            try:
                avant = set(_videos_indexees)
                with _verrou_index:
                    construire_index(ignorer_frais=True)
                # des episodes en plus: leurs notes et titres IMDb tout de suite,
                # plutot qu'au prochain lancement du partage
                if avant and _videos_indexees - avant:
                    noter_nouveaux_episodes()
                break
            except PermissionError:
                if essai == 4:
                    annonce("      " + couleur("↳ index pas mis à jour (fichier occupé) : nouvel essai dans 3 min", "90"))
                time.sleep(2)
            except Exception as e:
                annonce("      " + couleur("↳ index pas mis à jour : %s" % e, "90"))
                break


# ------------------------------------------------ sauvegarde au lancement --
SAUVEGARDES = "sauvegardes-auto"
SAUVEGARDES_GARDEES = 60          # quelques Mo en tout: autant remonter loin
SAUVEGARDES_SEMAINES = 13         # et, plus loin, une par semaine sur trois mois
DERNIERE_SAUVEGARDE = {"dossier": None, "erreurs": [], "illisibles": [], "retrecies": []}


def a_garder(noms, recentes=None, semaines=None):
    """Les sauvegardes a garder: les `recentes` dernieres, plus la plus
    recente de chacune des `semaines` semaines d'avant. Avec une tache
    horaire, 60 copies ne remontaient qu'a deux jours et demi: une fiche videe
    par erreur sortait de toutes les copies avant qu'on s'en apercoive."""
    recentes = SAUVEGARDES_GARDEES if recentes is None else recentes
    semaines = SAUVEGARDES_SEMAINES if semaines is None else semaines
    noms = sorted(noms)
    garde = set(noms[-recentes:]) if recentes else set()
    vues = {}
    for nom in reversed(noms):
        try:
            jour = time.strptime(nom[:10], "%Y-%m-%d")
        except ValueError:
            garde.add(nom)                      # un dossier qu'on n'a pas fait: on n'y touche pas
            continue
        semaine = time.strftime("%G-%V", jour)
        if semaine not in vues:
            vues[semaine] = nom
    for semaine in sorted(vues)[-semaines:]:
        garde.add(vues[semaine])
    return garde


CONTENU, COMPLET = "contenu.json", "complet"
HORS_DISQUE = "derniere-hors-disque.json"       # ecrit par outils/sauvegarder.py --vers


def _contenu(dossier):
    """Les fichiers d'une sauvegarde et leurs empreintes, ou None."""
    try:
        with open(os.path.join(dossier, CONTENU), encoding="utf-8") as f:
            return json.load(f).get("fichiers")
    except (OSError, ValueError, AttributeError):
        return None


def _derniere_sauvegarde_complete(racine, exclure=None):
    try:
        noms = sorted((d for d in os.listdir(racine) if d != exclure and os.path.isfile(os.path.join(racine, d, COMPLET))),
                      reverse=True)
    except OSError:
        return None
    return os.path.join(racine, noms[0]) if noms else None


def etat_hors_disque():
    """(jours depuis la derniere copie hors disque reussie, destination), ou
    (None, None) si aucune n'a jamais ete faite."""
    try:
        with open(os.path.join(RACINE, SAUVEGARDES, HORS_DISQUE), encoding="utf-8") as f:
            d = json.load(f)
        return (time.time() - float(d["reussie"])) / 86400, d.get("destination")
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def sauvegarder_au_lancement():
    """A chaque lancement, une copie des fiches de series, des notes des
    invites et des comptes (supprimes compris), dans sauvegardes-auto/<date>/.
    On garde les 60 dernieres. Quelques centaines de Ko a chaque fois: les
    videos n'y vont pas. Les copies « .avant-app.json » (reliquat d'une
    migration) n'y vont plus: elles grossissaient chaque sauvegarde pour rien."""
    racine = os.path.join(RACINE, SAUVEGARDES)
    # deux lancements dans la meme seconde ne se marchent plus dessus
    dest = os.path.join(racine, time.strftime("%Y-%m-%d_%H-%M-%S") + "-%03d" % (int(time.time() * 1000) % 1000))
    base = _base_media()
    n = 0
    # Une fiche verrouillee ou un disque plein n'arretent plus tout en silence:
    # chaque echec est compte et note (DERNIERE_SAUVEGARDE, sauvegarde.log), et
    # chaque copie est relue: une fiche abimee se signale au lieu d'etre gardee
    # sans un mot.
    erreurs, illisibles, retrecies = [], [], []
    DERNIERE_SAUVEGARDE.update(dossier=dest, erreurs=erreurs, illisibles=illisibles, retrecies=retrecies)

    contenu = {}

    def copier(src, dossier_cible, nom):
        nonlocal n
        try:
            os.makedirs(dossier_cible, exist_ok=True)
            cible = os.path.join(dossier_cible, nom)
            shutil.copy2(src, cible)
            n += 1
            with open(cible, "rb") as f:
                brut = f.read()
            contenu[os.path.relpath(cible, dest).replace(os.sep, "/")] = [len(brut), hashlib.sha256(brut).hexdigest()]
            try:
                json.loads(brut.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                illisibles.append(os.path.relpath(src, RACINE))
        except OSError as e:
            erreurs.append("%s : %s" % (os.path.relpath(src, RACINE), e))

    try:
        series = os.listdir(base) if base else []
    except OSError as e:
        series = []
        erreurs.append("videos : %s" % e)
    for serie in series:
        for nom in (ACCOMPAGNEMENT, NOTES_INVITES):
            src = os.path.join(base, serie, nom)
            if os.path.isfile(src):
                copier(src, os.path.join(dest, "videos", serie), nom)
    # les comptes supprimes ne sont plus copies: ils ne survivaient jamais a leur suppression
    comptes = _dossier_comptes()
    if os.path.isdir(comptes):
        try:
            noms = os.listdir(comptes)
        except OSError as e:
            noms = []
            erreurs.append("comptes : %s" % e)
        for nom in noms:
            if nom.endswith(".json") and not nom.endswith(".avant-app.json"):
                copier(os.path.join(comptes, nom), os.path.join(dest, "comptes"), nom)
    if erreurs or illisibles:
        try:
            os.makedirs(dest, exist_ok=True)
            with open(os.path.join(dest, "sauvegarde.log"), "w", encoding="utf-8") as f:
                for e in erreurs:
                    f.write("ECHEC %s\n" % e)
                for i in illisibles:
                    f.write("ILLISIBLE %s (copiee telle quelle)\n" % i)
        except OSError:
            pass
    # rien n'a bouge depuis la precedente (meme fichiers, memes empreintes): pas
    # de dossier de plus — avec une tache horaire, 60 copies identiques
    # chassaient les seules qui comptaient
    precedente = _derniere_sauvegarde_complete(racine, exclure=os.path.basename(dest))
    avant = (_contenu(precedente) or {}) if precedente else {}
    # une fiche qui perd plus de la moitie de son poids d'une copie a l'autre:
    # videe par erreur ? On le dit tant que la bonne copie est encore la.
    for rel, (taille, _h) in contenu.items():
        p = avant.get(rel)
        if p and p[0] > 2048 and taille < p[0] * 0.5:
            retrecies.append("%s (%d Ko -> %d Ko)" % (rel, p[0] // 1024, taille // 1024))
    if retrecies:
        try:
            os.makedirs(dest, exist_ok=True)
            with open(os.path.join(dest, "sauvegarde.log"), "a", encoding="utf-8") as f:
                for r in retrecies:
                    f.write("RETRECIE %s, la copie d'avant : %s\n" % (r, os.path.basename(precedente)))
        except OSError:
            pass
    if precedente and not erreurs and not illisibles and avant == contenu:
        shutil.rmtree(dest, ignore_errors=True)
        DERNIERE_SAUVEGARDE["dossier"] = precedente
        return n
    if os.path.isdir(dest):
        try:
            with open(os.path.join(dest, CONTENU), "w", encoding="utf-8") as f:
                json.dump({"fichiers": contenu, "erreurs": len(erreurs) + len(illisibles)}, f, ensure_ascii=False)
            # en dernier: une copie sans ce fichier a ete coupee en route
            open(os.path.join(dest, COMPLET), "w").close()
        except OSError as e:
            erreurs.append("contenu : %s" % e)
    try:
        anciennes = [d for d in os.listdir(racine) if os.path.isdir(os.path.join(racine, d))]
        garde = a_garder(anciennes)
        for vieille in anciennes:
            if vieille not in garde:
                shutil.rmtree(os.path.join(racine, vieille), ignore_errors=True)
    except OSError:
        pass
    return n


# --------------------------------------------------- affiches allegees -----
"""Certaines jaquettes pesent 5 Mo pour 168 px affiches: en 4G, l'accueil
mettait des dizaines de secondes. La page demande ?mini=400 (vignettes),
?mini=800 (une vignette sur un ecran dense: telephone, 4K) ou ?mini=1280
(grandes images de fond): le serveur en fait une fois une copie
reduite en JPEG, rangee dans cache-affiches/, et la sert ensuite telle quelle.
L'original n'est jamais touche."""
CACHE_AFFICHES = "cache-affiches"
TAILLES_MINI = ("400", "800", "1280")            # les seules copies faites: pas une par largeur demandee
CACHE_AFFICHES_MAX = 500 * 1024 * 1024
_verrou_affiches = threading.Lock()
_verrous_affiche = {}                           # un verrou par copie: deux affiches se font en meme temps


def _verrou_de(cle):
    with _verrou_affiches:
        v = _verrous_affiche.get(cle)
        if v is None:
            if len(_verrous_affiche) > 2000:
                _verrous_affiche.clear()
            v = _verrous_affiche[cle] = threading.Lock()
        return v


CACHE_OUBLI = 90 * 86400                        # une copie qui n'a pas servi depuis 90 jours
_deja_legeres = set()                           # les affiches que l'original sert tel quel


def purger_cache_affiches():
    """Au lancement: les copies qui n'ont pas servi depuis 90 jours partent
    (une affiche changee laissait l'ancienne pour toujours), puis, au-dela de
    500 Mo, les plus anciennes. Elles se refont a la demande."""
    dossier = os.path.join(RACINE, CACHE_AFFICHES)
    try:
        fichiers = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(dossier) if e.is_file()]
    except OSError:
        return
    limite = time.time() - CACHE_OUBLI
    restants = []
    for date, taille, chemin in fichiers:
        if date < limite:
            try:
                os.remove(chemin)
                continue
            except OSError:
                pass
        restants.append((date, taille, chemin))
    total = sum(t for _, t, _ in restants)
    for _, taille, chemin in sorted(restants):
        if total <= CACHE_AFFICHES_MAX:
            break
        try:
            os.remove(chemin)
            total -= taille
        except OSError:
            pass


def _a_servi(chemin):
    """Une copie du cache vient de servir: sa date avance (une fois par jour
    au plus), pour que la purge des 90 jours ne retire que l'inutile."""
    try:
        if time.time() - os.path.getmtime(chemin) > 86400:
            os.utime(chemin, None)
    except OSError:
        pass


def affiche_reduite(chemin, largeur):
    """Le chemin de la copie reduite, ou None (pas de Pillow, image deja
    petite, ou illisible: on servira l'original)."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        st = os.stat(chemin)
    except OSError:
        return None
    cle = hashlib.sha256(("%s|%d|%d|%d" % (chemin, st.st_mtime_ns, st.st_size, largeur)).encode("utf-8")).hexdigest()[:24]
    if cle in _deja_legeres:
        return None
    cible = os.path.join(RACINE, CACHE_AFFICHES, cle + ".jpg")
    if os.path.isfile(cible):
        return cible
    with _verrou_de(cle):
        if os.path.isfile(cible):
            return cible
        try:
            with Image.open(chemin) as im:
                if im.width <= largeur and st.st_size < 400 * 1024:
                    if len(_deja_legeres) > 5000:
                        _deja_legeres.clear()
                    _deja_legeres.add(cle)
                    return None                  # deja legere: l'original fait l'affaire
                im = im.convert("RGB")
                im.thumbnail((largeur, largeur * 3))
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                tmp = _tmp_unique(cible)
                try:
                    im.save(tmp, "JPEG", quality=82, optimize=True, progressive=True)
                    os.replace(tmp, cible)
                finally:
                    if os.path.exists(tmp):
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
                return cible
        except Exception:
            return None


# ------------------------------------------- vignettes et couvertures -----
"""Par le lien, la vignette d'un episode se faisait dans le telephone de
l'invite: il lisait l'en-tete et un morceau de la video (souvent plusieurs Mo
en 1080p) a travers le tunnel, pour chaque episode, et tout recommencait au
lien suivant (une nouvelle adresse = un nouveau stockage). Le serveur la fait
une fois avec ffmpeg (une image a 22 %, 320 px de large, ~15 Ko) et la range
dans cache-affiches/ avec les affiches reduites: meme purge au-dela de 500 Mo."""
_FFMPEG = shutil.which("ffmpeg")
_vignettes_en_cours = threading.Semaphore(2)    # deux ffmpeg au plus: le partage reste fluide
_DUREE = re.compile(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)")


def _duree_video(chemin):
    r = subprocess.run([_FFMPEG, "-hide_banner", "-nostdin", "-i", chemin],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    m = _DUREE.search(r.stderr or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def vignette_episode(chemin):
    """Le chemin de la vignette (JPEG 320 px), ou None: pas de ffmpeg, video
    illisible. La page retombe alors sur sa facon a elle."""
    if not _FFMPEG:
        return None
    try:
        st = os.stat(chemin)
    except OSError:
        return None
    cle = "v" + hashlib.sha256(("%s|%d|%d" % (chemin, st.st_mtime_ns, st.st_size)).encode("utf-8")).hexdigest()[:24]
    cible = os.path.join(RACINE, CACHE_AFFICHES, cle + ".jpg")
    if os.path.isfile(cible):
        return cible
    with _verrou_de(cle):
        if os.path.isfile(cible):
            return cible
        with _vignettes_en_cours:
            try:
                duree = _duree_video(chemin)
                t = max(0.0, (duree or 10) * 0.22)
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                tmp = cible + ".%d.tmp.jpg" % threading.get_ident()
                r = subprocess.run([_FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                                    "-ss", "%.2f" % t, "-i", chemin, "-frames:v", "1",
                                    "-vf", "scale=320:-2", "-q:v", "5", tmp],
                                   capture_output=True, timeout=30,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if r.returncode or not os.path.isfile(tmp) or os.path.getsize(tmp) < 200:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    return None
                os.replace(tmp, cible)
                return cible
            except (OSError, subprocess.SubprocessError, ValueError):
                return None


# ------------------------------------------------- telecharger un episode --
"""« Télécharger l'épisode » (le menu d'un episode): un vrai fichier pour
l'appareil. Un MP4 avec ses sous-titres ranges dedans comme des pistes qu'on
allume ou non (mov_text), pas incrustes dans l'image, et la VF quand elle vit
dans un fichier a cote (audio/<episode>.fr.m4a). Rien n'est reencode: ffmpeg
recopie les pistes telles quelles.

En deux temps, parce qu'un gros episode met du temps a s'assembler et que
Cloudflare coupe une reponse qui ne commence pas sous 100 s: la page demande
la preparation (POST /__telecharger), suit l'avancee (GET /__telecharger?id=),
puis recupere le fichier fini (GET /__telecharger/<id>/<nom>.mp4) avec sa
taille et la reprise (Range): une coupure de reseau ne recommence pas tout.
Le fichier assemble attend trois heures dans cache-telechargements/, puis
part; ceux d'un partage precedent partent a la premiere demande."""
CACHE_TELECHARGEMENTS = "cache-telechargements"
TELECHARGEMENT_GARDE = 3 * 3600
TELECHARGEMENTS_MAX = 4                         # en attente ou en cours, pour tout le partage
_FFPROBE = shutil.which("ffprobe")
_prets = {}                                     # id -> la preparation
_verrou_prets = threading.Lock()
_assemblages = threading.Semaphore(1)           # un ffmpeg a la fois: il lit et ecrit tout l'episode
ISO_639_2 = {"fr": "fre", "en": "eng", "es": "spa", "de": "ger", "it": "ita", "pt": "por", "ja": "jpn",
             "ko": "kor", "zh": "chi", "ru": "rus", "ar": "ara", "nl": "dut", "pl": "pol", "tr": "tur",
             "sv": "swe", "no": "nor", "da": "dan", "fi": "fin", "el": "gre", "he": "heb", "hi": "hin",
             "cs": "cze", "hu": "hun", "ro": "rum", "uk": "ukr", "th": "tha", "vi": "vie", "id": "ind"}
NOMS_LANGUES = {"fre": "Français", "eng": "Anglais", "spa": "Espagnol", "ger": "Allemand", "ita": "Italien",
                "por": "Portugais", "jpn": "Japonais", "kor": "Coréen", "chi": "Chinois", "rus": "Russe",
                "ara": "Arabe", "dut": "Néerlandais"}
# ce qu'un MP4 garde tel quel; le reste (vorbis, pcm d'un .wav...) passe en AAC
AUDIO_MP4 = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}


def _media_du_partage(url, exts):
    """Le chemin sur le disque d'un media que la page a le droit de lire (les
    regles d'autorise(): videos/ seulement, aucun « .. », sous le dossier du
    projet), avec ses morceaux; None sinon."""
    if not isinstance(url, str) or len(url) > 2000:
        return None
    chemin = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    if not chemin.startswith("/"):
        return None
    rel = chemin[1:]
    morceaux = rel.split("/")
    if (len(morceaux) < 3 or "\\" in rel or "\x00" in rel or
            any(m in ("", ".", "..") or ":" in m or m.endswith((".", " ")) for m in morceaux)):
        return None
    if morceaux[0].lower() not in DOSSIERS_MEDIA:
        return None
    ext = morceaux[-1].rsplit(".", 1)[-1].lower() if "." in morceaux[-1] else ""
    if ext not in exts:
        return None
    plein = os.path.join(RACINE, *morceaux)
    if not _sous_racine(plein) or not os.path.isfile(plein):
        return None
    return plein, morceaux


def _langue_piste(nom):
    """« episode.fr.vtt » -> ("fre", "fr"): la langue est le suffixe avant
    l'extension (fr, fr2, en-forced...), comme le rattachement de la page."""
    base = nom.rsplit(".", 1)[0]
    suffixe = base.rsplit(".", 1)[-1].lower() if "." in base else ""
    m = re.match(r"[a-z]{2,3}", suffixe)
    code = m.group(0) if m else ""
    iso = ISO_639_2.get(code, code if len(code) == 3 else "und")
    return iso, suffixe


def _sonder(chemin):
    """Les pistes et la duree d'un fichier, par ffprobe; {} s'il n'est pas la."""
    if not _FFPROBE:
        return {}
    try:
        r = subprocess.run([_FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", chemin],
                           capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(r.stdout.decode("utf-8", "replace") or "{}") if r.returncode == 0 else {}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def _nom_fichier(nom, video):
    """Un nom de fichier sur tous les appareils: sans / \\ : * ? " < > |, ni
    point final (Windows), 120 caracteres au plus. A defaut, celui de la video."""
    nom = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]+', " ", nom if isinstance(nom, str) else "")
    nom = re.sub(r"\s+", " ", nom).strip(" .")[:120].strip(" .")
    return (nom or os.path.splitext(os.path.basename(video))[0]) + ".mp4"


def _purger_telechargements():
    """Le menage: ce qui est servi depuis plus de trois heures, et ce qu'un
    partage precedent a laisse (aucune preparation en memoire ne le connait)."""
    dossier = os.path.join(RACINE, CACHE_TELECHARGEMENTS)
    maintenant = time.time()
    with _verrou_prets:
        for i, p in list(_prets.items()):
            if p["etat"] in ("pret", "erreur") and maintenant - p["fini"] > TELECHARGEMENT_GARDE:
                del _prets[i]
        connus = {os.path.basename(p["chemin"]) for p in _prets.values()} | \
                 {os.path.basename(p["chemin"]) + ".part.mp4" for p in _prets.values()} | \
                 {os.path.basename(p["chemin"]) + ".log" for p in _prets.values()}
    try:
        noms = os.listdir(dossier)
    except OSError:
        return
    for n in noms:
        if n not in connus:
            try:
                os.remove(os.path.join(dossier, n))
            except OSError:
                pass


def preparer_telechargement(d):
    """Lance (ou retrouve) l'assemblage d'un episode. Renvoie (reponse, code)."""
    if not _FFMPEG:
        return {"ok": False, "erreur": "ffmpeg n'est pas installé sur le PC du partage"}, 503
    video = _media_du_partage(d.get("v"), VIDEO_EXT)
    if not video:
        return {"ok": False, "erreur": "épisode introuvable"}, 404
    serie = video[1][1]
    subs, auds = [], []
    for cle, exts, liste in (("s", SUB_EXT, subs), ("a", AUD_EXT, auds)):
        brut = d.get(cle) or []
        if not isinstance(brut, list) or len(brut) > 12:
            return {"ok": False, "erreur": "requete illisible"}, 400
        for u in brut:
            m = _media_du_partage(u, exts)
            # les pistes d'une autre serie ne s'invitent pas dans ce fichier
            if m and m[1][1] == serie and m[0] not in liste:
                liste.append(m[0])
    defaut = _media_du_partage(d.get("d"), SUB_EXT) if d.get("d") else None
    defaut = defaut[0] if defaut and defaut[0] in subs else None
    try:
        st = os.stat(video[0])
    except OSError:
        return {"ok": False, "erreur": "épisode introuvable"}, 404
    nom = _nom_fichier(d.get("nom"), video[0])
    cle = hashlib.sha256(json.dumps([video[0], st.st_mtime_ns, st.st_size, subs, auds, defaut]).encode("utf-8")).hexdigest()[:32]
    _purger_telechargements()
    with _verrou_prets:
        for i, p in _prets.items():
            if p["cle"] == cle and p["etat"] != "erreur" and (p["etat"] != "pret" or os.path.isfile(p["chemin"])):
                p["nom"] = nom
                return dict(etat_telechargement(i), ok=True), 200
        if sum(1 for p in _prets.values() if p["etat"] in ("attente", "prepare")) >= TELECHARGEMENTS_MAX:
            return {"ok": False, "erreur": "Déjà %d épisodes en préparation : réessaie dans un moment" % TELECHARGEMENTS_MAX}, 429
        i = secrets.token_urlsafe(18)
        dossier = os.path.join(RACINE, CACHE_TELECHARGEMENTS)
        _prets[i] = {"cle": cle, "etat": "attente", "pct": 0, "nom": nom, "taille": 0, "fini": 0, "erreur": "",
                     "chemin": os.path.join(dossier, i + ".mp4")}
    threading.Thread(target=_assembler, args=(i, video[0], subs, auds, defaut), daemon=True).start()
    return dict(etat_telechargement(i), ok=True), 200


def etat_telechargement(i):
    p = _prets.get(i) if isinstance(i, str) else None
    if not p:
        return {"etat": "inconnu"}
    r = {"id": i, "etat": p["etat"], "pct": p["pct"], "nom": p["nom"]}
    if p["etat"] == "pret":
        r["taille"] = p["taille"]
        r["url"] = "/__telecharger/%s/%s" % (i, urllib.parse.quote(p["nom"]))
    if p["etat"] == "erreur":
        r["erreur"] = p["erreur"]
    return r


def _commande_assemblage(video, subs, auds, defaut, sortie):
    """La ligne de ffmpeg, d'apres ce que contient la video (ffprobe)."""
    info = _sonder(video)
    flux = info.get("streams") or []
    v_codec = next((s.get("codec_name") for s in flux if s.get("codec_type") == "video"
                    and not (s.get("disposition") or {}).get("attached_pic")), "")
    a_flux = [s for s in flux if s.get("codec_type") == "audio"]
    langues_audio = {((s.get("tags") or {}).get("language") or "").lower() for s in a_flux}
    try:
        duree = float((info.get("format") or {}).get("duration") or 0)
    except ValueError:
        duree = 0.0
    cmd = [_FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", video]
    for s in subs:
        cmd += ["-i", s]
    # la VF d'a cote, si la video n'a pas deja une piste dans cette langue (les
    # MP4 de Game of Thrones gardent la leur en piste 2, pour VLC)
    auds_gardes = []
    for a in auds:
        iso, _ = _langue_piste(os.path.basename(a))
        if iso != "und" and iso in langues_audio:
            continue
        auds_gardes.append((a, iso))
    for a, _ in auds_gardes:
        cmd += ["-i", a]
    # la video et son audio; ses propres sous-titres seulement s'il n'y en a
    # pas d'autres (sinon les memes langues en double)
    cmd += ["-map", "0:V", "-map", "0:a?"]
    if not subs:
        cmd += ["-map", "0:s?"]
    for n in range(len(subs)):
        cmd += ["-map", "%d:0" % (n + 1)]
    for n in range(len(auds_gardes)):
        cmd += ["-map", "%d:a:0" % (len(subs) + 1 + n)]
    cmd += ["-c", "copy", "-c:s", "mov_text"]
    if v_codec == "hevc":
        cmd += ["-tag:v", "hvc1"]                # sans cette etiquette, un iPhone ne lit pas le HEVC
    # une piste audio qu'un MP4 ne garde pas telle quelle: en AAC
    for n, s in enumerate(a_flux):
        if s.get("codec_name") not in AUDIO_MP4:
            cmd += ["-c:a:%d" % n, "aac", "-b:a:%d" % n, "192k"]
    for n, (a, iso) in enumerate(auds_gardes):
        k = len(a_flux) + n
        codec = next((s.get("codec_name") for s in (_sonder(a).get("streams") or []) if s.get("codec_type") == "audio"), "")
        if codec not in AUDIO_MP4:
            cmd += ["-c:a:%d" % k, "aac", "-b:a:%d" % k, "192k"]
        # un MP4 garde le nom d'une piste dans handler_name (title, lui, se perd)
        cmd += ["-metadata:s:a:%d" % k, "language=" + iso,
                "-metadata:s:a:%d" % k, "handler_name=" + NOMS_LANGUES.get(iso, iso), "-disposition:a:%d" % k, "0"]
    # chaque sous-titre: sa langue, un nom lisible, et allume s'il l'etait dans
    # le lecteur. (Sans aucune piste choisie, le format MP4 allume quand meme la
    # premiere: ffmpeg le fait, rien a y faire.)
    vus = {}
    for n, s in enumerate(subs):
        iso, _ = _langue_piste(os.path.basename(s))
        vus[iso] = vus.get(iso, 0) + 1
        titre = NOMS_LANGUES.get(iso, iso if iso != "und" else "Sous-titres") + (" %d" % vus[iso] if vus[iso] > 1 else "")
        cmd += ["-metadata:s:s:%d" % n, "language=" + iso, "-metadata:s:s:%d" % n, "handler_name=" + titre,
                "-disposition:s:%d" % n, "default" if s == defaut else "0"]
    cmd += ["-progress", "pipe:1", "-nostats", "-f", "mp4", sortie]
    return cmd, duree


def _assembler(i, video, subs, auds, defaut):
    p = _prets[i]
    sortie = p["chemin"] + ".part.mp4"
    journal_ff = p["chemin"] + ".log"
    with _assemblages:
        p["etat"] = "prepare"
        try:
            os.makedirs(os.path.dirname(sortie), exist_ok=True)
            libre = shutil.disk_usage(os.path.dirname(sortie)).free
            taille_source = os.path.getsize(video) + sum(os.path.getsize(x) for x in auds)
            if libre < taille_source + 1024 ** 3:
                raise RuntimeError("Pas assez de place sur le disque du PC du partage")
            cmd, duree = _commande_assemblage(video, subs, auds, defaut, sortie)
            with open(journal_ff, "wb") as err:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for ligne in proc.stdout:
                    m = re.match(rb"out_time_(?:us|ms)=(\d+)", ligne)
                    if m and duree > 0:
                        p["pct"] = max(p["pct"], min(99, int(int(m.group(1)) / 1e6 / duree * 100)))
                proc.wait()
            if proc.returncode or not os.path.isfile(sortie) or os.path.getsize(sortie) < 1024:
                with open(journal_ff, "rb") as f:
                    detail = f.read()[-400:].decode("utf-8", "replace")
                journal("telechargement: ffmpeg a echoue", "serveur", detail)
                raise RuntimeError("Cet épisode ne passe pas en MP4 sans être réencodé")
            os.replace(sortie, p["chemin"])
            p["taille"] = os.path.getsize(p["chemin"])
            p["pct"] = 100
            p["etat"] = "pret"
        except Exception as e:
            p["etat"] = "erreur"
            p["erreur"] = str(e) if isinstance(e, RuntimeError) else "L'assemblage a échoué"
            for x in (sortie, p["chemin"]):
                try:
                    os.remove(x)
                except OSError:
                    pass
        finally:
            p["fini"] = time.time()
            try:
                os.remove(journal_ff)
            except OSError:
                pass


_premieres = {}
def premiere_image(dossier):
    """Le nom de la premiere page d'un dossier de chapitre (ordre naturel),
    gardee tant que le dossier ne bouge pas. Seule elle a droit a une copie
    reduite: les 80 000 autres pages rempliraient le cache et le disque."""
    try:
        st = os.stat(dossier)
    except OSError:
        return None
    vu = _premieres.get(dossier)
    if vu and vu[0] == st.st_mtime_ns:
        return vu[1]
    try:
        noms = [n for n in os.listdir(dossier) if n.rsplit(".", 1)[-1].lower() in IMAGE_EXT]
    except OSError:
        return None
    cle = lambda n: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", n)]
    nom = min(noms, key=cle) if noms else None
    if len(_premieres) > 8000:
        _premieres.clear()
    _premieres[dossier] = (st.st_mtime_ns, nom)
    return nom


# ----------------------------------------------------- code de la page -----
"""Le code de la page (index.html, js/, css) partait en clair (~570 Ko) et
etait revalide a chaque ouverture. Compresse une fois tant que le fichier ne
bouge pas, il en fait ~4 fois moins. Un script appele avec l'empreinte de son
contenu (?v=..., posee par outils/versionner.py) ne peut pas changer sous ce
nom: il est garde un an sans aller-retour. Une empreinte qui ne correspond
plus (versionner.py oublie) retombe sur la revalidation: jamais d'ancien code."""
CODE_COMPRESSE = ("html", "js", "css", "webmanifest", "json", "svg")
_statiques = {}
_scripts_vus = {"sig": None}
_verrou_page = threading.Lock()


def page_a_jour():
    """Avant de servir index.html: si un script ou une feuille de style a
    bouge depuis la derniere fois (une vingtaine de dates a lire), ses numeros
    ?v= sont refaits. Sinon un navigateur garderait l'ancien fichier, retenu
    un an sous l'ancien nom."""
    try:
        sig = []
        for dossier, ext in (("js", ".js"), ("css", ".css")):
            chemin = os.path.join(RACINE, dossier)
            if os.path.isdir(chemin):
                sig += [(dossier, e.name, e.stat().st_mtime_ns, e.stat().st_size)
                        for e in os.scandir(chemin) if e.name.endswith(ext)]
        sig = tuple(sorted(sig))
    except OSError:
        return
    if sig == _scripts_vus["sig"]:
        return
    with _verrou_page:
        if sig == _scripts_vus["sig"]:
            return
        try:
            import versionner
            versionner.versionner(RACINE, silencieux=True)
        except Exception:
            pass
        _scripts_vus["sig"] = sig


def statique_compresse(chemin):
    """(corps gzip, etag, empreinte) du fichier, gardes tant qu'il ne bouge pas."""
    st = os.stat(chemin)
    cle = (st.st_mtime_ns, st.st_size)
    deja = _statiques.get(chemin)
    if deja and deja[0] == cle:
        return deja[1]
    with open(chemin, "rb") as f:
        brut = f.read()
    sha = hashlib.sha1(brut).hexdigest()
    val = (gzip.compress(brut, compresslevel=6, mtime=0), '"%s"' % sha[:20], sha[:10])
    if len(_statiques) > 200:
        _statiques.clear()
    _statiques[chemin] = (cle, val)
    return val


_index_gz = {"cle": None, "corps": None, "etag": None}
def _index_compresse():
    """L'index compresse et son empreinte, gardes tant que le fichier n'a pas
    bouge. L'empreinte vient du contenu: le navigateur qui l'a deja recoit un
    « rien n'a change » de quelques octets au lieu de tout l'index."""
    chemin = os.path.join(RACINE, MANIFESTE)
    try:
        st = os.stat(chemin)
    except OSError:
        return None, None
    cle = (st.st_mtime_ns, st.st_size)
    if _index_gz["cle"] != cle:
        with open(chemin, "rb") as f:
            brut = f.read()
        _index_gz["corps"] = gzip.compress(brut, compresslevel=6, mtime=0)
        _index_gz["etag"] = '"%s"' % hashlib.sha1(brut).hexdigest()[:20]
        _index_gz["cle"] = cle
    return _index_gz["corps"], _index_gz["etag"]

# Combien de temps le navigateur garde un media sans redemander. Une page de
# scan ne change jamais: une semaine. Une affiche peut etre remplacee sous le
# meme nom: un jour. Le reste (videos, sous-titres, page, code) se revalide.
CACHE_PAGE_SCAN = 7 * 86400
CACHE_IMAGE = 86400
CACHE_EDIT = 86400                # un edit ne change pas: gardé un jour (la boucle le recharge)


def _est_edit(rel):
    """videos/<serie>/edits/... : un edit, d'apres son dossier et son extension."""
    morceaux = rel.split("/")
    return (len(morceaux) >= 4 and morceaux[0].lower() in DOSSIERS_MEDIA
            and morceaux[2].lower() in ("edits", "edit", "amv", "amvs")
            and morceaux[-1].rsplit(".", 1)[-1].lower() in VIDEO_EXT)

# Ce que la page a le droit de charger. Tout vient d'ici: le code (js/,
# assets/), les videos, les images (et leurs blob: pour les vignettes), les
# documents dans un cadre. Aucun script venu d'ailleurs, aucun cadre chez un
# autre site. Les styles en ligne restent permis: la page en est faite.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' blob: data:; media-src 'self' blob:; frame-src 'self' blob:; "
       "worker-src 'self' blob:; connect-src 'self'; font-src 'self' data:; manifest-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")


# -------------------------------------------------------------- serveur ----
class Handler(http.server.SimpleHTTPRequestHandler):

    """Ajoute les requetes partielles: sans elles, impossible de se deplacer
    dans une video, et chaque episode devrait etre telecharge en entier."""

    # En HTTP/1.0 la connexion se ferme apres chaque fichier: 26 000 pages de
    # scan feraient 26 000 ouvertures a travers le tunnel. En 1.1 elle est
    # reutilisee, et la fin des gros fichiers arrive intacte.
    protocol_version = "HTTP/1.1"
    timeout = 30                                # une connexion oisive ne retient pas un fil

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=RACINE, **kw)

    def log_message(self, *a):
        pass                                    # la console reste lisible

    def end_headers(self):
        # Sans cette annonce, le navigateur ne tente meme pas de se deplacer
        # dans une video: il la telecharge en entier ou rien.
        self.send_header("Accept-Ranges", "bytes")
        # une affiche reduite ne change pas (son nom suit l'original): gardee un jour
        # la connexion sert plusieurs fichiers d'affilee: la duree ne vaut que pour celui-ci.
        # « private »: un cache partage (proxy, Cloudflare) ne garde rien de la bibliotheque.
        garder, self._garder = getattr(self, "_garder", None), None
        chemin = self._chemin() if hasattr(self, "path") else ""
        if chemin.startswith("/__") or chemin.endswith(MANIFESTE):
            self.send_header("Cache-Control", "no-store" if chemin.startswith("/__") else "private, no-cache")
        elif garder == "immuable":
            self.send_header("Cache-Control", "private, max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "private, max-age=%d" % garder if garder else "private, no-cache")
        # le navigateur ne devine pas un type: un fichier deguise ne s'execute pas
        self.send_header("X-Content-Type-Options", "nosniff")
        # le lien (la seule cle du partage) ne part pas chez les sites ouverts depuis la page
        self.send_header("Referrer-Policy", "no-referrer")
        if chemin in ("", "/") or chemin.endswith(".html"):
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        super().end_headers()

    def parse_request(self):
        """Le nom demande d'abord: un nom qui n'est pas celui de ce partage
        (une page piegee qui se fait passer pour 127.0.0.1) n'obtient rien."""
        if not super().parse_request():
            return False
        if not nom_autorise(self):
            self.close_connection = True
            self.send_error(421, "Misdirected Request")
            return False
        return True

    def version_string(self):
        return "Netflox"                        # la version exacte de Python ne regarde personne

    def autorise(self):
        """Un lien public ne donne acces qu'a la page et aux media: le code
        source et les fichiers de travail restent a la maison. Sous videos/,
        seulement ce qu'on regarde ou lit — videos, images, documents,
        sous-titres, pistes audio. Les bibliotheque.json bruts (progression et
        favoris de l'hote), notes-invites.json et les fichiers de travail ne
        partent plus: la page recoit deja ce qu'elle doit en savoir par l'index.

        Chaque morceau du chemin est verifie, pas seulement le premier: avant,
        /js/%2e%2e/%2e%2e/comptes/x.json passait le filtre (il commencait par
        js/) puis remontait a la racine — et servait les comptes, les fiches,
        tout ce qui vit dans le dossier. Un « .. », un morceau vide, une barre
        a l'envers ou un « : » ne passent plus, et le fichier qu'on va servir
        doit vraiment se trouver sous le dossier du projet."""
        chemin = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if chemin in ("", "/"):
            return True
        if not chemin.startswith("/"):
            return False
        rel = chemin[1:]
        morceaux = rel.split("/")
        if ("\\" in rel or "\x00" in rel or
                any(m in ("", ".", "..") or ":" in m or m.endswith((".", " ")) for m in morceaux)):
            return False
        if not _sous_racine(self.translate_path(self.path)):
            return False
        ext = morceaux[-1].rsplit(".", 1)[-1].lower() if "." in morceaux[-1] else ""
        if len(morceaux) == 1:
            if rel in ("index.html", MANIFESTE, "favicon.ico", "manifest.webmanifest", "sw.js"):
                return True
            if rel == "comptes.html":               # la gestion des comptes: ce PC seul
                return est_boucle_locale(self)
            return False
        premier = morceaux[0].lower()
        # js/ porte le code de la page: sans lui l'invite recoit une coquille vide
        if premier in CODE_PAGE:
            # le code de comptes.html ne sert qu'a ce PC
            if premier == "js" and morceaux[-1] == "comptes.js":
                return est_boucle_locale(self)
            return ext in CODE_PAGE[premier]
        if premier in DOSSIERS_MEDIA:
            return ext in MEDIA_EXT or ext in SUB_EXT or ext in AUD_EXT
        return False

    def list_directory(self, path):
        # jamais de liste de dossier: elle enumerait tout ce qui traine
        self.send_error(404)
        return None

    def _chemin(self):
        return urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)

    def _json(self, data, code=200, cookie=None):
        corps = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        # le partage verifie lui-meme, de l'exterieur, que son lien mene bien ici
        if self._chemin() == "/__sonde":
            corps = SONDE.encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)
            return
        # une replique dans les sous-titres: la page ne telecharge pas tous les .vtt
        if self._chemin() == "/__repliques":
            if not code_ok(self):
                return self._json({"ok": False, "code": True}, 401)
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                return self._json(chercher_repliques(qs.get("q", [""])[0], qs.get("langue", ["fr"])[0]))
            except Exception as e:                      # un sous-titre abime ne coupe pas la page
                journal("repliques: erreur", "serveur", repr(e))
                return self._json({"resultats": [], "total": 0, "tronque": False, "erreur": True}, 500)
        # qui regarde: l'hote note dans sa fiche, un invite dans celle des invites;
        # et, s'il est connecte, son compte avec ce qu'il y a range
        if self._chemin() == "/__moi":
            if not code_ok(self):
                return self._json({"ok": False, "code": True}, 401)
            compte = _session(self)[0]
            # l'empreinte publiee de son identifiant de vote: pour retrouver ses notes dans l'index
            iid = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("i", [""])[0]
            hote = est_hote(self)
            return self._json({"hote": hote, "machine": est_boucle_locale(self), "comptes": True, "version": VERSION,
                               "coeurs": coeurs_hote() if hote else None,
                               "monVote": hache_invite(iid) if INVITE.match(iid or "") else None,
                               "compte": {"pseudo": compte["pseudo"], "donnees": compte.get("donnees") or {},
                                          "hote": bool(compte.get("hote"))}
                                         if compte else None})
        # « Telecharger l'episode »: l'avancee de sa preparation, puis le fichier
        if self._chemin() == "/__telecharger" or self._chemin().startswith("/__telecharger/"):
            if not code_ok(self):
                return self._json({"ok": False, "code": True}, 401)
            if self._chemin() == "/__telecharger":
                i = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("id", [""])[0]
                return self._json(dict(etat_telechargement(i), ok=True))
            return self._servir_telechargement()
        super().do_GET()

    def _servir_telechargement(self):
        """Le MP4 assemble, en piece jointe, avec sa taille et la reprise."""
        morceaux = self._chemin().split("/")
        p = _prets.get(morceaux[2]) if len(morceaux) == 4 else None
        if not p or p["etat"] != "pret" or not os.path.isfile(p["chemin"]):
            return self.send_error(404, "Fichier expire : redemande-le depuis le menu de l'episode")
        taille = os.path.getsize(p["chemin"])
        debut, fin, code = 0, taille - 1, 200
        plage = self.headers.get("Range")
        m = re.match(r"bytes=(\d{1,15})-(\d{0,15})$", (plage or "").strip())
        if m:
            debut = int(m.group(1))
            fin = min(int(m.group(2)) if m.group(2) else taille - 1, taille - 1)
            if debut > fin:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % taille)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        nom = p["nom"]
        ascii_nom = re.sub(r'[^A-Za-z0-9 ._()-]+', "_", nom).strip() or "episode.mp4"
        try:
            f = open(p["chemin"], "rb")
        except OSError:
            return self.send_error(404)
        with f:
            f.seek(debut)
            self.send_response(code)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition", "attachment; filename=\"%s\"; filename*=UTF-8''%s"
                             % (ascii_nom, urllib.parse.quote(nom)))
            self.send_header("Content-Length", str(fin - debut + 1))
            if code == 206:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (debut, fin, taille))
            self.end_headers()
            qui, reste = _qui(self), fin - debut + 1
            try:
                while reste > 0:
                    bloc = f.read(min(256 * 1024, reste))
                    if not bloc:
                        break
                    self.wfile.write(bloc)
                    reste -= len(bloc)
                    ACTIVITE.envoye(qui, None, len(bloc))
            except (ConnectionError, OSError):
                self.close_connection = True

    def do_POST(self):
        chemin = self._chemin()
        if chemin not in ("/__noter", "/__generique", "/__spoil", "/__coeur", "/__code", "/__telecharger") and not chemin.startswith("/__compte/") and not chemin.startswith("/__admin/"):
            self.close_connection = True          # le corps n'est pas lu: la connexion ne sert plus
            self.send_error(404)
            return
        # une page d'un autre site ne poste rien ici, meme depuis le navigateur de l'hote
        origine = self.headers.get("Origin")
        if origine and urllib.parse.urlsplit(origine).netloc != (self.headers.get("Host") or ""):
            self.close_connection = True
            return self._json({"ok": False, "erreur": "origine refusee"}, 403)
        limite = (4 * 1024 * 1024 if chemin in ("/__compte/sauver", "/__compte/inscription")
                  else 256 * 1024 if chemin == "/__spoil"
                  else 128 * 1024 if chemin == "/__generique"
                  else 64 * 1024 if chemin == "/__telecharger" else 4096)   # une saison entiere de reperes
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0 or n > limite:
                raise ValueError
            d = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if not isinstance(d, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            self.close_connection = True
            return self._json({"ok": False, "erreur": "requete illisible"}, 400)
        if chemin == "/__code":
            if not CODE_PARTAGE["valeur"]:
                return self._json({"ok": True})
            if _trop(_echecs_code, self, 10, 600, compter=True):
                return self._json({"ok": False, "erreur": "Trop d'essais : réessaie dans quelques minutes"}, 429)
            code = d.get("code")
            if not isinstance(code, str) or not hmac.compare_digest(code.strip().encode("utf-8"),
                                                                    CODE_PARTAGE["valeur"].encode("utf-8")):
                journal("code rate", _qui(self))
                return self._json({"ok": False, "erreur": "Ce n'est pas le bon code"}, 400)
            _retirer_essai(_echecs_code, _qui(self))
            https = "https" in (self.headers.get("Cf-Visitor") or "")
            return self._json({"ok": True}, cookie="%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax%s" % (
                COOKIE_CODE, _jeton_code(), 30 * 86400, "; Secure" if https else ""))
        if not code_ok(self):
            return self._json({"ok": False, "erreur": "code du partage", "code": True}, 401)
        if chemin == "/__telecharger":
            rep, code = preparer_telechargement(d)
            if rep.get("ok") and rep.get("etat") == "attente":
                journal("telechargement", _qui(self), rep.get("nom"))
            return self._json(rep, code)
        if chemin.startswith("/__compte/"):
            try:
                return self._compte(chemin[len("/__compte/"):], d)
            except Exception:
                return self._json({"ok": False, "erreur": "erreur du partage"}, 500)
        if chemin.startswith("/__admin/"):
            if not est_boucle_locale(self):
                return self._json({"ok": False, "erreur": "depuis la machine de l'hote seulement"}, 403)
            if chemin == "/__admin/entrer":
                # la cle du lien « Comptes » de la fenetre du partage, posee en cookie
                cle = d.get("cle")
                if not isinstance(cle, str) or not hmac.compare_digest(cle.encode(), cle_admin().encode()):
                    return self._json({"ok": False, "erreur": "cle"}, 403)
                return self._json({"ok": True}, cookie="%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict" % (
                    COOKIE_ADMIN, cle_admin(), ADMIN_DUREE))
            if not admin_autorise(self):
                return self._json({"ok": False, "erreur": "cle", "cle": True}, 403)
            try:
                action = chemin[len("/__admin/"):]
                if action not in ("liste", "detail"):
                    journal("gestion : " + action, _qui(self), d.get("id"))
                return self._json(admin(action, d))
            except Exception as e:
                # le detail reste dans la console de l'hote, pas dans la reponse
                annonce("      " + couleur("↳ gestion des comptes : %s" % e.__class__.__name__, "90"))
                return self._json({"ok": False, "erreur": "le partage n'a pas pu le faire"}, 500)
        if chemin == "/__generique":
            # les reperes de generique sont ceux de l'hote: sa machine, ou son compte
            if not est_hote(self):
                journal("generique refuse", _qui(self))
                return self._json({"ok": False, "erreur": "reserve a l'hote"}, 403)
            try:
                ok, raison = reperer(d)
            except OSError:
                ok, raison = False, "ecriture impossible"
            journal("generique", _qui(self), "%s %s %s" % (d.get("serie"), d.get("genre"), "ok" if ok else raison))
            return self._json({"ok": ok, "erreur": raison}, 200 if ok else 400)
        if chemin == "/__coeur":
            # les coups de coeur de l'hote, gardes dans la fiche: l'app et Opera les lisent
            if not est_hote(self):
                return self._json({"ok": False, "erreur": "reserve a l'hote"}, 403)
            try:
                ok, raison = poser_coeur(d)
            except OSError:
                ok, raison = False, "ecriture impossible"
            return self._json({"ok": ok, "erreur": raison}, 200 if ok else 400)
        if chemin == "/__spoil":
            # ce que montre chaque edit: l'hote seul le dit, pour tout le monde
            if not est_hote(self):
                journal("annotation refusee", _qui(self))
                return self._json({"ok": False, "erreur": "reserve a l'hote"}, 403)
            try:
                ok, raison = annoter_edits(d)
            except OSError:
                ok, raison = False, "ecriture impossible"
            journal("annotation", _qui(self), "%s %s" % (d.get("serie"), "ok" if ok else raison))
            return self._json({"ok": ok, "erreur": raison}, 200 if ok else 400)
        hote = est_hote(self)
        if not hote and _trop_de_votes(self):
            return self._json({"ok": False, "erreur": "trop de votes d'un coup : patiente un peu"}, 429)
        try:
            ok, raison = noter(d, hote)
        except OSError:
            ok, raison = False, "ecriture impossible"
        if not ok:
            journal("note refusee", _qui(self), "%s %s" % (str(d.get("cible"))[:120], raison))
        self._json({"ok": ok, "erreur": raison, "hote": hote}, 200 if ok else 400)

    def _compte(self, action, d):
        try:
            if action in ("inscription", "connexion"):
                if action == "inscription":
                    res, erreur = compte_inscrire(d.get("pseudo"), d.get("mdp"), d.get("donnees"), self)
                else:
                    res, erreur = compte_connecter(self, d.get("pseudo"), d.get("mdp"))
                if not res:
                    return self._json({"ok": False, "erreur": erreur}, 400)
                compte, valeur = res
                if action == "inscription":
                    journal("inscription", _qui(self), compte.get("pseudo"))
                # le cookie vit ce que vit la session (prolongee a chaque passage)
                return self._json({"ok": True, "pseudo": compte["pseudo"], "donnees": compte.get("donnees") or {}},
                                  cookie=_cookie(self, valeur, SESSION_DUREE))
            compte, fichier, jeton = _session(self)
            if action == "supprimer":
                # supprimer son propre compte: le mot de passe redemande
                mdp = d.get("mdp")
                if not compte or not isinstance(mdp, str) or len(mdp) > 200:
                    return self._json({"ok": False, "erreur": "non connecte"}, 401)
                if _trop_d_echecs(self):
                    return self._json({"ok": False, "erreur": "Trop d'essais : réessaie dans quelques minutes"}, 429)
                if not hmac.compare_digest(compte.get("hash", ""), _hacher(mdp, compte.get("sel", "00"))):
                    return self._json({"ok": False, "erreur": "Mot de passe incorrect"}, 400)
                _retirer_essai(_echecs, _qui(self))
                with _verrou_comptes:
                    corbeille = os.path.join(_dossier_comptes(), "supprimes")
                    os.makedirs(corbeille, exist_ok=True)
                    os.replace(fichier, os.path.join(corbeille, "%s-%d.json" % (
                        os.path.basename(fichier)[:-5], int(time.time()))))
                journal("compte supprime par lui-meme", _qui(self), compte.get("pseudo"))
                return self._json({"ok": True}, cookie=_cookie(self, "", 0))
            if action == "deconnexion":
                if compte:
                    with _verrou_comptes:
                        frais = _lire_ou(fichier, None)
                        if frais:
                            (frais.get("sessions") or {}).pop(_empreinte(jeton), None)
                            _ecrire(fichier, frais)
                return self._json({"ok": True}, cookie=_cookie(self, "", 0))
            if action == "hote":
                # le compte de l'hote ne se declare que depuis sa machine
                if not compte or not est_boucle_locale(self):
                    return self._json({"ok": False, "erreur": "depuis la machine de l'hote seulement"}, 403)
                actif = bool(d.get("actif"))
                with _verrou_comptes:
                    frais = _lire_ou(fichier, None)
                    if not frais:
                        return self._json({"ok": False, "erreur": "non connecte"}, 401)
                    if actif: frais["hote"] = True
                    else: frais.pop("hote", None)
                    _ecrire(fichier, frais)
                iid = (frais.get("donnees") or {}).get("inviteId")
                n = _deplacer_votes(iid, vers_hote=True) if actif and isinstance(iid, str) and INVITE.match(iid) else 0
                return self._json({"ok": True, "deplaces": n})
            if action == "votes":
                # les votes donnes sans compte dans ce navigateur rejoignent le compte
                ancien = d.get("ancien")
                iid = ((compte or {}).get("donnees") or {}).get("inviteId")
                if not compte or not isinstance(ancien, str) or not INVITE.match(ancien) or not isinstance(iid, str):
                    return self._json({"ok": False, "erreur": "votes"}, 400)
                if ancien == iid:
                    return self._json({"ok": True, "deplaces": 0})
                # l'identifiant d'un autre compte n'est pas a prendre: ses votes restent les siens
                if _invite_d_un_autre(ancien, os.path.basename(fichier)[:-5]):
                    return self._json({"ok": True, "deplaces": 0})
                n = _deplacer_votes(ancien, vers_hote=bool(compte.get("hote")), nouveau=iid)
                return self._json({"ok": True, "deplaces": n})
            if action == "sauver":
                if not compte:
                    return self._json({"ok": False, "erreur": "non connecte"}, 401)
                if not isinstance(d.get("donnees"), dict):
                    return self._json({"ok": False, "erreur": "donnees"}, 400)
                fid = os.path.basename(fichier)[:-5]
                if _trop(_envois, self, SAUVER_MAX, SAUVER_FENETRE, compter=True, qui=fid):
                    return self._json({"ok": False, "erreur": "trop d'envois : patiente un peu"}, 429)
                with _verrou_comptes:
                    frais = _lire_ou(fichier, None)
                    if not frais:
                        return self._json({"ok": False, "erreur": "non connecte"}, 401)
                    fusion = fusionner_donnees(frais.get("donnees"), donnees_propres(d["donnees"]))
                    # un plafond apres fusion: un compte ne remplit plus le disque de l'hote
                    if len(json.dumps(fusion, ensure_ascii=False)) > DONNEES_MAX:
                        return self._json({"ok": False, "erreur": "compte plein"}, 413)
                    frais["donnees"] = fusion
                    frais["maj"] = int(time.time())
                    _ecrire(fichier, frais)
                return self._json({"ok": True})
        except OSError:
            return self._json({"ok": False, "erreur": "écriture impossible"}, 500)
        self.send_error(404)


    def _protege(self):
        """Ce que le code du partage garde: l'index et tout ce qui est sous videos/."""
        rel = self._chemin().lstrip("/")
        return rel == MANIFESTE or rel.split("/", 1)[0].lower() in DOSSIERS_MEDIA

    def send_head(self):
        if not self.autorise():

            self.send_error(404)
            return None
        if self._protege() and not code_ok(self):
            corps = b'{"ok":false,"code":true}'
            self.send_response(401)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            return io.BytesIO(corps)
        self._garder = None
        rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        if rel == MANIFESTE:
            # L'index a pu disparaitre sous nos pieds: une autre fenetre de
            # partage qui s'arrete l'efface (les versions d'avant le faisaient).
            # Sans lui, la page de l'invite retombait sur l'accueil « choisis
            # ton dossier » jusqu'au prochain index, trois minutes plus tard.
            # On le refait sur-le-champ.
            # Abime (deux ecrivains d'une ancienne version), il est refait aussi.
            if not index_lisible():
                try:
                    with _verrou_index:
                        if not index_lisible():
                            construire_index()
                except Exception:
                    pass
            rafraichir_fiches()
            # l'index pese plusieurs Mo de texte: compresse, il en fait dix fois moins
            if "gzip" in (self.headers.get("Accept-Encoding") or "") and not self.headers.get("Range"):
                corps, etag = _index_compresse()
                if corps is not None:
                    deja = self.headers.get("If-None-Match") or ""
                    if etag in (t.strip() for t in deja.split(",")):
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.send_header("Vary", "Accept-Encoding")
                        self.end_headers()
                        return None
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Content-Length", str(len(corps)))
                    self.send_header("ETag", etag)
                    self.send_header("Vary", "Accept-Encoding")
                    self.end_headers()
                    return io.BytesIO(corps)
        elif ((rel == "" or rel.split("/", 1)[0].lower() in CODE_PAGE or "/" not in rel)
              and (rel or "index.html").rsplit(".", 1)[-1].lower() in CODE_COMPRESSE
              and "gzip" in (self.headers.get("Accept-Encoding") or "") and not self.headers.get("Range")):
            chemin = self.translate_path(self.path)
            if os.path.isdir(chemin):
                chemin = os.path.join(chemin, "index.html")
            if chemin.endswith("index.html"):
                page_a_jour()
            if os.path.isfile(chemin):
                try:
                    corps, etag, empreinte = statique_compresse(chemin)
                except OSError:
                    corps = None
                if corps is not None:
                    v = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("v", [""])[0]
                    if v and v == empreinte:
                        self._garder = "immuable"
                    deja = self.headers.get("If-None-Match") or ""
                    if etag in (t.strip() for t in deja.split(",")):
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.send_header("Vary", "Accept-Encoding")
                        self.end_headers()
                        return None
                    self.send_response(200)
                    self.send_header("Content-Type", self.guess_type(chemin))
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Content-Length", str(len(corps)))
                    self.send_header("ETag", etag)
                    self.send_header("Vary", "Accept-Encoding")
                    self.end_headers()
                    return io.BytesIO(corps)
        elif rel.rsplit(".", 1)[-1].lower() in IMAGE_EXT and os.path.isfile(self.translate_path(self.path)):
            # videos/serie/scan/chapitre/1.jpg: une page de scan, sinon une affiche
            self._garder = CACHE_PAGE_SCAN if rel.count("/") >= 4 else CACHE_IMAGE
        elif _est_edit(rel):
            # un edit ne change pas: le fil le recharge a chaque tour (la boucle qui
            # garde le son), et sans duree de garde ni validateur, chaque tour
            # le retelechargeait par le tunnel — 100 Mo la minute pour un invite en 4G
            self._garder = CACHE_EDIT


        # une affiche demandee en petit: la copie reduite, si elle vaut le coup
        morceaux = urllib.parse.urlsplit(self.path)
        requete = urllib.parse.parse_qs(morceaux.query)
        mini = requete.get("mini", [""])[0]
        # la vignette d'un episode, faite ici une fois (pas dans le telephone)
        if requete.get("vignette") == ["1"] and rel.rsplit(".", 1)[-1].lower() in VIDEO_EXT \
                and rel.split("/", 1)[0].lower() in DOSSIERS_MEDIA:
            chemin = self.translate_path(self.path)
            vignette = vignette_episode(chemin) if os.path.isfile(chemin) else None
            f = None
            if vignette:
                try:
                    f = open(vignette, "rb")
                except OSError:
                    f = None
            if not f:
                self._garder = None
                self.send_error(404, "Pas de vignette")
                return None
            self._garder = CACHE_IMAGE
            _a_servi(vignette)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(os.path.getsize(vignette)))
            self.end_headers()
            return f
        # les affiches (videos/serie/x.jpg, ou une saison plus bas), et la
        # premiere page d'un chapitre (sa couverture dans la liste): pas les
        # 80 000 autres pages de scans, qui rempliraient le cache et le disque
        chemin_mini = self.translate_path(self.path) if mini in TAILLES_MINI else ""
        couverture = (mini == "400" and requete.get("couv") == ["1"] and os.path.isfile(chemin_mini)
                      and premiere_image(os.path.dirname(chemin_mini)) == os.path.basename(chemin_mini))
        if mini in TAILLES_MINI and (rel.count("/") <= 3 or couverture):
            chemin = chemin_mini
            ext = chemin.rsplit(".", 1)[-1].lower() if "." in chemin else ""
            if ext in IMAGE_EXT and os.path.isfile(chemin):
                reduite = affiche_reduite(chemin, int(mini))
                if reduite:
                    try:
                        f = open(reduite, "rb")
                    except OSError:
                        f = None
                    if f:
                        self._garder = CACHE_IMAGE
                        _a_servi(reduite)
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(os.path.getsize(reduite)))
                        self.end_headers()
                        return f

        plage = self.headers.get("Range")
        if not plage:
            return super().send_head()

        chemin = self.translate_path(self.path)
        if os.path.isdir(chemin) or not os.path.isfile(chemin):
            return super().send_head()
        # un validateur sur les reponses partielles: sans lui, le navigateur ne
        # peut pas reutiliser ce qu'il a deja d'une video, et redemande tout
        st = os.stat(chemin)
        etag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
        modifie = self.date_time_string(int(st.st_mtime))
        si = self.headers.get("If-Range")
        if si and si.strip() not in (etag, modifie):
            return super().send_head()          # le fichier a change: on le renvoie entier

        m = re.match(r"bytes=(\d{0,15})-(\d{0,15})$", plage.strip())
        if not m:
            return super().send_head()

        taille = os.path.getsize(chemin)
        debut, fin = m.group(1), m.group(2)
        if debut == "":                          # bytes=-500 : les 500 derniers octets
            longueur = min(int(fin or 0), taille)
            debut = taille - longueur
            fin = taille - 1
        else:
            debut = int(debut)
            fin = int(fin) if fin else taille - 1
        fin = min(fin, taille - 1)
        if debut > fin or debut >= taille:
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % taille)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None

        try:
            f = open(chemin, "rb")
        except OSError:
            self.send_error(404)
            return None
        f.seek(debut)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(chemin))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (debut, fin, taille))
        self.send_header("Content-Length", str(fin - debut + 1))
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", modifie)
        self.end_headers()
        return _Tranche(f, fin - debut + 1)


    def copyfile(self, source, outputfile):
        """Comme celle d'origine, en comptant ce qui part et qui regarde quoi:
        c'est ce que la ligne « en direct » de la console affiche."""
        qui = _qui(self)
        rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        # une vignette (?vignette=1) est une image: ce n'est pas « en train de regarder »
        video = rel.rsplit(".", 1)[-1].lower() in VIDEO_EXT and "vignette=1" not in self.path
        while True:
            bloc = source.read(256 * 1024)
            if not bloc:
                break
            outputfile.write(bloc)
            ACTIVITE.envoye(qui, rel if video else None, len(bloc))


class _Tranche:
    """Vue en lecture seule sur une portion de fichier, pour copyfile()."""

    def __init__(self, f, restant):
        self.f = f
        self.restant = restant

    def read(self, n=-1):
        if self.restant <= 0:
            return b""
        if n < 0 or n > self.restant:
            n = self.restant
        bloc = self.f.read(n)
        self.restant -= len(bloc)
        return bloc

    def close(self):
        self.f.close()


class Serveur(socketserver.ThreadingTCPServer):
    """Un fil par connexion, mais pas sans fin: au-dela de CONNEXIONS_MAX,
    la suivante recoit tout de suite « 503, reessaie » (avant, elle attendait
    une place, et l'accueil des connexions s'arretait avec elle: une rafale de
    connexions muettes bloquait tout le partage). Le port n'est jamais partage
    avec un autre programme."""
    daemon_threads = True
    # Sous Windows, SO_REUSEADDR laisse un autre programme ecouter le meme port
    allow_reuse_address = os.name != "nt"
    CONNEXIONS_MAX = 128
    request_queue_size = 128                    # 5 par defaut: une rafale se voyait refuser la connexion

    def __init__(self, *a, **k):
        self._places = threading.BoundedSemaphore(self.CONNEXIONS_MAX)
        super().__init__(*a, **k)

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        super().server_bind()

    def process_request(self, request, client_address):
        if not self._places.acquire(timeout=0):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 2\r\n"
                                b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._places.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()

    def handle_error(self, request, client_address):
        """Un lecteur video coupe la connexion des qu'on se deplace dans un
        episode, et le navigateur en abandonne d'autres en quittant une page.
        C'est normal: on ne noie pas la console sous des traces pour ca."""
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError, socket.timeout)):
            return
        journal("erreur", client_address[0] if client_address else "?", exc.__class__.__name__)
        annonce("      " + couleur("↳ requête abandonnée : %s" % exc.__class__.__name__, "90"))


def serveur_sur(hote, prefere=0):
    """Le serveur, lie directement au port prefere, sinon a un port libre. Avant,
    le port etait teste puis relache: un autre programme pouvait le prendre
    entre les deux."""
    if prefere:
        try:
            return Serveur((hote, prefere), Handler)
        except OSError:
            pass
    return Serveur((hote, 0), Handler)




def adresse_locale():
    """L'adresse de cette machine sur la box, celle que voient le telephone
    et la television du salon."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))        # aucun paquet n'est envoye
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---------------------------------------------------------- cloudflared ----
def signe_par_cloudflare(chemin):
    """La signature numerique du fichier est-elle valide, et celle de
    Cloudflare ? Un cloudflared.exe pose par un autre programme dans un
    dossier fouille ne sera pas lance. Sans PowerShell: on ne peut pas savoir."""
    if os.name != "nt":
        return True
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "$s = Get-AuthenticodeSignature -LiteralPath $env:NETFLOX_EXE; "
                            "if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -like '*O=\"Cloudflare, Inc.\"*') "
                            "{ 'oui' } else { 'non' }"],
                           capture_output=True, text=True, timeout=20,
                           env=dict(os.environ, NETFLOX_EXE=chemin),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.strip() == "oui"
    except (OSError, subprocess.SubprocessError):
        return True


def trouver_cloudflared():
    """Cherche l'executable: PATH, dossier du projet, puis emplacements connus.
    Un exemplaire trouve en fouillant (bureau, dossier personnel) n'est retenu
    que s'il est signe par Cloudflare."""
    trouve = shutil.which("cloudflared")
    if trouve:
        return trouve

    memo = os.path.join(RACINE, "outils", "cloudflared.txt")
    if os.path.isfile(memo):
        try:
            chemin = open(memo, encoding="utf-8").read().strip()
            if chemin and os.path.isfile(chemin):
                return chemin
        except OSError:
            pass

    sures = [os.path.join(RACINE, "outils", "cloudflared.exe"),
             os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "cloudflared", "cloudflared.exe"),
             os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "cloudflared", "cloudflared.exe"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "cloudflared.exe")]
    for p in sures:
        if os.path.isfile(p):
            return p
    pistes = [os.path.join(RACINE, ".tools", "cloudflared.exe")]
    maison = os.path.expanduser("~")
    # le Bureau et les Telechargements seulement: tout le profil (AppData
    # compris) faisait des dizaines de milliers de dossiers a chaque lancement
    for racine in (os.path.join(maison, "Desktop"), os.path.join(maison, "Downloads")):
        if not os.path.isdir(racine):
            continue
        for dossier, sous, noms in os.walk(racine):
            if dossier.count(os.sep) - racine.count(os.sep) > 3:
                sous[:] = []
                continue
            sous[:] = [d for d in sous if not d.startswith(("$", "."))]
            if "cloudflared.exe" in noms:
                pistes.append(os.path.join(dossier, "cloudflared.exe"))
                if len(pistes) > 6:
                    break

    for p in pistes:
        if os.path.isfile(p) and signe_par_cloudflare(p):
            try:
                os.makedirs(os.path.dirname(memo), exist_ok=True)
                with open(memo, "w", encoding="utf-8") as f:
                    f.write(p)
            except OSError:
                pass
            return p
    return None


# l'adresse donnee par cloudflared; jamais celle de son API (api.trycloudflare.com)
LIEN = re.compile(r"https://(?!api\.)[-a-z0-9]+\.trycloudflare\.com")


def version_cloudflared(exe):
    """(« 2025.8.1 », age en jours ou None), ou (None, None)."""
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None, None
    m = re.search(r"version (\S+)", r.stdout or "")
    if not m:
        return None, None
    age = None
    d = re.search(r"built (\d{4}-\d{2}-\d{2})", r.stdout) or re.match(r"(\d{4})\.(\d{1,2})", m.group(1))
    try:
        if d and d.lastindex == 1:
            age = (time.time() - time.mktime(time.strptime(d.group(1), "%Y-%m-%d"))) / 86400
        elif d:
            age = (time.time() - time.mktime(time.strptime("%s-%s-01" % (d.group(1), d.group(2)), "%Y-%m-%d"))) / 86400
    except (ValueError, OverflowError):
        age = None
    return m.group(1), age


def duree_lisible(s):
    """« 42 s », « 1 min 05 »."""
    s = int(s)
    return "%d s" % s if s < 60 else "%d min %02d" % (s // 60, s % 60)


# Ce que le serveur repond sur /__sonde: tire au hasard a chaque lancement,
# il prouve que l'adresse publique mene a CE partage, pas a une page d'erreur.
SONDE = secrets.token_hex(12)

# Ce que cloudflared dit quand Cloudflare refuse un nouveau lien: trop de
# demandes d'un coup (souvent apres plusieurs relances rapprochees).
CF_TROP = re.compile(r"status code:? ?429|\b429 Too Many Requests|Too Many Requests|error code: ?1015|"
                     r"failed to (?:parse|unmarshal) quick Tunnel|rate.?limit", re.I)
CF_ERREUR = re.compile(r"\bERR\b|\berror\b|\bfailed\b", re.I)
CF_ENREGISTRE = "Registered tunnel connection"
# Cloudflare seulement: il connait deja le nom du lien, rien de plus ne fuit ailleurs
DOH = ("https://cloudflare-dns.com/dns-query",)

_JOB = None


def _lier_a_la_fenetre(proc):
    """Sous Windows, cloudflared meurt avec cette fenetre. Avant, la fermer par
    la croix laissait le tunnel tourner, orphelin, vers un port ou plus rien
    n'ecoutait: les invites tombaient sur une erreur Cloudflare."""
    global _JOB
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        if _JOB is None:
            class Base(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class Etendu(ctypes.Structure):
                _fields_ = [("Base", Base), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]
            job = k32.CreateJobObjectW(None, None)
            if not job:
                return
            info = Etendu()
            info.Base.LimitFlags = 0x2000            # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
                return
            _JOB = job
        k32.AssignProcessToJobObject(_JOB, int(proc._handle))
    except Exception:
        pass


def ouvrir_tunnel(exe, port, evenement, protocole=None):
    """Lance cloudflared. evenement(genre, texte) recoit, au fil de sa sortie:
    'lien' (l'adresse donnee), 'enregistre' (relie au reseau de Cloudflare),
    'trop' (Cloudflare refuse un nouveau lien), 'erreur', puis 'fin'."""
    cmd = [exe, "tunnel", "--no-autoupdate"]
    if protocole:
        cmd += ["--protocol", protocole]
    cmd += ["--url", "http://127.0.0.1:%d" % port]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _lier_a_la_fenetre(proc)

    def lire():
        for ligne in proc.stdout:
            texte = ligne.decode("utf-8", "replace").strip()
            genre = analyser_cloudflared(texte)
            if genre:
                evenement(genre[0], genre[1])
            if " ERR " in texte or " WRN " in texte:
                journal("cloudflared", "tunnel", texte)
        evenement("fin", "")

    threading.Thread(target=lire, daemon=True).start()
    return proc


def analyser_cloudflared(texte):
    """Une ligne de cloudflared -> (genre, texte) ou None. A part pour etre
    essayee sur des sorties enregistrees (test/unitaires)."""
    m = LIEN.search(texte)
    if m:
        return "lien", m.group(0)
    if CF_ENREGISTRE in texte:
        return "enregistre", texte
    if CF_ERREUR.search(texte):
        return ("trop", texte) if CF_TROP.search(texte) else ("erreur", texte)
    return None


def arreter_tunnel(proc):
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _https(url, hote_sni=None, ip=None, delai=6, entetes=None, verifier_seulement=False):
    """GET en HTTPS; renvoie (code, corps) ou (None, None). Avec ip, on s'y
    connecte directement en annoncant hote_sni: le DNS de la machine n'est
    jamais interroge. La sonde ne transporte rien de secret: si un antivirus
    s'interpose avec son propre certificat (que Python refuse et que Windows
    accepte), on reessaie sans verifier — le jeton dit si l'on est arrive."""
    for verifier in ((True,) if verifier_seulement else (True, False)):
        ctx = ssl.create_default_context() if verifier else ssl._create_unverified_context()
        try:
            if ip:
                hote = hote_sni
                chemin = url
                with socket.create_connection((ip, 443), timeout=delai) as brut, \
                        ctx.wrap_socket(brut, server_hostname=hote) as c:
                    c.settimeout(delai)
                    c.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: netflox-sonde\r\n"
                               "Cache-Control: no-cache\r\nConnection: close\r\n\r\n" % (chemin, hote)).encode())
                    rep = b""
                    while len(rep) < 65536:
                        b = c.recv(4096)
                        if not b:
                            break
                        rep += b
                tete, _, corps = rep.partition(b"\r\n\r\n")
                code = int(tete.split(b" ", 2)[1]) if tete.startswith(b"HTTP/") else None
                return code, corps
            import urllib.request
            req = urllib.request.Request(url, headers=dict({"User-Agent": "netflox-sonde"}, **(entetes or {})))
            with urllib.request.urlopen(req, timeout=delai, context=ctx) as r:
                return r.status, r.read(65536)
        except ssl.SSLCertVerificationError:
            continue
        except Exception:
            return None, None
    return None, None


def resolution_publique(hote):
    """Les adresses de hote selon le DNS public (Cloudflare, puis Google),
    interroge en HTTPS. Pas celui de la box: un « n'existe pas » demande trop
    tot y reste en memoire, et le lien semble mort de ce PC pendant des minutes."""
    for serveur in DOH:
        # une reponse DNS se croit sur parole: jamais sans certificat verifie
        code, corps = _https(serveur + "?name=%s&type=A" % hote, delai=5,
                             entetes={"Accept": "application/dns-json"}, verifier_seulement=True)
        if code != 200:
            continue
        try:
            d = json.loads(corps.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        ips = [a.get("data") for a in d.get("Answer") or [] if a.get("type") == 1]
        if ips:
            return ips
        if d.get("Status") == 3:                 # « n'existe pas » tranche: inutile d'insister ailleurs
            return []
    return []


def joignable(url, ips):
    """L'adresse publique mene-t-elle a ce partage ? On le demande a une
    adresse IP de Cloudflare, en se presentant sous le nom du lien."""
    hote = url.split("://", 1)[1].strip("/")
    for ip in ips[:2]:
        code, corps = _https("/__sonde", hote_sni=hote, ip=ip)
        if code == 200 and corps and SONDE.encode("ascii") in corps:
            return True
    return False


def portes_cloudflare():
    """Deux adresses IP de Cloudflare: celles de trycloudflare.com lui-meme,
    qui existe toujours. N'importe laquelle sert tous les noms du domaine."""
    ips = []
    try:
        for info_ in socket.getaddrinfo("trycloudflare.com", 443, socket.AF_INET, socket.SOCK_STREAM):
            if info_[4][0] not in ips:
                ips.append(info_[4][0])
    except OSError:
        pass
    return ips or resolution_publique("trycloudflare.com")


def vu_de_ce_pc(url):
    """La box connait-elle deja le nom ? Interroge seulement une fois le nom
    publie: plus tot, elle retiendrait qu'il n'existe pas."""
    try:
        socket.getaddrinfo(url.split("://", 1)[1].strip("/"), 443)
        return True
    except OSError:
        return False


class Tunnel:
    """Un lien Cloudflare qui marche vraiment, ou une explication.

    Avant, le lien etait affiche et copie des que cloudflared l'imprimait.
    Or Cloudflare met parfois longtemps a publier le nom — et parfois ne le
    publie jamais (erreur 1016: la page d'erreur de Cloudflare au lieu de la
    bibliotheque). On envoyait donc a ses potes un lien mort, et le premier
    essai, depuis ce PC, retenait en plus « adresse inconnue » dans la box.
    Desormais: on attend que le nom soit publie et que la sonde revienne par
    Cloudflare; un refus de Cloudflare (trop de liens demandes) fait
    patienter, et le dit.

    Depuis le 15/12/2026, Cloudflare publie ses liens neufs avec plusieurs
    minutes de retard (cloudflared, issue #1835: 4,5 a 7,5 min chez d'autres,
    parfois 20; ici 4 min 07 puis 5 min 00). On abandonnait chaque lien a 75 s
    pour en demander un autre — qui repartait de zero: le partage ne pouvait
    jamais aboutir. Maintenant on attend 3 minutes, puis on donne le lien quand
    meme, marque « pas encore actif », et on guette son activation: la
    fenetre dit des qu'il marche. Le garder est la seule facon de passer."""

    ATTENTE_ADRESSE = 40        # s pour que cloudflared donne une adresse et se relie
    ATTENTE_PUBLICATION = 180   # s d'attente avant de donner le lien, actif ou pas encore
    GUET_MAX = 20 * 60          # s pendant lesquels on guette encore son activation
    ESSAIS = 3                  # liens neufs demandes avant de laisser tomber

    def __init__(self, exe, port):
        self.exe, self.port = exe, port
        self.proc, self.url, self.q = None, None, None
        self.liens = 0
        self.recu_a = 0                 # quand Cloudflare a donne l'adresse
        self._portes, self._hote = [], None

    def _evenement(self, genre, texte):
        # une fois le lien donne, plus personne ne lit la file: elle ne grossit
        # plus sans fin (les messages vont au journal)
        try:
            self.q.put_nowait((genre, texte))
        except queue.Full:
            pass

    def _un_essai(self, protocole=None):
        """Un lien neuf. Renvoie 'ok', 'trop', 'muet', 'ok_lent' ou 'en_attente'."""
        self.q = queue.Queue(maxsize=200)
        self.url = None
        try:
            self.proc = ouvrir_tunnel(self.exe, self.port, self._evenement, protocole)
        except OSError as e:
            sys.stdout.write("\r\033[K      " + couleur("↳ cloudflared n'a pas pu démarrer : %s" % e, GRIS) + "\n")
            journal("tunnel", "partage", "cloudflared ne demarre pas : %s" % e)
            self.proc = None
            return "muet"
        enregistre, debut, erreurs = False, time.time(), []
        while time.time() - debut < self.ATTENTE_ADRESSE and not (self.url and enregistre):
            try:
                genre, texte = self.q.get(timeout=0.5)
            except queue.Empty:
                if self.proc.poll() is not None:
                    break
                continue
            if genre == "lien" and not self.url:
                self.url = texte
                self.recu_a = time.time()
                etape("Tunnel", "adresse reçue, connexion à Cloudflare…")
            elif genre == "enregistre":
                enregistre = True
            elif genre == "trop":
                arreter_tunnel(self.proc)
                return "trop"
            elif genre == "erreur":
                erreurs.append(texte)
            elif genre == "fin":
                break
        if not (self.url and enregistre):
            arreter_tunnel(self.proc)
            for e in erreurs[-2:]:
                sys.stdout.write("\r\033[K      " + couleur("↳ " + e[-110:], GRIS) + "\n")
            return "muet"

        # D'abord, Cloudflare sait-il ou mene ce nom ? On le demande a l'une de
        # ses portes d'entree (les adresses de trycloudflare.com) en presentant
        # le nom: tant qu'il ne le connait pas, il repond 530 (erreur 1016).
        # Le DNS public n'est interroge qu'ensuite: un « n'existe pas » demande
        # trop tot y reste une minute en memoire, meme chez Cloudflare.
        hote = self.url.split("://", 1)[1]
        portes = portes_cloudflare()
        debut, route_depuis = time.time(), None
        while time.time() - debut < self.ATTENTE_PUBLICATION:
            if self.proc.poll() is not None:
                return "muet"
            if route_depuis is None:
                if portes:
                    if joignable(self.url, portes):
                        route_depuis = time.time()
                else:                            # sans porte connue: par le DNS public seul
                    ips = resolution_publique(hote)
                    if ips and joignable(self.url, ips):
                        return "ok"
            if route_depuis is not None:
                if resolution_publique(hote):
                    return "ok"
                if time.time() - route_depuis > 30:
                    return "ok_lent"             # il marche; le nom finit d'arriver dans les DNS
            ecoule = time.time() - debut
            reste = max(0, self.ATTENTE_PUBLICATION - ecoule)
            etape("Tunnel", "Cloudflare active le lien… %s" % duree_lisible(ecoule) +
                  (" · tu l'as dans %s au plus tard, actif ou pas" % duree_lisible(reste) if ecoule > 30 else ""))
            time.sleep(3 if ecoule < 60 else 5)
        # Trois minutes et toujours rien: le lien n'est pas jete — Cloudflare
        # finit par l'activer, et en redemander un repartirait de zero. On le
        # donne, marque « pas encore actif », et on guette son activation.
        self._portes, self._hote = portes, hote
        return "en_attente"

    def ouvrir(self):
        """Essaie jusqu'a obtenir un lien qui marche. Vrai si c'est le cas."""
        refus = 0
        for essai in range(1, self.ESSAIS + 1):
            etape("Tunnel", "ouverture du lien public…" if essai == 1 else "nouveau lien (essai %d/%d)…" % (essai, self.ESSAIS))
            # au deuxieme essai sans reponse, on passe par HTTP/2 (TCP): certains
            # reseaux laissent mal passer QUIC (UDP)
            r = self._un_essai("http2" if essai == 3 else None)
            if r in ("ok", "ok_lent"):
                self.liens += 1
                journal("tunnel", "partage", "lien %s (%s)" % (self.url, r))
                self._annoncer(lent=(r == "ok_lent"))
                return True
            if r == "en_attente":
                self.liens += 1
                journal("tunnel", "partage", "lien %s (pas encore actif)" % self.url)
                self._annoncer(attente=True)
                self._guetter()
                return True
            if r == "trop":
                refus += 1
                attente = 60 * (2 if refus == 1 else 5)
                faite("Tunnel", couleur("Cloudflare refuse un nouveau lien pour l'instant", JAUNE), ok=False)
                if essai < self.ESSAIS:
                    detail("trop de liens demandés ces dernières minutes · nouvel essai dans %d min" % (attente // 60))
                    self._patienter(attente)
            else:
                faite("Tunnel", couleur("pas de réponse de Cloudflare", JAUNE), ok=False)
                detail("vérifie la connexion internet de ce PC")
                if essai < self.ESSAIS:
                    self._patienter(10)
        faite("Tunnel", couleur("aucun lien public utilisable", ROUGE), ok=False)
        if refus:
            detail("Cloudflare limite les liens gratuits : réessaie dans un quart d'heure.")
        return False

    def _patienter(self, secondes):
        fin = time.time() + secondes
        while time.time() < fin:
            etape("Tunnel", "nouvel essai dans %d s…" % (fin - time.time()))
            time.sleep(1)

    def _annoncer(self, lent=False, attente=False):
        if attente:
            titre_fenetre("Netflox · lien pas encore actif")
            faite("Tunnel", couleur("lien reçu, pas encore actif chez Cloudflare", JAUNE), ok=False)
            detail("un retard de Cloudflare sur ses liens neufs depuis le 15/12, pas chez toi :")
            detail("il s'active tout seul, souvent en 4 à 8 min. Cette fenêtre te prévient.")
            ATTENTE_LIEN["depuis"] = self.recu_a or time.time()
        else:
            ATTENTE_LIEN["depuis"] = None
            titre_fenetre("Netflox · en ligne · " + self.url.split("://", 1)[1].split(".", 1)[0])
            faite("Tunnel", couleur("en ligne · vérifié depuis internet", VERT) +
                  (couleur(" · nouveau lien, renvoie-le à tes potes", JAUNE) if self.liens > 1 else ""))
        encadre(self.url, ROSE)
        ecrire_etat_partage(self.url, "internet", not attente)
        etat_partage(comptes=lien_comptes(self.port))
        copie_annoncee(self.url, attente)
        qr_console(self.url, ["Scanne-moi avec ton téléphone", "(l'appareil photo suffit)", ""] +
                   (["il marchera dès que Cloudflare", "l'aura activé : la fenêtre le dira."] if attente
                    else ["et Netflox s'ouvre direct,", "de n'importe où."]))
        print()
        if CODE_PARTAGE["valeur"]:
            info("Qui le voit", "qui a ce lien ET le code", VERT)
            info("Code", CODE_PARTAGE["valeur"], "1")
        else:
            info("Qui le voit", "toute personne ayant ce lien, bibliothèque entière", JAUNE)
        info("Durée", "le lien meurt à la fermeture de cette fenêtre")
        info("Comptes", lien_comptes(self.port))
        if lent and not attente:
            print()
            print("      " + couleur("! Cloudflare répond déjà sur ce lien, mais son nom n'est pas encore", JAUNE))
            print("      " + couleur("  arrivé partout : s'il ne s'ouvre pas chez un pote, qu'il réessaie", JAUNE))
            print("      " + couleur("  dans une minute.", JAUNE))
        elif not attente and not vu_de_ce_pc(self.url):
            print()
            print("      " + couleur("! Ta box ne connaît pas encore ce nom : sur ce PC, le lien peut", JAUNE))
            print("      " + couleur("  mettre une minute à s'ouvrir. Pour tes potes, il marche déjà.", JAUNE))
            print("      " + couleur("  Ici, utilise plutôt http://127.0.0.1:%d" % self.port, JAUNE))
        fin_d_ecran()

    def _guetter(self):
        """En arriere-plan: des que Cloudflare active le lien, la fenetre le dit.
        S'arrete si le tunnel tombe ou est remplace, ou au bout de GUET_MAX."""
        proc, url, portes, hote = self.proc, self.url, self._portes, self._hote
        depuis = self.recu_a or time.time()

        def actif():
            if portes:
                return joignable(url, portes)
            ips = resolution_publique(hote)
            return bool(ips) and joignable(url, ips)

        def guet():
            while proc.poll() is None and self.proc is proc:
                try:
                    ok = actif()
                except Exception:
                    ok = False
                if ok:
                    ATTENTE_LIEN["depuis"] = None
                    if self.proc is proc:
                        etat_partage(actif=True, note=None)
                    titre_fenetre("Netflox · en ligne · " + url.split("://", 1)[1].split(".", 1)[0])
                    annonce("   " + couleur("✓", VERT) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                            couleur("le lien marche maintenant", VERT) +
                            couleur(" · activé par Cloudflare au bout de %s, tu peux l'envoyer" % duree_lisible(time.time() - depuis), GRIS))
                    return
                if time.time() - depuis > self.GUET_MAX:
                    ATTENTE_LIEN["depuis"] = None
                    if self.proc is proc:
                        etat_partage(note="Cloudflare n'a toujours pas activé ce lien : arrête le partage et relance-le.")
                    annonce("   " + couleur("!", JAUNE) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                            couleur("toujours pas activé après %d min" % (self.GUET_MAX // 60), JAUNE) +
                            couleur(" · Cloudflare ne l'activera sans doute plus : relance le partage", GRIS))
                    return
                time.sleep(10)

        threading.Thread(target=guet, daemon=True).start()

    def vivant(self):
        return self.proc is not None and self.proc.poll() is None

    def surveiller(self):
        """06.6: un lien actif est revu toutes les 5 minutes depuis internet.
        Deux echecs de suite: la fenetre le dit (rien n'est relance: un lien
        neuf ne se demande pas a la chaine); s'il revient, elle le dit aussi."""
        def guet():
            rates, signale, url = 0, False, None
            while not _deja_nettoye.is_set():
                time.sleep(300)
                if not self.vivant() or not self.url or ATTENTE_LIEN["depuis"]:
                    rates, signale = 0, False
                    continue
                if self.url != url:                 # un nouveau lien: on repart de zero
                    url, rates, signale = self.url, 0, False
                try:
                    ok = joignable(url, portes_cloudflare())
                except Exception:
                    ok = True                        # dans le doute, on ne crie pas
                if ok:
                    if signale:
                        annonce("   " + couleur("✓", VERT) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                                couleur("le lien répond de nouveau", VERT))
                        journal("tunnel", "partage", "le lien repond de nouveau")
                    rates, signale = 0, False
                    continue
                rates += 1
                if rates == 2 and not signale:
                    signale = True
                    annonce("   " + couleur("!", JAUNE) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                            couleur("le lien ne répond plus depuis 10 min", JAUNE) +
                            couleur(" · coupure chez Cloudflare ou sur ce PC ; la fenêtre dira s'il revient", GRIS))
                    journal("tunnel", "partage", "le lien ne repond plus (10 min)")
        threading.Thread(target=guet, daemon=True).start()

    def fermer(self):
        arreter_tunnel(self.proc)


# ------------------------------------------------------------ affichage ----
# Une ligne par etape, cochee quand elle est faite: « ✓  Index   85 907
# fichiers · 0,4 s ». Pendant qu'elle travaille, la ligne tourne (un petit
# carre qui fait le tour, dans le degrade de la page) et dit ce qui se passe;
# puis elle se reecrit avec le resultat.
#
# Plusieurs fils ecrivent dans la console: le serveur, la reindexation, le
# tunnel, l'animation, la ligne « en direct ». Tout passe par _CONSOLE, et
# chaque ligne commence par effacer celle du dessous: rien ne se melange.
VERT, GRIS, JAUNE, ROUGE, CYAN, ROSE = "92", "90", "93", "91", "96", "95"
_ANSI = re.compile(r"\033\[[0-9;]*m")
_LARGEUR = 58
_CONSOLE = threading.RLock()
_VIVANTE = False                 # une vraie fenetre: animations et ligne en direct
_en_cours = None                 # (nom, texte) de l'etape qui travaille


def _afficher(texte):
    with _CONSOLE:
        sys.stdout.write(texte)
        sys.stdout.flush()


def titre_fenetre(texte):
    """Le titre de la fenetre dit ou en est le partage, meme reduite dans la
    barre des taches."""
    if _VIVANTE:
        _afficher("\033]0;%s\007" % texte)


def annonce(texte):
    """Une ligne d'un autre fil (reindexation, erreur): elle prend la place de
    la ligne vivante du bas, qui se redessine dessous au tour suivant."""
    _afficher("\r\033[K" + texte + "\n")


def _ligne(signe, nom, texte, fin="\n"):
    _afficher("\r\033[K   " + signe + "  " + couleur("%-12s" % nom, "1") + " " + texte + fin)


_TOUR = "▖▘▝▗"


def _toupie(k):
    r, g, b = _melange(_ROSE, _VIOLET, (math.sin(k / 3) + 1) / 2)
    return "\033[1;38;2;%d;%d;%dm%s\033[0m" % (r, g, b, _TOUR[k % 4])


def etape(nom, texte):
    """Une etape en cours: reecrite par la suivante, et animee."""
    global _en_cours
    with _CONSOLE:
        _en_cours = (nom, texte)
        _ligne(_toupie(0) if _VIVANTE else couleur("·", GRIS), nom, couleur(texte, GRIS), fin="")
    _etape_pour_l_app(nom, texte)


def faite(nom, texte, ok=True):
    global _en_cours
    with _CONSOLE:
        _en_cours = None
        _ligne(couleur("✓", VERT) if ok else couleur("!", JAUNE), nom, texte)
    _etape_pour_l_app(nom, texte, fait=True)


def detail(texte, code=GRIS):
    _afficher("\r\033[K      " + couleur("↳ ", GRIS) + couleur(texte, code) + "\n")


def _animer():
    """Fait tourner le signe de l'etape en cours, dix fois par seconde."""
    k = 0
    while True:
        time.sleep(0.09)
        k += 1
        with _CONSOLE:
            if _en_cours:
                nom, texte = _en_cours
                _ligne(_toupie(k), nom, couleur(texte, GRIS), fin="")


def milliers(n):
    return "{:,}".format(n).replace(",", " ")


def secondes(t):
    return ("%.1f s" % t).replace(".", ",")


def octets_lisibles(n):
    for unite, taille in (("Go", 1 << 30), ("Mo", 1 << 20), ("Ko", 1 << 10)):
        if n >= taille:
            return ("%.1f %s" % (n / taille, unite)).replace(".", ",")
    return "%d o" % n


# Le logo, dessine en pixels (8 de haut) et rendu en demi-blocs: quatre lignes
# de console, des jambages de deux colonnes. Degrade de la page, du rose de
# l'accent au violet, un peu plus sombre vers le bas pour lui donner du relief.
_LOGO = {
    "N": ["##....##", "###...##", "####..##", "##.##.##", "##..####", "##...###", "##....##", "##....##"],
    "E": ["######", "######", "##....", "#####.", "#####.", "##....", "######", "######"],
    "T": ["########", "########", "...##...", "...##...", "...##...", "...##...", "...##...", "...##..."],
    "F": ["######", "######", "##....", "#####.", "#####.", "##....", "##....", "##...."],
    "L": ["##....", "##....", "##....", "##....", "##....", "##....", "######", "######"],
    "O": [".######.", "########", "##....##", "##....##", "##....##", "##....##", "########", ".######."],
    "X": ["##....##", ".##..##.", "..####..", "...##...", "...##...", "..####..", ".##..##.", "##....##"],
}
_ROSE, _VIOLET = (255, 77, 141), (124, 92, 255)


def _melange(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def degrade(texte, debut=_ROSE, fin=_VIOLET, gras=True):
    """Chaque colonne prend sa teinte entre les deux couleurs."""
    n = max(1, len(texte) - 1)
    out = ""
    for k, c in enumerate(texte):
        if c == " ":
            out += c
            continue
        r, g, b = _melange(debut, fin, k / n)
        out += "\033[%s38;2;%d;%d;%dm%s" % ("1;" if gras else "", r, g, b, c)
    return out + "\033[0m"


def _logo_lignes():
    """Les quatre lignes du logo, sans couleur."""
    pixels = ["  ".join(_LOGO[l][r] for l in "NETFLOX") for r in range(8)]
    out = []
    for y in range(0, 8, 2):
        haut, bas = pixels[y], pixels[y + 1]
        out.append("".join("█" if a == "#" and b == "#" else "▀" if a == "#" else "▄" if b == "#" else " "
                           for a, b in zip(haut, bas)))
    return out


def _logo_colore(lignes, reflet=None):
    """Le degrade, et, si reflet est une colonne, une bande claire qui y passe."""
    largeur = max(len(l) for l in lignes)
    out = []
    for y, l in enumerate(lignes):
        ombre = 1 - 0.09 * y
        s = ""
        for x, c in enumerate(l):
            if c == " ":
                s += c
                continue
            r, g, b = (v * ombre for v in _melange(_ROSE, _VIOLET, x / max(1, largeur - 1)))
            if reflet is not None:
                lum = max(0.0, 1 - abs(x - reflet - y * 2) / 5)
                r, g, b = (v + (255 - v) * lum * 0.85 for v in (r, g, b))
            s += "\033[1;38;2;%d;%d;%dm%s" % (r, g, b, c)
        out.append(s + "\033[0m")
    return out


def entete():
    lignes = _logo_lignes()
    print()
    if _VIVANTE:
        # le logo apparait, puis un reflet le traverse une fois
        for l in _logo_colore(lignes):
            _afficher("   " + l + "\n")
            time.sleep(0.05)
        largeur = len(lignes[0])
        for reflet in range(-8, largeur + 10, 3):
            _afficher("\033[%dA" % len(lignes) + "".join("\r   " + l + "\n" for l in _logo_colore(lignes, reflet)))
            time.sleep(0.016)
        _afficher("\033[%dA" % len(lignes) + "".join("\r   " + l + "\n" for l in _logo_colore(lignes)))
    else:
        for l in _logo_colore(lignes):
            print("   " + l)
    print()
    print("   " + couleur("Partage de ta bibliothèque", "1") + couleur("  ·  ", GRIS) +
          couleur(time.strftime("%d/%m/%Y, %H:%M"), GRIS))
    print("   " + couleur("─" * _LARGEUR, GRIS))
    print()


def encadre(url, code):
    """Le lien, bien visible: c'est la seule chose a copier."""
    large = len(url) + 6
    teinte = {"96": (97, 214, 214), "95": _ROSE}.get(code, _ROSE)
    t = "38;2;%d;%d;%d" % teinte
    print()
    print("      " + couleur("╭" + "─" * large + "╮", t))
    print("      " + couleur("│", t) + "   " + couleur(url, "1;" + t) + "   " + couleur("│", t))
    print("      " + couleur("╰" + "─" * large + "╯", t))


def qr_console(url, legende):
    """Le QR code du lien, a scanner avec l'appareil photo du telephone. Noir
    sur blanc, avec sa marge: les telephones le lisent sur n'importe quel fond.
    Une legende a cote, au milieu, si la fenetre est assez large."""
    try:
        import qr
        lignes = qr.lignes_console(url)
    except Exception:
        return
    try:
        colonnes = shutil.get_terminal_size((100, 30)).columns
    except Exception:
        colonnes = 100
    a_cote = colonnes >= 6 + len(lignes[0]) + 4 + max(len(l) for l in legende)
    milieu = len(lignes) // 2 - len(legende) // 2
    print()
    for i, l in enumerate(lignes):
        s = "      " + "\033[38;2;10;10;16;48;2;255;255;255m" + l + "\033[0m"
        if a_cote and 0 <= i - milieu < len(legende):
            texte = legende[i - milieu]
            s += "    " + (couleur(texte, "1") if i == milieu else couleur(texte, GRIS))
        print(s)
    if not a_cote:
        for texte in legende:
            print("      " + couleur(texte, GRIS))


def info(nom, texte, code=GRIS):
    print("      " + couleur("%-15s" % nom, GRIS) + couleur(texte, code))


def copier(texte):
    if DEPUIS_APP:
        return False
    try:
        subprocess.run("clip", input=texte.encode("utf-16-le"), check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except Exception:
        return False


def copie_annoncee(url, attente=False):
    if copier(url):
        print("      " + couleur("✓ copié dans le presse-papier", VERT) +
              couleur(" · envoie-le, il marchera dès que Cloudflare l'active" if attente else " · colle-le à tes potes", GRIS))
    else:
        print("      " + couleur("copie ce lien pour le partager", GRIS))


# -------------------------------------------------------- en direct --------
class _Activite:
    """Ce que la ligne « en direct » raconte: combien d'appareils sont la, qui
    regarde quoi, combien est parti. En memoire seulement: rien n'est ecrit."""

    def __init__(self):
        self.verrou = threading.Lock()
        self.vus = {}            # adresse -> derniere requete
        self.lectures = {}       # adresse -> (serie, dernier morceau de video)
        self.octets = 0
        self.debut = time.time()

    def envoye(self, qui, rel, n):
        maintenant = time.time()
        with self.verrou:
            self.vus[qui] = maintenant
            self.octets += n
            if rel:
                morceaux = rel.split("/")
                if len(morceaux) >= 3 and morceaux[0] in DOSSIERS_MEDIA and morceaux[2].lower() not in HORS_EPISODES:
                    self.lectures[qui] = (morceaux[1], maintenant)

    def resume(self):
        maintenant = time.time()
        with self.verrou:
            appareils = sum(1 for t in self.vus.values() if maintenant - t < 120)
            series = {}
            for serie, t in self.lectures.values():
                if maintenant - t < 25:
                    series[serie] = series.get(serie, 0) + 1
            return appareils, series, self.octets, maintenant - self.debut


ACTIVITE = _Activite()
ATTENTE_LIEN = {"depuis": None}     # le lien est donne mais Cloudflare ne l'a pas encore active


def titre_lisible(dossier):
    """« mushoku-tensei-1080p-vostfr-multisub » -> « Mushoku Tensei »: le meme
    nettoyage que pour la recherche IMDb (notes_imdb.nom_propre)."""
    try:
        import notes_imdb
        t = notes_imdb.nom_propre(dossier)
    except Exception:
        t = re.sub(r"[-_ ]?(2160p|1080p|720p|480p|vostfr|vf|vo|multisub|multi)\b", " ", dossier, flags=re.I)
        t = re.sub(r"[-_]+", " ", t).strip()
    return " ".join(m[:1].upper() + m[1:] for m in t.split()) or dossier


def ligne_direct():
    """La derniere ligne de la fenetre, redessinee en place: « ● En direct ·
    2 appareils · ▶ Mushoku Tensei · 1,2 Go envoyés · depuis 14 min »."""
    if not _VIVANTE:
        return
    appareils, series, envoyes, depuis = ACTIVITE.resume()
    pouls = "●" if int(time.time() * 2) % 2 == 0 else "○"
    if ATTENTE_LIEN["depuis"]:
        morceaux = [couleur(pouls, JAUNE) + " " + couleur("Lien pas encore actif", "1") +
                    couleur(" · Cloudflare l'active (%s)" % duree_lisible(time.time() - ATTENTE_LIEN["depuis"]), GRIS)]
    else:
        morceaux = [couleur(pouls, VERT) + " " + couleur("En direct", "1")]
    if appareils:
        morceaux.append("%d appareil%s" % (appareils, "s" if appareils > 1 else ""))
    else:
        morceaux.append(couleur("personne pour l'instant", GRIS))
    if series:
        noms = ", ".join(titre_lisible(s) + (" ×%d" % n if n > 1 else "") for s, n in sorted(series.items()))
        morceaux.append(degrade("▶", gras=True) + " " + noms)
    if envoyes:
        morceaux.append(couleur(octets_lisibles(envoyes) + " envoyés", GRIS))
    morceaux.append(couleur("depuis " + duree_lisible(depuis), GRIS))
    texte = couleur("  ·  ", GRIS).join(morceaux)
    try:
        colonnes = shutil.get_terminal_size((100, 30)).columns
    except Exception:
        colonnes = 100
    # trop long pour la fenetre: on coupe le texte visible, pas les couleurs
    if len(_ANSI.sub("", texte)) + 4 > colonnes:
        texte = _couper(texte, colonnes - 5)
    with _CONSOLE:
        if _en_cours is None:
            sys.stdout.write("\r\033[K   " + texte)
            sys.stdout.flush()


def _couper(texte, n):
    out, vus = "", 0
    for morceau in re.split(r"(\033\[[0-9;]*m)", texte):
        if morceau.startswith("\033["):
            out += morceau
            continue
        reste = n - vus
        if reste <= 0:
            break
        out += morceau[:reste]
        vus += min(len(morceau), reste)
    return out + "…\033[0m"


# ----------------------------------------------------------------- mode ----
def _cartes(cartes):
    """Les choix en cartes, cote a cote si la fenetre est assez large."""
    large = 32
    blocs = []
    for num, nom, code, rgb, lignes in cartes:
        teinte = "38;2;%d;%d;%d" % rgb
        haut = couleur("╭" + "─" * large + "╮", teinte)
        tete = (couleur("│", teinte) + "  " + couleur(" %s " % num, "1;30;48;2;%d;%d;%d" % rgb) + "  " +
                couleur(nom.ljust(large - 7), "1") + couleur("│", teinte))
        corps = [couleur("│", teinte) + "  " + couleur(t.ljust(large - 2), GRIS) + couleur("│", teinte) for t in lignes]
        vide = couleur("│", teinte) + " " * large + couleur("│", teinte)
        bas = couleur("╰" + "─" * large + "╯", teinte)
        blocs.append([haut, tete, vide] + corps + [bas])
    try:
        colonnes = shutil.get_terminal_size((100, 30)).columns
    except Exception:
        colonnes = 100
    if colonnes >= 2 * (large + 2) + 8:
        for ligne in zip(*blocs):
            print("   " + "  ".join(ligne))
    else:
        for b in blocs:
            for ligne in b:
                print("   " + ligne)


def demander_mode():
    """Deux usages bien differents, on laisse choisir plutot que deviner."""
    print("   " + couleur("Comment veux-tu partager ?", "1"))
    print()
    _cartes([("1", "Local", CYAN, (97, 214, 214), ["Sur ta box uniquement :", "rien ne sort de chez toi."]),
             ("2", "Internet", ROSE, (255, 77, 141), ["Un lien public temporaire,", "accessible de partout."])])
    print()
    while True:
        try:
            rep = input("   " + degrade("›", gras=True) + " Ton choix " + couleur("(1 par défaut)", GRIS) + " : ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if rep in ("", "1", "l", "local"):
            return "local"
        if rep in ("2", "i", "internet", "en ligne", "ligne"):
            return "internet"
        print("   " + couleur("Tape 1 ou 2.", GRIS))


def mode_demande():
    """Le mode peut aussi venir de la ligne de commande, pour les raccourcis."""
    for a in sys.argv[1:]:
        a = a.lstrip("-").lower()
        if a in ("l", "local"):
            return "local"
        if a in ("i", "internet", "online", "ligne"):
            return "internet"
    return None


def rafraichir_notes():
    """Remet a jour les notes IMDb des episodes avant de construire l'index.

    L'ordre compte: l'index recopie les bibliotheque.json dans le manifeste, il
    faut donc que les notes y soient deja quand il passe. Le module ne
    telecharge que si IMDb a publie depuis la veille — un lancement ordinaire
    ne coute rien. Et s'il echoue, on continue sans lui: un partage ne doit pas
    dependre de la sante d'un site tiers.

    Ce que le module raconte en route (fichiers recuperes, series revues) ne
    fait que passer sur la ligne de l'etape; ce qui demande un oeil — une serie
    reconnue, une autre a identifier a la main — reste affiche dessous.
    """
    try:
        import notes_imdb
    except Exception:
        return
    gardes, revues = [], [0]

    def log(m):
        m = _ANSI.sub("", m).strip()
        r = re.match(r"a revoir \((\d+)\)", m)
        if r:
            revues[0] = int(r.group(1))
            etape("Notes IMDb", "vérifie les épisodes de %d série(s)…" % revues[0])
        elif re.match(r"title\.\w+\.tsv\.gz : ", m):
            nom, quoi = m.split(" : ", 1)
            etape("Notes IMDb", "%s : %s…" % (nom.split(".")[1], quoi.replace("recuperes", "récupérés")))
        else:
            m = re.sub(r"\s{2,}", " · ", m)
            for brut, joli in (("nouvelle(s) serie(s) :", "nouvelle(s) série(s) :"),
                               ("identifiee :", "reconnue :"),
                               ("a la main :", "à identifier à la main :"),
                               ("dossier disparu, fiche oubliee :", "dossier disparu, fiche oubliée :")):
                if m.startswith(brut):
                    m = joli + m[len(brut):]
            gardes.append(m)
            etape("Notes IMDb", m[:60])

    etape("Notes IMDb", "vérification…")
    notes_imdb.VERROU_FICHES = _verrou_notes
    try:
        res = notes_imdb.maj(log=log)
    except Exception as e:
        faite("Notes IMDb", couleur("indisponibles (%s)" % e, JAUNE), ok=False)
        return
    if not res:
        faite("Notes IMDb", couleur("indisponibles pour l'instant", JAUNE), ok=False)
    else:
        ajout, _laissees, titres, _ = res
        if ajout or titres:
            texte = couleur("%d note(s) et %d titre(s) ajoutés" % (ajout, titres), VERT)
        else:
            texte = "à jour"
        if revues[0]:
            texte += couleur(" · %d série(s) revérifiée(s)" % revues[0], GRIS)
        faite("Notes IMDb", texte)
    for m in gardes:
        a_voir = m.startswith(("à identifier", "illisible", "aucune serie"))
        detail(m, JAUNE if a_voir else GRIS)


# ----------------------------------------------------------------- main ----
def main():
    global _VIVANTE
    os.system("")                               # active les couleurs sur la console Windows
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    # une vraie fenetre: le logo s'anime, les etapes tournent, le bas vit.
    # Redirige vers un fichier, ou NETFLOX_SOBRE=1: du texte simple.
    _VIVANTE = sys.stdout.isatty() and not os.environ.get("NETFLOX_SOBRE")
    if _VIVANTE:
        threading.Thread(target=_animer, daemon=True).start()
    titre_fenetre("Netflox · démarrage…")
    entete()

    mode = mode_demande() or demander_mode()
    if mode is None:                            # fenetre fermee ou Ctrl+C au choix: rien de grave
        print("   " + couleur("Annulé : rien n'a été partagé.", GRIS))
        return 0
    if DEPUIS_APP:
        surveiller_l_app()
    suivre_etat_partage(mode)
    print()
    if _VIVANTE:
        sans_edition_rapide()
    journal("demarrage", "partage", "Netflox %s, mode %s, Python %s" % (VERSION, mode, sys.version.split()[0]))

    # 06.1: partager.bat local --sans-imdb demarre sans attendre IMDb ni TVmaze
    if any(a.lstrip("-").lower() == "sans-imdb" for a in sys.argv[1:]):
        faite("Notes IMDb", couleur("pas cette fois (--sans-imdb)", GRIS))
    else:
        rafraichir_notes()

    etape("Index", "liste les fichiers…")
    debut = time.time()
    chemin, nb = construire_index()
    if chemin is None:
        faite("Index", couleur("aucun dossier videos/ trouvé", ROUGE), ok=False)
        return 1
    faite("Index", "%s fichiers" % milliers(nb) + couleur(" · " + secondes(time.time() - debut), GRIS))
    if IGNORES["n"]:
        detail("%d fichier(s) ou dossier(s) ignoré(s) : nom illisible ou chemin trop long (%s)"
               % (IGNORES["n"], IGNORES["exemple"][:50]), JAUNE)
    try:
        import PIL  # noqa: F401
    except ImportError:
        detail("affiches non allégées (lentes en 4G) : py -m pip install pillow", JAUNE)
    threading.Thread(target=reindexer_en_continu, daemon=True).start()
    mesurer_edits_en_fond()                      # le son des edits ajoutes depuis la derniere fois
    purger_supprimes()
    purger_cache_affiches()
    purger_journaux()
    purger_temporaires()
    CODE_PARTAGE["valeur"] = code_demande()
    etape("Sauvegarde", "copie des fiches et des comptes…")
    sauves = sauvegarder_au_lancement()
    rates = DERNIERE_SAUVEGARDE["erreurs"] + DERNIERE_SAUVEGARDE["illisibles"]
    faite("Sauvegarde", "%d fiches et comptes" % sauves + couleur(" → %s/" % SAUVEGARDES, GRIS), ok=not rates)
    if rates:
        detail("%d souci(s), le detail est dans sauvegarde.log : %s" % (len(rates), rates[0]), JAUNE)
    for r in DERNIERE_SAUVEGARDE["retrecies"][:3]:
        detail("fiche bien plus petite qu'à la sauvegarde d'avant : %s" % r, JAUNE)
    # 06.3: une copie sur ce disque ne protege pas d'une panne de ce disque
    jours, _dest = etat_hors_disque()
    if jours is None:
        detail("aucune copie hors de ce disque : py outils/sauvegarder.py --vers <autre disque>", GRIS)
    elif jours > 7:
        detail("dernière copie hors disque il y a %d jours : py outils/sauvegarder.py --vers …" % jours, JAUNE)
    # apres la sauvegarde: ce qui part y reste, au cas ou
    try:
        purger_positions()
    except Exception:
        pass

    if mode == "local":
        return partage_local()
    return partage_internet()


def sans_edition_rapide():
    """Dans l'ancienne console de Windows, un clic dans la fenetre commence une
    selection et met tout le programme en pause (serveur compris) jusqu'a
    Echap: un invite voyait sa video s'arreter. Le lien est deja copie et
    affiche en QR code: la selection a la souris est coupee."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        entree = k32.GetStdHandle(-10)               # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(entree, ctypes.byref(mode)):
            # sans ENABLE_QUICK_EDIT_MODE (0x40), avec ENABLE_EXTENDED_FLAGS (0x80)
            k32.SetConsoleMode(entree, (mode.value & ~0x40) | 0x80)
    except Exception:
        pass


def fin_d_ecran():
    print()
    print("   " + couleur("─" * _LARGEUR, GRIS))
    print("   " + couleur("Ctrl+C", "1") + couleur(" ou la croix pour arrêter le partage", GRIS))
    if not _VIVANTE:
        print("   " + couleur("●", VERT) + " Partage en cours")
    else:
        print()
        ligne_direct()


def reseau_public():
    """Le reseau actif est-il classe « public » par Windows ? Faux si on ne sait pas."""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "(Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -eq 'Internet' }).NetworkCategory"],
                           capture_output=True, text=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "Public" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def partage_local():
    """On ecoute sur toute la maison: le lien marche sur le telephone et la
    television, mais il s'arrete a la box."""
    serveur = serveur_sur("0.0.0.0", 8000)
    port = serveur.server_address[1]
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    journal("demarrage", "partage", "local, port %d" % port)
    url = "http://%s:%d" % (adresse_locale(), port)
    faite("Serveur", "prêt sur ton réseau " + couleur("(box uniquement)", GRIS))
    titre_fenetre("Netflox · en ligne sur ta box")
    encadre(url, CYAN)
    ecrire_etat_partage(url, "local", True)
    etat_partage(comptes=lien_comptes(port))
    if port != 8000:
        # le lien habituel ne marchera pas: autant le savoir avant les invites
        print("      " + couleur("! Le port 8000 est pris par un autre logiciel : ce lien n'est pas celui d'habitude.", JAUNE))
    copie_annoncee(url)
    qr_console(url, ["Scanne-moi avec ton téléphone", "(appareil photo, sur la même box)", "", "et Netflox s'ouvre direct."])
    print()
    info("Où l'ouvrir", "téléphone, télé, PC… sur la même box")
    if CODE_PARTAGE["valeur"]:
        info("Code", CODE_PARTAGE["valeur"], "1")
    info("Sur ce PC", "http://127.0.0.1:%d" % port)
    info("Comptes", lien_comptes(port))
    print()
    print("      " + couleur("! Si Windows demande d'autoriser Python, accepte (réseau privé).", JAUNE))
    print("      " + couleur("  Sur la box, rien n'est chiffré : à réserver à un réseau de confiance.", GRIS))
    if reseau_public():
        print("      " + couleur("! Windows classe ce réseau en « public » (café, hôtel…) : tout appareil", JAUNE))
        print("      " + couleur("  branché dessus verrait ta bibliothèque. Préfère le mode Internet,", JAUNE))
        print("      " + couleur("  ou ajoute un code : partager.bat local --code 1234", JAUNE))
    fin_d_ecran()
    attendre(serveur, None)
    return 0


def partage_internet():
    """Un tunnel Cloudflare donne une adresse publique le temps de la fenetre."""
    serveur = serveur_sur("127.0.0.1")
    port = serveur.server_address[1]
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    faite("Serveur", "http://127.0.0.1:%d" % port + couleur(" · sur ce PC", GRIS))
    journal("demarrage", "partage", "internet, port %d" % port)

    exe = trouver_cloudflared()
    if not exe:
        faite("Tunnel", couleur("cloudflared introuvable", ROUGE), ok=False)
        detail("pose cloudflared.exe dans outils/, ou installe-le :")
        detail("winget install --id Cloudflare.cloudflared", CYAN)
        etat_partage(lien="http://127.0.0.1:%d" % port, actif=True, etape=None,
                     note="cloudflared est introuvable : ce partage ne s'ouvre que sur ce PC. "
                          "Installe-le (winget install Cloudflare.cloudflared) ou choisis « Sur ta box ».")
        detail("en attendant, ce partage ne s'ouvre que sur ce PC ; pour les écrans")
        detail("de la maison, relance et choisis 1 (Local).")
        print()
        info("Sur ce PC", "http://127.0.0.1:%d" % port)
        info("Comptes", lien_comptes(port))
        fin_d_ecran()
        attendre(serveur, None)
        return 0

    version, age = version_cloudflared(exe)
    if version:
        journal("tunnel", "partage", "cloudflared %s (%s)" % (version, exe))
        if age is not None and age > 183:
            detail("cloudflared %s date de plus de 6 mois : winget upgrade Cloudflare.cloudflared" % version, JAUNE)
    tunnel = Tunnel(exe, port)
    _a_la_fermeture(lambda: _nettoyer(serveur, tunnel))
    try:
        ouvert = tunnel.ouvrir()
    except KeyboardInterrupt:
        faite("Tunnel", couleur("annulé", GRIS), ok=False)
        _nettoyer(serveur, tunnel)
        faite("Arrêt", couleur("partage arrêté", GRIS))
        titre_fenetre("Netflox · arrêté")
        return 0
    if not ouvert:
        print()
        info("Sur ce PC", "http://127.0.0.1:%d" % port)
        detail("le partage reste ouvert : un nouveau lien sera demandé dans quelques minutes.")
        fin_d_ecran()
    attendre(serveur, tunnel)
    return 0


def _nettoyer(serveur, tunnel):
    """Ce que la fermeture doit defaire, quelle qu'elle soit: Ctrl+C, la croix
    de la fenetre, la fin de session Windows."""
    if tunnel is not None:
        tunnel.fermer()
    try:
        serveur.shutdown()
    except Exception:
        pass
    _fin_de_partage()


def reseau_repond():
    """Internet repond-il ? (le nom de trycloudflare.com se resout). Pendant
    une coupure, inutile de demander un lien: on attend que le reseau revienne."""
    try:
        socket.getaddrinfo("trycloudflare.com", 443, socket.AF_INET, socket.SOCK_STREAM)
        return True
    except OSError:
        return bool(resolution_publique("trycloudflare.com"))


def attendre(serveur, tunnel):
    """Jusqu'a Ctrl+C (ou la fermeture de la fenetre). Si le tunnel tombe
    (coupure, mise en veille), on en rouvre un: le serveur, lui, n'a pas bouge,
    et le nouveau lien s'affiche et se copie comme le premier. Le partage ne
    s'arrete plus jamais faute de tunnel (avant: au bout de 5 echecs, et le
    serveur avec): apres 5 essais rapproches, un essai toutes les 3 minutes,
    seulement quand le reseau repond — jamais des liens demandes a la chaine."""
    _a_la_fermeture(lambda: _nettoyer(serveur, tunnel))
    essais, stable_depuis = 0, time.time()
    if tunnel is not None:
        tunnel.surveiller()
    try:
        while True:
            if tunnel is not None and not tunnel.vivant():
                if time.time() - stable_depuis > 600:
                    essais = 0                       # il avait tenu: on repart de zero
                essais += 1
                attente = min(60, 5 * 2 ** (essais - 1)) if essais <= 5 else 180
                _afficher("\r\033[K")
                if essais <= 5:
                    faite("Tunnel", couleur("coupé · nouvel essai dans %d s (%d/5)" % (attente, essais), JAUNE), ok=False)
                else:
                    faite("Tunnel", couleur("en attente · nouvel essai dans %d min" % (attente // 60), JAUNE) +
                          couleur(" · le partage reste ouvert sur ce PC", GRIS), ok=False)
                journal("tunnel", "partage", "coupe, essai %d" % essais)
                etat_partage(actif=False, note="Le tunnel est coupé : nouvel essai dans %s." % duree_lisible(attente))
                fin = time.time() + attente
                while time.time() < fin:
                    ligne_direct()
                    time.sleep(0.5)
                if not reseau_repond():
                    _afficher("\r\033[K")
                    faite("Tunnel", couleur("en attente du réseau", JAUNE), ok=False)
                    continue
                if tunnel.ouvrir():
                    stable_depuis = time.time()
                continue
            ligne_direct()
            time.sleep(0.5)
    except KeyboardInterrupt:
        _afficher("\r\033[K")

    etape("Arrêt", "fermeture…")
    _nettoyer(serveur, tunnel)
    _appareils, _series, envoyes, depuis = ACTIVITE.resume()
    journal("arret", "partage", "apres %s, %s envoyes" % (duree_lisible(depuis), octets_lisibles(envoyes)))
    faite("Arrêt", couleur("partage arrêté", GRIS))
    titre_fenetre("Netflox · arrêté")


# ------------------------------------------------------------ la fermeture --
_deja_nettoye = threading.Event()
_gardien = []                                   # garde la fonction de rappel en vie
_a_faire = []                                   # ce qu'elle fait: change si le tunnel change


def _fin_de_partage():
    """Le partage est fini: les fils de fond (guet du lien) s'arretent. L'index
    n'est pas efface: une autre fenetre de partage peut s'en servir."""
    _deja_nettoye.set()


def _a_la_fermeture(faire):
    """La croix de la fenetre ne passe pas par Ctrl+C: Windows previent la
    console et lui laisse quelques secondes. On les emploie a fermer le
    tunnel et a ranger l'index."""
    if os.name != "nt":
        return
    _a_faire[:] = [faire]
    if _gardien:
        return
    try:
        import ctypes
        from ctypes import wintypes
        RAPPEL = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def rappel(genre):
            if genre in (2, 5, 6):              # fermeture, fin de session, arret
                try:
                    _a_faire[0]()
                except Exception:
                    pass
                return False
            return False                        # Ctrl+C: le KeyboardInterrupt habituel
        r = RAPPEL(rappel)
        _gardien.append(r)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(r, True)
    except Exception:
        pass


def lancer():
    """main(), mais une erreur imprevue est dite (et ecrite en entier dans
    journaux/erreurs.log) au lieu de fermer la fenetre sur une trace anglaise."""
    try:
        return main()
    except KeyboardInterrupt:
        _afficher("\r\033[K")
        print("   " + couleur("Annulé.", GRIS))
        return 0
    except Exception:
        import traceback
        trace = traceback.format_exc()
        try:
            dossier = os.path.join(RACINE, JOURNAUX)
            os.makedirs(dossier, exist_ok=True)
            with open(os.path.join(dossier, "erreurs.log"), "a", encoding="utf-8") as f:
                f.write("--- %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), trace))
        except OSError:
            pass
        journal("erreur", "partage", trace.strip().splitlines()[-1])
        _afficher("\r\033[K")
        print()
        print("   " + couleur("! Le partage s'est arrêté sur une erreur : %s" % trace.strip().splitlines()[-1][:120], ROUGE))
        print("   " + couleur("  Le détail est dans journaux/erreurs.log.", GRIS))
        return 1


if __name__ == "__main__":
    sys.exit(lancer())
