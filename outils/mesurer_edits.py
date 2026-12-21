# -*- coding: utf-8 -*-
"""Mesure le niveau sonore des edits, tout seul, et le range dans les fiches.

D'un edit a l'autre, le son saute de 30 dB: le plus fort tape a -2 LUFS, le
plus faible a -32. Le fil des edits baisse chacun pour qu'ils sortent tous au
meme niveau, -20 LUFS. La table ED_GAINS (js/13-fil-edits.js) faisait ca a la
main, et prenait du retard: 223 edits sur 403 n'y etaient pas, et chaque
conversion obligeait a modifier le code.

Ce script mesure chaque edit qui ne l'a pas encore ete (ou dont le fichier a
change: taille ou date), avec le filtre ebur128 de ffmpeg, et ecrit dans le
bibliotheque.json de la serie:

    "gains_edits": {
      "edits/x.mov": {"g": 0.42, "i": -12.5, "taille": 8123456, "date": 1785332900}
    }

    g      le volume a poser sur la balise (0,1 a 1): 10 ^ ((-20 - I) / 20)
    i      le niveau mesure, en LUFS (null: pas de piste son)
    d      la duree, en secondes
    e      l'empreinte de l'image: cinq images (a 10, 30, 50, 70 et 90 % de
           la duree) reduites a 9 x 8 en gris, chacune resumee en 64 bits (ce
           qui eclaircit ou assombrit d'un pixel au suivant), en hexadecimal
    taille, date   ce qui dit si le fichier a change depuis

Deux edits de la meme serie dont les durees different de moins de 1,5 s et
dont les images ne different en moyenne que de 10 bits sur 64 sont le meme
edit (une copie, ou le meme reencode dans une autre taille). Leurs groupes vont
dans « doublons_edits »: [["edits/a.mp4", "edits/a (1).mov"], ...]. L'ecran
Annoter les montre (Voir › Doublons); rien n'est jamais supprime.

Un edit deja plus faible que -20 LUFS vaut 1 — il est quand meme ecrit, pour
distinguer « mesure, assez faible » de « jamais mesure ». La page lit ce champ
comme spoil_edits; le partage le met dans l'index. Ce qui n'est jamais touche:
tout le reste de la fiche, relu et reecrit tel quel sous le verrou du partage.

    python outils/mesurer_edits.py            mesure ce qui manque
    python outils/mesurer_edits.py --tout     remesure tout
    python outils/mesurer_edits.py --serie dossier-de-la-serie
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCOMPAGNEMENT = "bibliotheque.json"
DOSSIERS_MEDIA = ("videos", "video")
DOSSIERS_EDITS = {"edits", "edit", "amv", "amvs"}
VIDEO_EXT = {"mp4", "m4v", "webm", "mov", "mkv", "ts", "m2ts", "avi", "flv", "ogv"}
CIBLE = -20.0                 # LUFS: le niveau de sortie de tous les edits
GAIN_MIN, GAIN_MAX = 0.1, 1.0

# Le partage (partager.py) ecrit aussi dans les fiches pendant qu'il tourne:
# il passe ici son verrou, pris le temps de relire la fiche et de la reecrire.
VERROU_FICHES = None

_FFMPEG = shutil.which("ffmpeg")
_LUFS = re.compile(r"^\s*I:\s*(-?[\d.]+|-inf)\s*LUFS", re.M)
_DUREE = re.compile(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)")
EMPREINTE_POSITIONS = (0.1, 0.3, 0.5, 0.7, 0.9)
DOUBLON_DUREE = 1.5           # secondes d'ecart au plus
DOUBLON_BITS = 10             # bits differents en moyenne par image, sur 64


def dossier_videos():
    for nom in DOSSIERS_MEDIA:
        chemin = os.path.join(RACINE, nom)
        if os.path.isdir(chemin):
            return chemin
    return None


def edits_de(dossier_serie):
    """Les edits d'une serie: chemins courts (« edits/x.mov ») -> chemin complet."""
    out = {}
    try:
        noms = os.listdir(dossier_serie)
    except OSError:
        return out
    for d in noms:
        if d.lower() not in DOSSIERS_EDITS:
            continue
        racine = os.path.join(dossier_serie, d)
        for base, dirs, fichiers in os.walk(racine):
            for f in fichiers:
                ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
                if ext in VIDEO_EXT:
                    complet = os.path.join(base, f)
                    out[os.path.relpath(complet, dossier_serie).replace(os.sep, "/")] = complet
    return out


def duree_de(texte):
    """La duree que ffmpeg annonce (« Duration: 00:01:23.45 »), en secondes."""
    m = _DUREE.search(texte or "")
    return round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 2) if m else None


def mesurer(chemin, avec_duree=False):
    """Le niveau integre d'un fichier, en LUFS. None: pas de son (ou -inf).
    avec_duree: rend (niveau, duree). Leve RuntimeError si ffmpeg ne sait
    pas le lire."""
    r = subprocess.run([_FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", chemin,
                        "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if avec_duree:
        return _niveau(r), duree_de(r.stderr)
    return _niveau(r)


def duree_rapide(chemin):
    """La duree sans rien decoder: ffmpeg ouvre le fichier, l'annonce et s'arrete."""
    r = subprocess.run([_FFMPEG, "-hide_banner", "-nostdin", "-i", chemin],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return duree_de(r.stderr)


def _niveau(r):
    trouves = _LUFS.findall(r.stderr or "")
    if not trouves:
        if "does not contain any stream" in (r.stderr or "") or "matches no streams" in (r.stderr or ""):
            return None
        if r.returncode:
            raise RuntimeError((r.stderr or "").strip().splitlines()[-1:] or "ffmpeg")
        return None
    v = trouves[-1]                              # le resume, a la fin
    return None if v == "-inf" else float(v)


def _image_9x8(chemin, t):
    """Une image du fichier a t secondes, en 9 x 8 niveaux de gris (72 octets)."""
    r = subprocess.run([_FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", "%.2f" % t, "-i", chemin,
                        "-frames:v", "1", "-an", "-vf", "scale=9:8:flags=area,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout if len(r.stdout or b"") == 72 else None


def hachage(pixels):
    """64 bits: pour chaque ligne, chaque pixel plus clair que son voisin de droite."""
    v = 0
    for y in range(8):
        for x in range(8):
            v = (v << 1) | (1 if pixels[y * 9 + x] > pixels[y * 9 + x + 1] else 0)
    return v


def empreinte(chemin, duree):
    """Les cinq hachages, en une chaine hexadecimale. None si une image manque."""
    if not duree or duree <= 0:
        return None
    morceaux = []
    for p in EMPREINTE_POSITIONS:
        img = _image_9x8(chemin, duree * p)
        if img is None:
            return None
        morceaux.append("%016x" % hachage(img))
    return "".join(morceaux)


def distance(e1, e2):
    """Les bits differents en moyenne par image entre deux empreintes."""
    if not e1 or not e2 or len(e1) != len(e2) or len(e1) % 16:
        return 64
    n = len(e1) // 16
    return sum(bin(int(e1[i * 16:(i + 1) * 16], 16) ^ int(e2[i * 16:(i + 1) * 16], 16)).count("1") for i in range(n)) / n


def doublons(gains):
    """Les groupes d'edits qui sont le meme (union des paires proches)."""
    noms = sorted(k for k, m in gains.items() if isinstance(m, dict) and m.get("e") and m.get("d"))
    parent = {k: k for k in noms}

    def chef(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for i, a in enumerate(noms):
        for b in noms[i + 1:]:
            if abs(gains[a]["d"] - gains[b]["d"]) <= DOUBLON_DUREE and distance(gains[a]["e"], gains[b]["e"]) <= DOUBLON_BITS:
                parent[chef(b)] = chef(a)
    groupes = {}
    for k in noms:
        groupes.setdefault(chef(k), []).append(k)
    return sorted(g for g in groupes.values() if len(g) > 1)


def gain(lufs):
    if lufs is None:
        return 1.0
    return round(max(GAIN_MIN, min(GAIN_MAX, 10 ** ((CIBLE - lufs) / 20))), 3)


def lire_json(chemin):
    try:
        with io.open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except Exception:
        return None                              # illisible: on n'y touche pas


def ecrire_gains(chemin, serie, gains, groupes=None):
    """Pose gains_edits (et doublons_edits) dans la fiche relue a l'instant,
    sous le verrou du partage. Une fiche illisible n'est pas remplacee."""
    with (VERROU_FICHES or contextlib.nullcontext()):
        frais = lire_json(chemin)
        if frais is None or not isinstance(frais, dict):
            return False
        if not frais:
            frais = {"version": 1, "serie": serie}
        if gains:
            frais["gains_edits"] = gains
        else:
            frais.pop("gains_edits", None)
        if groupes:
            frais["doublons_edits"] = groupes
        else:
            frais.pop("doublons_edits", None)
        tmp = chemin + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(frais, ensure_ascii=False, indent=2))
        for essai in range(5):                   # un invite peut etre en train de la lire
            try:
                os.replace(tmp, chemin)
                return True
            except PermissionError:
                time.sleep(0.4)
        return False


def maj(tout=False, seule=None, log=print):
    """Mesure ce qui manque. Renvoie (mesures, deja, echecs) ou None sans ffmpeg."""
    if not _FFMPEG:
        log("ffmpeg introuvable : rien n'est mesure")
        return None
    base = dossier_videos()
    if not base:
        log("aucun dossier videos/")
        return None
    mesures = deja = echecs = 0
    for serie in sorted(os.listdir(base)):
        dossier = os.path.join(base, serie)
        if not os.path.isdir(dossier) or (seule and serie != seule):
            continue
        edits = edits_de(dossier)
        fiche_chemin = os.path.join(dossier, ACCOMPAGNEMENT)
        fiche = lire_json(fiche_chemin)
        if fiche is None:
            log("%s : fiche illisible, laissee telle quelle" % serie)
            continue
        if not edits and not (isinstance(fiche, dict) and fiche.get("gains_edits")):
            continue
        avant = fiche.get("gains_edits") if isinstance(fiche.get("gains_edits"), dict) else {}
        gains = {}
        for court, complet in sorted(edits.items()):
            try:
                st = os.stat(complet)
            except OSError:
                continue
            taille, date = st.st_size, int(st.st_mtime)
            m = avant.get(court)
            if not tout and isinstance(m, dict) and m.get("taille") == taille and m.get("date") == date \
                    and isinstance(m.get("g"), (int, float)):
                # mesure avant l'empreinte: seule elle est a faire (le son ne change pas)
                if not m.get("e") and not m.get("sans_empreinte"):
                    m = dict(m)
                    try:
                        m["d"] = m.get("d") or duree_rapide(complet)
                        e = empreinte(complet, m["d"])
                    except Exception:
                        e = None
                    if e:
                        m["e"] = e
                    else:
                        m["sans_empreinte"] = True        # pas d'image lisible: on ne reessaie pas a chaque lancement
                gains[court] = m
                deja += 1
                continue
            try:
                lufs, duree = mesurer(complet, avec_duree=True)
            except Exception as e:
                echecs += 1
                log("%s/%s : illisible (%s)" % (serie, court, e))
                continue
            gains[court] = {"g": gain(lufs), "i": None if lufs is None else round(lufs, 1),
                            "taille": taille, "date": date}
            if duree:
                gains[court]["d"] = duree
                try:
                    e = empreinte(complet, duree)
                except Exception:
                    e = None
                if e:
                    gains[court]["e"] = e
                else:
                    gains[court]["sans_empreinte"] = True
            mesures += 1
            log("%s/%s : %s" % (serie, court, "pas de son" if lufs is None else "%.1f LUFS -> %.3f" % (lufs, gain(lufs))))
        # un edit retire du disque emporte sa mesure
        groupes = doublons(gains)
        if gains != avant or groupes != (fiche.get("doublons_edits") or []):
            if not ecrire_gains(fiche_chemin, serie, gains, groupes):
                log("%s : fiche non ecrite" % serie)
            elif groupes and groupes != (fiche.get("doublons_edits") or []):
                log("%s : %d groupe(s) d'edits en double" % (serie, len(groupes)))
    return mesures, deja, echecs


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    args = sys.argv[1:]
    seule = args[args.index("--serie") + 1] if "--serie" in args and args.index("--serie") + 1 < len(args) else None
    res = maj(tout="--tout" in args, seule=seule)
    if res:
        print("%d mesure(s), %d deja faite(s), %d illisible(s)" % res)
