"""Sauvegarde des donnees de Netflox, quand on veut, ou par une tache planifiee.

    python outils/sauvegarder.py
        une copie dans sauvegardes-auto/, comme au lancement du partage:
        fiches des series (bibliotheque.json: progression, notes, categories,
        annotations des edits), notes des invites, comptes.

    python outils/sauvegarder.py --vers "E:\\Sauvegardes\\Netflox"
        la meme, puis recopiee hors de ce disque, dans <dest>/sauvegardes/.
        Les 60 dernieres y sont gardees, comme sur place.

    python outils/sauvegarder.py --vers "E:\\Sauvegardes\\Netflox" --edits
        en plus, les edits (videos/*/edits/ et EDITS/): ce sont les seules
        videos qui n'existent nulle part ailleurs. ~3 Go la premiere fois,
        puis seulement ce qui est nouveau ou a change (taille ou date). Rien
        n'est jamais efface a destination: un edit retire ici y reste.

sauvegardes-auto/ est sur le meme disque que les videos: une panne de ce
disque emporte les deux. C'est --vers qui protege vraiment. Pour le faire
chaque jour, une tache planifiee Windows (Planificateur de taches) qui lance:
    py F:\\SERIES\\outils\\sauvegarder.py --vers "E:\\Sauvegardes\\Netflox" --edits
Rien n'est lu dans les videos elles-memes, hors dossiers d'edits.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import partager  # noqa: E402  (meme regles que le partage: memes fichiers, meme rotation)

RACINE = partager.RACINE


def meme_disque(a, b):
    return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def recopier(src, dst):
    """Copie si absent ou different (taille, date). Rend True si copie."""
    try:
        s = os.stat(src)
        d = os.stat(dst)
        if d.st_size == s.st_size and int(d.st_mtime) >= int(s.st_mtime):
            return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".copie"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    return True


def dossiers_edits():
    """(source, nom sous la destination) de chaque dossier d'edits."""
    base = partager._base_media()
    if base:
        for serie in sorted(os.listdir(base)):
            d = os.path.join(base, serie)
            if not os.path.isdir(d):
                continue
            for sous in os.listdir(d):
                if sous.lower() in ("edits", "edit", "amv", "amvs") and os.path.isdir(os.path.join(d, sous)):
                    yield os.path.join(d, sous), os.path.join("videos", serie, sous)
    racine_edits = os.path.join(RACINE, "EDITS")
    if os.path.isdir(racine_edits):
        yield racine_edits, "EDITS"


def main():
    ap = argparse.ArgumentParser(description="Sauvegarde des donnees de Netflox.")
    ap.add_argument("--vers", help="dossier de destination, sur un autre disque (cle, disque externe, dossier synchronise)")
    ap.add_argument("--edits", action="store_true", help="copier aussi les edits (videos/*/edits, EDITS/)")
    a = ap.parse_args()

    sur_place = os.path.join(RACINE, partager.SAUVEGARDES)
    avant = set(os.listdir(sur_place)) if os.path.isdir(sur_place) else set()
    n = partager.sauvegarder_au_lancement()
    neuves = sorted(set(os.listdir(sur_place)) - avant) if os.path.isdir(sur_place) else []
    print("Sur place : %d fichier(s) dans %s" % (n, os.path.join(partager.SAUVEGARDES, neuves[-1]) if neuves else partager.SAUVEGARDES))

    if not a.vers:
        if a.edits:
            print("--edits demande --vers : les edits ne se copient pas sur le meme disque.")
            return 2
        return 0
    dest = os.path.abspath(a.vers)
    if meme_disque(dest, RACINE):
        print("! %s est sur le meme disque que Netflox : une panne emporterait les deux. Choisis un autre disque." % dest)
        return 2
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError as e:
        print("Destination inaccessible (%s) : %s" % (dest, e))
        return 1

    # la sauvegarde du jour, telle quelle, et la meme rotation qu'ici
    copies = os.path.join(dest, "sauvegardes")
    for nom in neuves:
        shutil.copytree(os.path.join(sur_place, nom), os.path.join(copies, nom), dirs_exist_ok=True)
    gardees = sorted(d for d in os.listdir(copies) if os.path.isdir(os.path.join(copies, d))) if os.path.isdir(copies) else []
    for vieille in gardees[:-partager.SAUVEGARDES_GARDEES]:
        shutil.rmtree(os.path.join(copies, vieille), ignore_errors=True)
    print("Hors disque : %s" % (os.path.join(copies, neuves[-1]) if neuves else copies))

    if a.edits:
        nouveaux = vus = 0
        for src, sous in dossiers_edits():
            for dossier, _, noms in os.walk(src):
                for nom in noms:
                    f = os.path.join(dossier, nom)
                    rel = os.path.relpath(f, src)
                    vus += 1
                    try:
                        if recopier(f, os.path.join(dest, "edits", sous, rel)):
                            nouveaux += 1
                    except OSError as e:
                        print("  ! %s : %s" % (f, e))
        print("Edits : %d fichier(s), dont %d copie(s) ce coup-ci" % (vus, nouveaux))
    return 0


if __name__ == "__main__":
    sys.exit(main())
