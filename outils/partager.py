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
import gzip
import hashlib
import hmac
import io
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
SUB_EXT = {"vtt"}
AUD_EXT = {"m4a", "mp3", "aac", "opus", "ogg", "wav"}


# Le code de la page, dossier par dossier, et ce qu'on y sert: rien d'autre
# qu'un script, une icone ou une feuille de style ne sort de ces dossiers.
CODE_PAGE = {"js": {"js"}, "assets": {"js", "css", "wasm", "map"},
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
          "system volume information", "outils"}

# Types que Windows ne connait pas toujours: sans eux le navigateur refuse de lire
mimetypes.add_type("video/mp2t", ".ts")
mimetypes.add_type("video/mp4", ".m4v")
mimetypes.add_type("video/x-matroska", ".mkv")
mimetypes.add_type("text/markdown", ".md")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/vtt", ".vtt")


def couleur(txt, code):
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
def rafraichir_fiches():
    """Les fiches bougent pendant que le partage tourne: une note, une
    categorie, des edits annotes. On les relit a chaque demande de l'index —
    une trentaine de petits fichiers — sans reparcourir toute la bibliotheque."""
    cible = os.path.join(RACINE, MANIFESTE)
    with _verrou_index:
        try:
            with open(cible, encoding="utf-8") as f:
                data = json.load(f)
            base = os.path.join(RACINE, str(data.get("base", "videos/")).strip("/"))
            series = os.listdir(base)
        except (OSError, ValueError):
            return
        fiches = {}
        for serie in series:
            if serie.lower() in SAUTER or not os.path.isdir(os.path.join(base, serie)):
                continue
            fiche = fiche_serie(os.path.join(base, serie))
            if fiche:
                fiches[serie] = fiche
        if fiches == data.get("fiches"):
            return
        data["fiches"] = fiches
        tmp = cible + ".tmp"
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


def construire_index():
    """Liste les media d'un dossier de la bibliotheque: [chemin, taille, date]."""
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
    while pile:
        dossier, prefixe = pile.pop()
        try:
            it = os.scandir(dossier)
        except OSError:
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
                try:
                    st = d.stat()
                except OSError:
                    continue
                fichiers.append([rel, st.st_size, int(st.st_mtime * 1000)])
        if a_fiche and prefixe.count("/") == 1:     # un seul par serie, a sa racine
            fiche = fiche_serie(dossier)
            if fiche:
                accompagnements[prefixe[:-1]] = fiche

    fichiers.sort(key=lambda f: f[0])
    global _videos_indexees
    _videos_indexees = {f[0] for f in fichiers if f[0].rsplit(".", 1)[-1].lower() in VIDEO_EXT}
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
    tmp = cible + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, cible)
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
    global _ADRESSES_HOTE, _ADRESSES_DATE
    # relevees toutes les 5 minutes: l'adresse sur la box peut changer (DHCP, VPN)
    if _ADRESSES_HOTE is None or time.time() - _ADRESSES_DATE > 300:
        _ADRESSES_DATE = time.time()
        a = {"127.0.0.1", "::1", adresse_locale()}
        try:
            a.update(socket.gethostbyname_ex(socket.gethostname())[2])
        except OSError:
            pass
        _ADRESSES_HOTE = a
    ip = handler.client_address[0]
    if ip.startswith("::ffff:"):
        ip = ip[7:]
    return ip in _ADRESSES_HOTE


def _base_media():
    for nom in DOSSIERS_MEDIA:
        base = os.path.join(RACINE, nom)
        if os.path.isdir(base):
            return base
    return None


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
    tmp = "%s.%d.tmp" % (chemin, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, chemin)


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
    if not morceaux[0] or "\\" in chemin or any(m in ("", ".", "..") for m in morceaux):
        return False, "cible"
    base = _base_media()
    dossier = os.path.join(base, morceaux[0]) if base else None
    if not dossier or not os.path.isdir(dossier):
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
                if n: votes[invite] = n
                else: votes.pop(invite, None)
                if votes: data["serie"] = votes
                else: data.pop("serie", None)
            else:
                eps = data.get("episodes") if isinstance(data.get("episodes"), dict) else {}
                votes = eps.get(court) if isinstance(eps.get(court), dict) else {}
                if n: votes[invite] = n
                else: votes.pop(invite, None)
                if votes: eps[court] = votes
                else: eps.pop(court, None)
                if eps: data["episodes"] = eps
                else: data.pop("episodes", None)
        _ecrire(fichier, data)
    return True, ""


REPERES = {"intro": "generiques", "fin": "generiques_fin"}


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
    if not isinstance(serie, str) or not serie or serie in (".", "..") or any(c in serie for c in "/\\:"):
        return False, "serie"
    base = _base_media()
    dossier = os.path.join(base, serie) if base else None
    if not dossier or not os.path.isdir(dossier):
        return False, "serie inconnue"
    if not isinstance(segs, dict) or not 1 <= len(segs) <= 1000:
        return False, "reperes"
    propres = {}
    for court, seg in segs.items():
        morceaux = court.split("/") if isinstance(court, str) else []
        if not morceaux or any(m in ("", ".", "..") or ":" in m or "\\" in m for m in morceaux):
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
    if not morceaux or any(m in ("", ".", "..") or ":" in m or "\\" in m for m in morceaux):
        return None
    ext = morceaux[-1].rsplit(".", 1)[-1].lower() if "." in morceaux[-1] else ""
    if ext not in exts or not os.path.isfile(os.path.join(dossier, *morceaux)):
        return None
    return court


def annoter_edits(d):
    """Jusqu'ou chaque edit montre l'histoire, pose par l'hote depuis la page
    (meme depuis son lien de partage), dans le bibliotheque.json de la serie:
    « spoil_edits »: {"edits/x.mov": "saison1/x_5.mp4" | "aucun" | "suite"}.
    d = {"serie": "...", "edits": {"edits/x.mov": valeur, ou null pour retirer}}.
    C'est ce qu'ecrivait annoter-edits.html, qui exigeait d'etre devant le PC."""
    serie, edits = d.get("serie"), d.get("edits")
    if not isinstance(serie, str) or not serie or serie in (".", "..") or any(c in serie for c in "/\\:"):
        return False, "serie"
    base = _base_media()
    dossier = os.path.join(base, serie) if base else None
    if not dossier or not os.path.isdir(dossier):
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
_verrou_comptes = threading.Lock()
_echecs = {}                                    # adresse -> heures des mots de passe rates
ECHECS_MAX, ECHECS_FENETRE = 8, 600             # 8 essais rates en 10 minutes: on fait attendre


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
    invite pouvait l'inventer et changer d'adresse a chaque essai."""
    ip = handler.client_address[0]
    if ip in ("127.0.0.1", "::1") and handler.headers.get("Cf-Connecting-Ip"):
        return handler.headers.get("Cf-Connecting-Ip")
    return ip


_inscriptions = {}                              # adresse -> heures des comptes crees
INSCRIPTIONS_MAX, INSCRIPTIONS_FENETRE = 5, 3600


def _trop(table, handler, maximum, fenetre):
    maintenant = time.time()
    _purger(table, fenetre)
    l = [t for t in table.get(_qui(handler), []) if maintenant - t < fenetre]
    table[_qui(handler)] = l
    return len(l) >= maximum


def _trop_d_inscriptions(handler):
    return _trop(_inscriptions, handler, INSCRIPTIONS_MAX, INSCRIPTIONS_FENETRE)


def _trop_d_echecs(handler):
    return _trop(_echecs, handler, ECHECS_MAX, ECHECS_FENETRE)


# Les votes: un invite qui note toute une saison d'affilee reste loin du
# plafond; un script qui inonde les fiches de faux votes s'y heurte.
_votes_recents = {}
VOTES_MAX, VOTES_FENETRE = 240, 600


def _trop_de_votes(handler):
    if _trop(_votes_recents, handler, VOTES_MAX, VOTES_FENETRE):
        return True
    _votes_recents.setdefault(_qui(handler), []).append(time.time())
    return False


def compte_inscrire(pseudo, mdp, donnees, handler=None):
    if handler is not None and _trop_d_inscriptions(handler):
        return None, "Trop de comptes créés d'ici : réessaie plus tard"
    if not isinstance(pseudo, str) or not PSEUDO.match(pseudo.strip()):
        return None, "Pseudo : 3 à 24 lettres, chiffres, espaces, . _ -"
    if not isinstance(mdp, str) or not MDP_MIN <= len(mdp) <= 200:
        return None, "Mot de passe : %d caractères au moins" % MDP_MIN
    fid = _id_compte(pseudo)
    fichier = os.path.join(_dossier_comptes(), fid + ".json")
    if os.path.exists(fichier):
        return None, "Ce pseudo est déjà pris"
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
    if handler is not None:
        _inscriptions.setdefault(_qui(handler), []).append(time.time())
    return (compte, fid + "." + jeton), ""


def compte_connecter(handler, pseudo, mdp):
    if _trop_d_echecs(handler):
        return None, "Trop d'essais : réessaie dans quelques minutes"
    if not isinstance(pseudo, str) or not isinstance(mdp, str) or not PSEUDO.match(pseudo.strip()) or len(mdp) > 200:
        return None, "Pseudo ou mot de passe incorrect"
    fid = _id_compte(pseudo)
    fichier = os.path.join(_dossier_comptes(), fid + ".json")
    lu = _lire_ou(fichier, None)                # le calcul se fait hors du verrou
    bon = bool(lu) and hmac.compare_digest(lu.get("hash", ""), _hacher(mdp, lu.get("sel", "00")))
    if not bon:
        _echecs.setdefault(_qui(handler), []).append(time.time())
        return None, "Pseudo ou mot de passe incorrect"
    with _verrou_comptes:
        compte = _lire_ou(fichier, None)
        # le mot de passe a pu changer entre-temps (panneau des comptes)
        if not compte or compte.get("hash") != lu.get("hash"):
            _echecs.setdefault(_qui(handler), []).append(time.time())
            return None, "Pseudo ou mot de passe incorrect"
        jeton = _ouvrir_session(compte)
        _ecrire(fichier, compte)
    _echecs.pop(_qui(handler), None)            # la bonne reponse efface les essais rates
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
        if re.match(r"(pg|rd|sc|fav)\.", k) and isinstance(v, dict) and isinstance(ici, dict):
            if (v.get("at") or 0) >= (ici.get("at") or 0):
                out[k] = v
        elif k.startswith("oubli.") and isinstance(v, (int, float)) and isinstance(ici, (int, float)):
            out[k] = max(v, ici)
        elif k == "edstats" and isinstance(v, dict) and isinstance(ici, dict):
            out[k] = fusionner_edstats(ici, v)
        elif k == "edvus" and isinstance(v, dict) and isinstance(ici, dict):
            out[k] = dict(ici, **v)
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
        if len(parts) < 2 or ext not in VIDEO_EXT or any(p.lower() in ("edits", "edit", "amv", "amvs") for p in parts[1:-1]):
            continue
        out[parts[0]] = out.get(parts[0], 0) + 1
    return out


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


def _resume_compte(fid, c):
    d = c.get("donnees") or {}
    vus = en_cours = 0
    dernier = c.get("maj") or 0
    series = set()
    for k, v in d.items():
        if k.startswith("pg.") and isinstance(v, dict):
            series.add(k[3:].split("/", 1)[0])
            if v.get("done"): vus += 1
            elif (v.get("t") or 0) > 20: en_cours += 1
            dernier = max(dernier, int((v.get("at") or 0) / 1000))
    return {"id": fid, "pseudo": c.get("pseudo"), "cree": c.get("cree"), "actif": dernier,
            "hote": bool(c.get("hote")), "appareils": len(c.get("sessions") or {}),
            "vus": vus, "enCours": en_cours, "series": len(series)}


def admin(action, d):
    dossier = _dossier_comptes()
    if action == "liste":
        out = []
        if os.path.isdir(dossier):
            for nom in os.listdir(dossier):
                if nom.endswith(".json") and FID.match(nom[:-5]):
                    c = _lire_ou(os.path.join(dossier, nom), None)
                    if c:
                        out.append(_resume_compte(nom[:-5], c))
        out.sort(key=lambda x: -(x["actif"] or 0))
        return {"ok": True, "comptes": out}

    fid = d.get("id")
    if not isinstance(fid, str) or not FID.match(fid):
        return {"ok": False, "erreur": "compte inconnu"}
    fichier = os.path.join(dossier, fid + ".json")
    with _verrou_comptes:
        c = _lire_ou(fichier, None)
        if not c:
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
                pct = round(100 * (v.get("t") or 0) / v["d"]) if v.get("d") else 0
                s["episodes"].append({"rel": rel.split("/", 1)[1] if "/" in rel else rel,
                                      "vu": bool(v.get("done")), "pct": min(100, pct), "at": v.get("at")})
                if v.get("done"):
                    s["vus"] += 1
            for s in par.values():
                s["episodes"].sort(key=lambda e: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", e["rel"])])
            iid = (c.get("donnees") or {}).get("inviteId")
            return {"ok": True, "compte": _resume_compte(fid, c),
                    "series": sorted(par.values(), key=lambda s: -max([e["at"] or 0 for e in s["episodes"]] or [0])),
                    "notes": _votes_de(iid) if isinstance(iid, str) else []}

        if action == "mdp":
            mdp = d.get("mdp")
            if not isinstance(mdp, str) or not MDP_MIN <= len(mdp) <= 200:
                return {"ok": False, "erreur": "Mot de passe : %d caractères au moins" % MDP_MIN}
            c["sel"] = secrets.token_hex(16)
            c["hash"] = _hacher(mdp, c["sel"])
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


# ------------------------------------------------ l'index tenu a jour -----
REINDEX_DELAI = 180


_videos_indexees = set()


def noter_nouveaux_episodes():
    """Passe notes_imdb sur la bibliotheque, sans rien afficher: la page
    reprend les fiches a la prochaine demande de l'index."""
    try:
        import notes_imdb
        notes_imdb.VERROU_FICHES = _verrou_notes   # l'hote peut noter pendant ce temps
        notes_imdb.maj(log=lambda m: None)
    except Exception:
        pass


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
                    construire_index()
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
    try:
        if base:
            for serie in os.listdir(base):
                for nom in (ACCOMPAGNEMENT, NOTES_INVITES):
                    src = os.path.join(base, serie, nom)
                    if os.path.isfile(src):
                        os.makedirs(os.path.join(dest, "videos", serie), exist_ok=True)
                        shutil.copy2(src, os.path.join(dest, "videos", serie, nom))
                        n += 1
        comptes = _dossier_comptes()
        for sous in ("", "supprimes"):
            dossier = os.path.join(comptes, sous) if sous else comptes
            if not os.path.isdir(dossier):
                continue
            for nom in os.listdir(dossier):
                if nom.endswith(".json") and not nom.endswith(".avant-app.json"):
                    cible = os.path.join(dest, "comptes", sous) if sous else os.path.join(dest, "comptes")
                    os.makedirs(cible, exist_ok=True)
                    shutil.copy2(os.path.join(dossier, nom), os.path.join(cible, nom))
                    n += 1
        anciennes = sorted(d for d in os.listdir(racine) if os.path.isdir(os.path.join(racine, d)))
        for vieille in anciennes[:-SAUVEGARDES_GARDEES]:
            shutil.rmtree(os.path.join(racine, vieille), ignore_errors=True)
    except OSError:
        pass
    return n


# --------------------------------------------------- affiches allegees -----
"""Certaines jaquettes pesent 5 Mo pour 168 px affiches: en 4G, l'accueil
mettait des dizaines de secondes. La page demande ?mini=400 (vignettes) ou
?mini=1280 (grandes images de fond): le serveur en fait une fois une copie
reduite en JPEG, rangee dans cache-affiches/, et la sert ensuite telle quelle.
L'original n'est jamais touche."""
CACHE_AFFICHES = "cache-affiches"
_verrou_affiches = threading.Lock()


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
    cible = os.path.join(RACINE, CACHE_AFFICHES, cle + ".jpg")
    if os.path.isfile(cible):
        return cible
    with _verrou_affiches:
        if os.path.isfile(cible):
            return cible
        try:
            with Image.open(chemin) as im:
                if im.width <= largeur and st.st_size < 400 * 1024:
                    return None                  # deja legere: l'original fait l'affaire
                im = im.convert("RGB")
                im.thumbnail((largeur, largeur * 3))
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                tmp = cible + ".%d.tmp" % threading.get_ident()
                im.save(tmp, "JPEG", quality=82, optimize=True, progressive=True)
                os.replace(tmp, cible)
                return cible
        except Exception:
            return None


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
        # la connexion sert plusieurs fichiers d'affilee: la duree ne vaut que pour celui-ci
        garder, self._garder = getattr(self, "_garder", None), None
        self.send_header("Cache-Control", "max-age=%d" % garder if garder else "no-cache")
        super().end_headers()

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
            if rel == "comptes.html":               # la gestion des comptes: l'hote seul
                return est_machine_hote(self)
            return False
        premier = morceaux[0].lower()
        # js/ porte le code de la page: sans lui l'invite recoit une coquille vide
        if premier in CODE_PAGE:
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
        # qui regarde: l'hote note dans sa fiche, un invite dans celle des invites;
        # et, s'il est connecte, son compte avec ce qu'il y a range
        if self._chemin() == "/__moi":
            compte = _session(self)[0]
            # l'empreinte publiee de son identifiant de vote: pour retrouver ses notes dans l'index
            iid = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("i", [""])[0]
            return self._json({"hote": est_hote(self), "machine": est_machine_hote(self), "comptes": True,
                               "monVote": hache_invite(iid) if INVITE.match(iid or "") else None,
                               "compte": {"pseudo": compte["pseudo"], "donnees": compte.get("donnees") or {},
                                          "hote": bool(compte.get("hote"))}
                                         if compte else None})
        super().do_GET()

    def do_POST(self):
        chemin = self._chemin()
        if chemin not in ("/__noter", "/__generique", "/__spoil") and not chemin.startswith("/__compte/") and not chemin.startswith("/__admin/"):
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
                  else 128 * 1024 if chemin == "/__generique" else 4096)   # une saison entiere de reperes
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
        if chemin.startswith("/__compte/"):
            try:
                return self._compte(chemin[len("/__compte/"):], d)
            except Exception:
                return self._json({"ok": False, "erreur": "erreur du partage"}, 500)
        if chemin.startswith("/__admin/"):
            if not est_machine_hote(self):
                return self._json({"ok": False, "erreur": "depuis la machine de l'hote seulement"}, 403)
            try:
                return self._json(admin(chemin[len("/__admin/"):], d))
            except Exception as e:
                # le detail reste dans la console de l'hote, pas dans la reponse
                annonce("      " + couleur("↳ gestion des comptes : %s" % e.__class__.__name__, "90"))
                return self._json({"ok": False, "erreur": "le partage n'a pas pu le faire"}, 500)
        if chemin == "/__generique":
            # les reperes de generique sont ceux de l'hote: sa machine, ou son compte
            if not est_hote(self):
                return self._json({"ok": False, "erreur": "reserve a l'hote"}, 403)
            try:
                ok, raison = reperer(d)
            except OSError:
                ok, raison = False, "ecriture impossible"
            return self._json({"ok": ok, "erreur": raison}, 200 if ok else 400)
        if chemin == "/__spoil":
            # ce que montre chaque edit: l'hote seul le dit, pour tout le monde
            if not est_hote(self):
                return self._json({"ok": False, "erreur": "reserve a l'hote"}, 403)
            try:
                ok, raison = annoter_edits(d)
            except OSError:
                ok, raison = False, "ecriture impossible"
            return self._json({"ok": ok, "erreur": raison}, 200 if ok else 400)
        hote = est_hote(self)
        if not hote and _trop_de_votes(self):
            return self._json({"ok": False, "erreur": "trop de votes d'un coup : patiente un peu"}, 429)
        try:
            ok, raison = noter(d, hote)
        except OSError:
            ok, raison = False, "ecriture impossible"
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
                return self._json({"ok": True, "pseudo": compte["pseudo"], "donnees": compte.get("donnees") or {}},
                                  cookie=_cookie(self, valeur, 365 * 86400))
            compte, fichier, jeton = _session(self)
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
                if not compte or not est_machine_hote(self):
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
                with _verrou_comptes:
                    frais = _lire_ou(fichier, None)
                    if not frais:
                        return self._json({"ok": False, "erreur": "non connecte"}, 401)
                    frais["donnees"] = fusionner_donnees(frais.get("donnees"), d["donnees"])
                    frais["maj"] = int(time.time())
                    _ecrire(fichier, frais)
                return self._json({"ok": True})
        except OSError:
            return self._json({"ok": False, "erreur": "écriture impossible"}, 500)
        self.send_error(404)


    def send_head(self):
        if not self.autorise():

            self.send_error(404)
            return None
        self._garder = None
        rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        if rel == MANIFESTE:
            # L'index a pu disparaitre sous nos pieds: une autre fenetre de
            # partage qui s'arrete l'efface (les versions d'avant le faisaient).
            # Sans lui, la page de l'invite retombait sur l'accueil « choisis
            # ton dossier » jusqu'au prochain index, trois minutes plus tard.
            # On le refait sur-le-champ.
            if not os.path.isfile(os.path.join(RACINE, MANIFESTE)):
                try:
                    with _verrou_index:
                        if not os.path.isfile(os.path.join(RACINE, MANIFESTE)):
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
        elif rel.rsplit(".", 1)[-1].lower() in IMAGE_EXT and os.path.isfile(self.translate_path(self.path)):
            # videos/serie/scan/chapitre/1.jpg: une page de scan, sinon une affiche
            self._garder = CACHE_PAGE_SCAN if rel.count("/") >= 4 else CACHE_IMAGE


        # une affiche demandee en petit: la copie reduite, si elle vaut le coup
        morceaux = urllib.parse.urlsplit(self.path)
        mini = urllib.parse.parse_qs(morceaux.query).get("mini", [""])[0]
        if mini in ("400", "1280"):
            chemin = self.translate_path(self.path)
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

        m = re.match(r"bytes=(\d*)-(\d*)$", plage.strip())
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
        self.end_headers()
        return _Tranche(f, fin - debut + 1)


    def copyfile(self, source, outputfile):
        """Comme celle d'origine, en comptant ce qui part et qui regarde quoi:
        c'est ce que la ligne « en direct » de la console affiche."""
        qui = _qui(self)
        rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        video = rel.rsplit(".", 1)[-1].lower() in VIDEO_EXT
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
    la suivante attend qu'une se libere (une connexion muette tombe au bout
    de 30 s). Une rafale ne fait plus monter des milliers de fils."""
    daemon_threads = True
    allow_reuse_address = True
    CONNEXIONS_MAX = 128

    def __init__(self, *a, **k):
        self._places = threading.BoundedSemaphore(self.CONNEXIONS_MAX)
        super().__init__(*a, **k)

    def process_request(self, request, client_address):
        self._places.acquire()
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
        annonce("      " + couleur("↳ requête abandonnée : %s" % exc.__class__.__name__, "90"))


def port_libre(prefere=0, hote="127.0.0.1"):
    """Un port utilisable: celui qu'on prefere s'il est libre, sinon au hasard."""
    if prefere:
        s = socket.socket()
        try:
            s.bind((hote, prefere))
            s.close()
            return prefere
        except OSError:
            s.close()
    s = socket.socket()
    s.bind((hote, 0))
    p = s.getsockname()[1]
    s.close()
    return p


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
def trouver_cloudflared():
    """Cherche l'executable: PATH, dossier du projet, puis emplacements connus."""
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

    pistes = [os.path.join(RACINE, "outils", "cloudflared.exe"),
              os.path.join(RACINE, ".tools", "cloudflared.exe")]
    bureau = os.path.join(os.path.expanduser("~"), "Desktop")
    for racine in (bureau, os.path.expanduser("~")):
        if not os.path.isdir(racine):
            continue
        for dossier, sous, noms in os.walk(racine):
            if dossier.count(os.sep) - racine.count(os.sep) > 3:
                sous[:] = []
                continue
            sous[:] = [d for d in sous if not d.startswith("$")]
            if "cloudflared.exe" in noms:
                pistes.append(os.path.join(dossier, "cloudflared.exe"))
                if len(pistes) > 6:
                    break

    for p in pistes:
        if os.path.isfile(p):
            try:
                os.makedirs(os.path.dirname(memo), exist_ok=True)
                with open(memo, "w", encoding="utf-8") as f:
                    f.write(p)
            except OSError:
                pass
            return p
    return None


LIEN = re.compile(r"https://[-a-z0-9]+\.trycloudflare\.com")


def duree_lisible(s):
    """« 42 s », « 1 min 05 »."""
    s = int(s)
    return "%d s" % s if s < 60 else "%d min %02d" % (s // 60, s % 60)


# Ce que le serveur repond sur /__sonde: tire au hasard a chaque lancement,
# il prouve que l'adresse publique mene a CE partage, pas a une page d'erreur.
SONDE = secrets.token_hex(12)

# Ce que cloudflared dit quand Cloudflare refuse un nouveau lien: trop de
# demandes d'un coup (souvent apres plusieurs relances rapprochees).
CF_TROP = re.compile(r"429|Too Many Requests|failed to parse quick Tunnel ID|rate.?limit", re.I)
CF_ENREGISTRE = "Registered tunnel connection"
DOH = ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve")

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
            m = LIEN.search(texte)
            if m:
                evenement("lien", m.group(0))
            elif CF_ENREGISTRE in texte:
                evenement("enregistre", texte)
            elif CF_TROP.search(texte):
                evenement("trop", texte)
            elif " ERR " in texte:
                evenement("erreur", texte)
        evenement("fin", "")

    threading.Thread(target=lire, daemon=True).start()
    return proc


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


def _https(url, hote_sni=None, ip=None, delai=6, entetes=None):
    """GET en HTTPS; renvoie (code, corps) ou (None, None). Avec ip, on s'y
    connecte directement en annoncant hote_sni: le DNS de la machine n'est
    jamais interroge. La sonde ne transporte rien de secret: si un antivirus
    s'interpose avec son propre certificat (que Python refuse et que Windows
    accepte), on reessaie sans verifier — le jeton dit si l'on est arrive."""
    for verifier in (True, False):
        ctx = ssl.create_default_context() if verifier else ssl._create_unverified_context()
        try:
            if ip:
                hote = hote_sni
                chemin = url
                brut = socket.create_connection((ip, 443), timeout=delai)
                with ctx.wrap_socket(brut, server_hostname=hote) as c:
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
        code, corps = _https(serveur + "?name=%s&type=A" % hote, delai=5,
                             entetes={"Accept": "application/dns-json"})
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

    def __init__(self, exe, port, sur_pret):
        self.exe, self.port, self.sur_pret = exe, port, sur_pret
        self.proc, self.url, self.q = None, None, None
        self.liens = 0
        self.recu_a = 0                 # quand Cloudflare a donne l'adresse
        self._portes, self._hote = [], None

    def _evenement(self, genre, texte):
        self.q.put((genre, texte))

    def _un_essai(self, protocole=None):
        """Un lien neuf. Renvoie 'ok', 'trop', 'muet', 'ok_lent' ou 'en_attente'."""
        self.q = queue.Queue()
        self.url = None
        self.proc = ouvrir_tunnel(self.exe, self.port, self._evenement, protocole)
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
                self._annoncer(lent=(r == "ok_lent"))
                return True
            if r == "en_attente":
                self.liens += 1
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
        copie_annoncee(self.url, attente)
        qr_console(self.url, ["Scanne-moi avec ton téléphone", "(l'appareil photo suffit)", ""] +
                   (["il marchera dès que Cloudflare", "l'aura activé : la fenêtre le dira."] if attente
                    else ["et Netflox s'ouvre direct,", "de n'importe où."]))
        print()
        info("Qui le voit", "toute personne ayant ce lien, bibliothèque entière", JAUNE)
        info("Durée", "le lien meurt à la fermeture de cette fenêtre")
        info("Comptes", "http://127.0.0.1:%d/comptes.html" % self.port)
        if attente:
            pass
        elif lent:
            print()
            print("      " + couleur("! Cloudflare répond déjà sur ce lien, mais son nom n'est pas encore", JAUNE))
            print("      " + couleur("  arrivé partout : s'il ne s'ouvre pas chez un pote, qu'il réessaie", JAUNE))
            print("      " + couleur("  dans une minute.", JAUNE))
        elif not vu_de_ce_pc(self.url):
            print()
            print("      " + couleur("! Ta box ne connaît pas encore ce nom : sur ce PC, le lien peut", JAUNE))
            print("      " + couleur("  mettre une minute à s'ouvrir. Pour tes potes, il marche déjà.", JAUNE))
            print("      " + couleur("  Ici, utilise plutôt http://127.0.0.1:%d" % self.port, JAUNE))
        fin_d_ecran()
        self.sur_pret()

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
                    titre_fenetre("Netflox · en ligne · " + url.split("://", 1)[1].split(".", 1)[0])
                    annonce("   " + couleur("✓", VERT) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                            couleur("le lien marche maintenant", VERT) +
                            couleur(" · activé par Cloudflare au bout de %s, tu peux l'envoyer" % duree_lisible(time.time() - depuis), GRIS))
                    return
                if time.time() - depuis > self.GUET_MAX:
                    ATTENTE_LIEN["depuis"] = None
                    annonce("   " + couleur("!", JAUNE) + "  " + couleur("%-12s" % "Tunnel", "1") + " " +
                            couleur("toujours pas activé après %d min" % (self.GUET_MAX // 60), JAUNE) +
                            couleur(" · Cloudflare ne l'activera sans doute plus : relance le partage", GRIS))
                    return
                time.sleep(10)

        threading.Thread(target=guet, daemon=True).start()

    def vivant(self):
        return self.proc is not None and self.proc.poll() is None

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


def faite(nom, texte, ok=True):
    global _en_cours
    with _CONSOLE:
        _en_cours = None
        _ligne(couleur("✓", VERT) if ok else couleur("!", JAUNE), nom, texte)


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
                if len(morceaux) >= 3 and morceaux[0] in DOSSIERS_MEDIA and morceaux[2] not in ("edits", "edit"):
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
    """« mushoku-tensei-1080p-vostfr-multisub » -> « Mushoku Tensei »."""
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
    print()

    rafraichir_notes()

    etape("Index", "liste les fichiers…")
    debut = time.time()
    chemin, nb = construire_index()
    if chemin is None:
        faite("Index", couleur("aucun dossier videos/ trouvé", ROUGE), ok=False)
        return 1
    faite("Index", "%s fichiers" % milliers(nb) + couleur(" · " + secondes(time.time() - debut), GRIS))
    threading.Thread(target=reindexer_en_continu, daemon=True).start()
    etape("Sauvegarde", "copie des fiches et des comptes…")
    sauves = sauvegarder_au_lancement()
    faite("Sauvegarde", "%d fiches et comptes" % sauves + couleur(" → %s/" % SAUVEGARDES, GRIS))

    if mode == "local":
        return partage_local()
    return partage_internet()


def fin_d_ecran():
    print()
    print("   " + couleur("─" * _LARGEUR, GRIS))
    print("   " + couleur("Ctrl+C", "1") + couleur(" ou la croix pour arrêter le partage", GRIS))
    if not _VIVANTE:
        print("   " + couleur("●", VERT) + " Partage en cours")
    else:
        print()
        ligne_direct()


def partage_local():
    """On ecoute sur toute la maison: le lien marche sur le telephone et la
    television, mais il s'arrete a la box."""
    port = port_libre(8000, "0.0.0.0")
    serveur = Serveur(("0.0.0.0", port), Handler)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    url = "http://%s:%d" % (adresse_locale(), port)
    faite("Serveur", "prêt sur ton réseau " + couleur("(box uniquement)", GRIS))
    titre_fenetre("Netflox · en ligne sur ta box")
    encadre(url, CYAN)
    if port != 8000:
        # le lien habituel ne marchera pas: autant le savoir avant les invites
        print("      " + couleur("! Le port 8000 est pris par un autre logiciel : ce lien n'est pas celui d'habitude.", JAUNE))
    copie_annoncee(url)
    qr_console(url, ["Scanne-moi avec ton téléphone", "(appareil photo, sur la même box)", "", "et Netflox s'ouvre direct."])
    print()
    info("Où l'ouvrir", "téléphone, télé, PC… sur la même box")
    info("Sur ce PC", "http://127.0.0.1:%d" % port)
    info("Comptes", "http://127.0.0.1:%d/comptes.html" % port)
    print()
    print("      " + couleur("! Si Windows demande d'autoriser Python, accepte (réseau privé).", JAUNE))
    fin_d_ecran()
    attendre(serveur, None)
    return 0


def partage_internet():
    """Un tunnel Cloudflare donne une adresse publique le temps de la fenetre."""
    port = port_libre(hote="127.0.0.1")
    serveur = Serveur(("127.0.0.1", port), Handler)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    faite("Serveur", "http://127.0.0.1:%d" % port + couleur(" · sur ce PC", GRIS))

    exe = trouver_cloudflared()
    if not exe:
        faite("Tunnel", couleur("cloudflared introuvable", ROUGE), ok=False)
        detail("pose cloudflared.exe dans outils/, ou installe-le :")
        detail("winget install --id Cloudflare.cloudflared", CYAN)
        detail("en attendant, ce partage ne s'ouvre que sur ce PC ; pour les écrans")
        detail("de la maison, relance et choisis le mode « maison ».")
        print()
        info("Sur ce PC", "http://127.0.0.1:%d" % port)
        info("Comptes", "http://127.0.0.1:%d/comptes.html" % port)
        fin_d_ecran()
        attendre(serveur, None)
        return 0

    tunnel = Tunnel(exe, port, lambda: None)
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
        fin_d_ecran()
        attendre(serveur, None)
        return 0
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


def attendre(serveur, tunnel):
    """Jusqu'a Ctrl+C (ou la fermeture de la fenetre). Si le tunnel tombe
    (coupure, mise en veille), on en rouvre un: le serveur, lui, n'a pas bouge,
    et le nouveau lien s'affiche et se copie comme le premier. On abandonne
    apres 5 echecs d'affilee."""
    _a_la_fermeture(lambda: _nettoyer(serveur, tunnel))
    essais, stable_depuis = 0, time.time()
    try:
        while True:
            if tunnel is not None and not tunnel.vivant():
                if essais >= 5:
                    _afficher("\r\033[K")
                    faite("Tunnel", couleur("fermé", ROUGE), ok=False)
                    break
                if time.time() - stable_depuis > 600:
                    essais = 0                       # il avait tenu: on repart de zero
                essais += 1
                attente = min(60, 5 * 2 ** (essais - 1))
                _afficher("\r\033[K")
                faite("Tunnel", couleur("coupé · nouvel essai dans %d s (%d/5)" % (attente, essais), JAUNE), ok=False)
                time.sleep(attente)
                if not tunnel.ouvrir():
                    break
                stable_depuis = time.time()
                continue
            ligne_direct()
            time.sleep(0.5)
    except KeyboardInterrupt:
        _afficher("\r\033[K")

    etape("Arrêt", "fermeture…")
    _nettoyer(serveur, tunnel)
    faite("Arrêt", couleur("partage arrêté", GRIS))
    titre_fenetre("Netflox · arrêté")


# ------------------------------------------------------------ la fermeture --
_deja_nettoye = threading.Event()
_gardien = []                                   # garde la fonction de rappel en vie
_a_faire = []                                   # ce qu'elle fait: change si le tunnel change


def _fin_de_partage():
    """L'index n'est plus efface a la fermeture. On le faisait (« un index
    perime vaut moins que pas d'index »), mais une autre fenetre de partage
    encore ouverte s'en sert: ses invites tombaient sur l'accueil « choisis
    ton dossier », comme si la bibliotheque avait disparu. Il est refait a
    chaque lancement de toute facon, et le serveur le refait s'il manque."""
    if _deja_nettoye.is_set():
        return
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


if __name__ == "__main__":
    sys.exit(main())
