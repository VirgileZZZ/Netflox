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

    ... --lectures   en plus, les scans, romans et documents (images, pdf,
                     epub, cbz...) de videos/: ~46 Go la premiere fois, puis
                     ce qui a change seulement.
    ... --pistes     en plus, les sous-titres (.vtt, .srt, .ass) et les pistes audio
                     (.m4a...) tires de sources qu'on n'a plus.

    python outils/sauvegarder.py --lister
        les sauvegardes sur place: date, nombre de fichiers, complete ou non,
        et la derniere copie hors disque.

    python outils/sauvegarder.py --restaurer "sauvegardes-auto\\2026-12-18_10-00-00-000" --essai
        montre ce qu'une sauvegarde remettrait (fiches et comptes): ce qui
        manque, ce qui differe, les series qui n'existent plus sous ce nom.
        Sans --essai, le fait — apres une sauvegarde de l'etat actuel, pour
        pouvoir revenir en arriere.

Le code de sortie dit si tout s'est bien passe (0), sinon 1: dans une tache
planifiee, un echec se voit. Le detail est dans sauvegarde.log, a cote de la
sauvegarde. Chaque copie hors disque est relue et comparee a son empreinte
(contenu.json); une copie reussie est notee dans
sauvegardes-auto/derniere-hors-disque.json, que le partage affiche au lancement.

sauvegardes-auto/ est sur le meme disque que les videos: une panne de ce
disque emporte les deux. C'est --vers qui protege vraiment. Pour le faire
chaque jour, une tache planifiee Windows (Planificateur de taches) qui lance:
    py F:\\SERIES\\outils\\sauvegarder.py --vers "E:\\Sauvegardes\\Netflox" --edits
Rien n'est lu dans les videos elles-memes, hors dossiers d'edits.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import partager  # noqa: E402  (meme regles que le partage: memes fichiers, meme rotation)

RACINE = partager.RACINE


def numero_de_volume(chemin):
    """Le numero de serie du volume (Windows), ou None. Un « subst G: F:\\... »
    passait pour un autre disque: une copie « hors disque » sur le meme."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        racine = ctypes.create_unicode_buffer(300)
        if not k32.GetVolumePathNameW(os.path.abspath(chemin), racine, 300):
            return None
        reel = ctypes.create_unicode_buffer(300)
        # une lettre posee par subst renvoie au vrai dossier: on suit
        lettre = racine.value[:2]
        if k32.QueryDosDeviceW(lettre, reel, 300) and reel.value.startswith("\\??\\"):
            return numero_de_volume(reel.value[4:])
        serie = ctypes.c_uint32()
        if k32.GetVolumeInformationW(racine.value, None, 0, ctypes.byref(serie), None, None, None, 0):
            return serie.value
    except Exception:
        pass
    return None


def meme_disque(a, b):
    va, vb = numero_de_volume(a), numero_de_volume(b)
    if va is not None and vb is not None:
        return va == vb
    return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def empreinte(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def verifier_copie(dossier):
    """Relit une sauvegarde et compare chaque fichier a son empreinte
    (contenu.json). Rend la liste des ecarts (vide: intacte)."""
    try:
        with open(os.path.join(dossier, partager.CONTENU), encoding="utf-8") as f:
            attendus = json.load(f)["fichiers"]
    except (OSError, ValueError, KeyError):
        return ["contenu.json absent ou illisible"]
    ecarts = []
    for rel, (taille, h) in attendus.items():
        f = os.path.join(dossier, *rel.split("/"))
        try:
            if os.path.getsize(f) != taille or empreinte(f) != h:
                ecarts.append("differe : %s" % rel)
        except OSError:
            ecarts.append("absent : %s" % rel)
    if not os.path.isfile(os.path.join(dossier, partager.COMPLET)):
        ecarts.append("marque « complet » absente")
    return ecarts


def recopier(src, dst):
    """Copie si absent ou different (taille, date). Rend True si copie."""
    try:
        s = os.stat(src)
        d = os.stat(dst)
        # 2 s de tolerance (FAT32 arrondit), et une heure pile d'ecart (exFAT
        # en heure locale au changement d'heure) n'est pas une modification
        ecart = s.st_mtime - d.st_mtime
        if d.st_size == s.st_size and (ecart <= 2 or abs(ecart - 3600) <= 2):
            return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".copie"
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return True


LECTURES = partager.IMAGE_EXT | partager.DOC_EXT
PISTES = partager.SUB_EXT | partager.AUD_EXT


def fichiers_media(exts):
    """(source, chemin sous videos/) de chaque fichier de videos/ dont
    l'extension est dans `exts` (les edits ont leur option)."""
    base = partager._base_media()
    if not base:
        return
    for dossier, sous, noms in os.walk(base):
        sous[:] = [s for s in sous if s.lower() not in partager.HORS_EPISODES]
        for nom in noms:
            if nom.rsplit(".", 1)[-1].lower() in exts:
                f = os.path.join(dossier, nom)
                yield f, os.path.join("videos", os.path.relpath(f, base))


def copier_increment(fichiers, dest, titre):
    """Copie ce qui est nouveau ou a change. Rend le nombre d'echecs."""
    nouveaux = vus = rates = 0
    for f, rel in fichiers:
        vus += 1
        try:
            if recopier(f, os.path.join(dest, rel)):
                nouveaux += 1
        except OSError as e:
            rates += 1
            print("  ! %s : %s" % (f, e))
    print("%s : %d fichier(s), dont %d copie(s) ce coup-ci%s" % (titre, vus, nouveaux, ", %d echec(s)" % rates if rates else ""))
    return rates


def restaurer(dossier, essai):
    """Remet les fiches et les comptes d'une sauvegarde. Rend un code de sortie."""
    dossier = os.path.abspath(dossier)
    if not os.path.isdir(dossier):
        print("Sauvegarde introuvable : %s" % dossier)
        return 1
    base = partager._base_media()
    plan, absentes = [], []
    for sous in ("videos", "comptes"):
        racine_s = os.path.join(dossier, sous)
        if not os.path.isdir(racine_s):
            continue
        for d, _, noms in os.walk(racine_s):
            for nom in noms:
                if not nom.endswith(".json"):
                    continue
                src = os.path.join(d, nom)
                rel = os.path.relpath(src, racine_s)
                if sous == "videos":
                    serie = rel.split(os.sep)[0]
                    if not base or not os.path.isdir(os.path.join(base, serie)):
                        absentes.append(serie)
                        continue
                    cible = os.path.join(base, rel)
                else:
                    cible = os.path.join(partager._dossier_comptes(), rel)
                try:
                    with open(src, encoding="utf-8") as f:
                        json.load(f)
                except (OSError, ValueError):
                    print("  ! illisible dans la sauvegarde, laisse de cote : %s" % rel)
                    continue
                if not os.path.exists(cible):
                    plan.append(("manque", src, cible))
                elif open(src, "rb").read() != open(cible, "rb").read():
                    plan.append(("differe", src, cible))
    for genre, src, cible in plan:
        print("  %-8s %s" % (genre, os.path.relpath(cible, RACINE)))
    for serie in sorted(set(absentes)):
        print("  ?        videos/%s n'existe plus sous ce nom (renommee ?) : sa fiche est dans %s"
              % (serie, os.path.join(dossier, "videos", serie)))
    if not plan:
        print("Rien a remettre : les fiches et les comptes sont deja ceux de cette sauvegarde.")
        return 0
    if essai:
        print("Essai : rien n'a ete touche. Relance sans --essai pour remettre ces %d fichier(s)." % len(plan))
        return 0
    n = partager.sauvegarder_au_lancement()
    print("Etat actuel sauvegarde d'abord (%d fichiers) : %s" % (n, partager.DERNIERE_SAUVEGARDE["dossier"]))
    rates = 0
    for _, src, cible in plan:
        try:
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            tmp = cible + ".restaure"
            shutil.copy2(src, tmp)
            os.replace(tmp, cible)
        except OSError as e:
            rates += 1
            print("  ! %s : %s" % (cible, e))
    print("%d fichier(s) remis%s." % (len(plan) - rates, ", %d echec(s)" % rates if rates else ""))
    return 1 if rates else 0


def lister():
    sur_place = os.path.join(RACINE, partager.SAUVEGARDES)
    noms = sorted((d for d in os.listdir(sur_place) if os.path.isdir(os.path.join(sur_place, d))), reverse=True) \
        if os.path.isdir(sur_place) else []
    for nom in noms:
        d = os.path.join(sur_place, nom)
        contenu = partager._contenu(d)
        complete = os.path.isfile(os.path.join(d, partager.COMPLET))
        n = len(contenu) if contenu is not None else sum(len(f) for _, _, f in os.walk(d))
        soucis = " · soucis (sauvegarde.log)" if os.path.isfile(os.path.join(d, "sauvegarde.log")) else ""
        print("  %s  %4d fichier(s)  %s%s" % (nom, n, "complete" if complete else "sans marque complete", soucis))
    if not noms:
        print("Aucune sauvegarde dans %s" % sur_place)
    jours, dest = partager.etat_hors_disque()
    print("Hors disque : %s" % ("jamais" if jours is None else "il y a %.0f jour(s), vers %s" % (jours, dest)))
    return 0


def noter_hors_disque(dest, ok, detail):
    """La derniere copie hors disque (reussie ou non), pour le partage."""
    f = os.path.join(RACINE, partager.SAUVEGARDES, partager.HORS_DISQUE)
    try:
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    d.update(essai=time.time(), destination=dest, resultat="ok" if ok else "echec", detail=detail[:20])
    if ok:
        d["reussie"] = time.time()
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        tmp = f + ".%d.tmp" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, f)
    except OSError:
        pass


def petits_fichiers():
    """06.43: ce qu'aucune copie ne prenait: les series reconnues par les
    notes IMDb (dont celles identifiees a la main) et les reglages de l'app."""
    yield os.path.join(RACINE, "outils", "cache-imdb", "series.json"), os.path.join("divers", "series.json")
    appdata = os.environ.get("APPDATA")
    if appdata:
        yield os.path.join(appdata, "Netflox", "netflox.json"), os.path.join("divers", "app-netflox.json")


def dossiers_edits():
    """(source, nom sous la destination) de chaque dossier d'edits."""
    base = partager._base_media()
    if base:
        for serie in sorted(os.listdir(base)):
            d = os.path.join(base, serie)
            if not os.path.isdir(d):
                continue
            for sous in os.listdir(d):
                if sous.lower() in partager.HORS_EPISODES and os.path.isdir(os.path.join(d, sous)):
                    yield os.path.join(d, sous), os.path.join("videos", serie, sous)
    racine_edits = os.path.join(RACINE, "EDITS")
    if os.path.isdir(racine_edits):
        yield racine_edits, "EDITS"


def main():
    ap = argparse.ArgumentParser(description="Sauvegarde des donnees de Netflox.")
    ap.add_argument("--vers", help="dossier de destination, sur un autre disque (cle, disque externe, dossier synchronise)")
    ap.add_argument("--edits", action="store_true", help="copier aussi les edits (videos/*/edits, EDITS/)")
    ap.add_argument("--lectures", action="store_true", help="copier aussi les scans, romans et documents")
    ap.add_argument("--pistes", action="store_true", help="copier aussi les sous-titres et pistes audio")
    ap.add_argument("--restaurer", metavar="DOSSIER", help="remettre les fiches et comptes d'une sauvegarde")
    ap.add_argument("--essai", action="store_true", help="avec --restaurer: montrer sans rien toucher")
    ap.add_argument("--lister", action="store_true", help="lister les sauvegardes et la derniere copie hors disque")
    a = ap.parse_args()
    # 06.17: un nom avec emoji ne fait plus planter une sortie envoyee dans un fichier
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if a.lister:
        return lister()
    if a.restaurer:
        return restaurer(a.restaurer, a.essai)

    sur_place = os.path.join(RACINE, partager.SAUVEGARDES)
    avant = set(os.listdir(sur_place)) if os.path.isdir(sur_place) else set()
    n = partager.sauvegarder_au_lancement()
    neuves = sorted(set(os.listdir(sur_place)) - avant) if os.path.isdir(sur_place) else []
    if not neuves and partager.DERNIERE_SAUVEGARDE["dossier"] and os.path.isdir(partager.DERNIERE_SAUVEGARDE["dossier"]):
        # rien n'avait change: la precedente sert (elle doit aussi etre hors disque)
        neuves = [os.path.basename(partager.DERNIERE_SAUVEGARDE["dossier"])]
    print("Sur place : %d fichier(s) dans %s" % (n, os.path.join(partager.SAUVEGARDES, neuves[-1]) if neuves else partager.SAUVEGARDES))
    soucis = partager.DERNIERE_SAUVEGARDE["erreurs"] + partager.DERNIERE_SAUVEGARDE["illisibles"]
    for s in soucis:
        print("  ! %s" % s)
    code = 1 if soucis else 0

    if not a.vers:
        if a.edits or a.lectures or a.pistes:
            print("--edits, --lectures et --pistes demandent --vers : rien ne se copie sur le meme disque.")
            return 2
        return code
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
    ecarts = []
    try:
        for nom in neuves:
            shutil.copytree(os.path.join(sur_place, nom), os.path.join(copies, nom), dirs_exist_ok=True)
            # relue: une cle qui ment ou un disque qui lache se voit maintenant
            ecarts += verifier_copie(os.path.join(copies, nom))
        gardees = [d for d in os.listdir(copies) if os.path.isdir(os.path.join(copies, d))] if os.path.isdir(copies) else []
        garde = partager.a_garder(gardees)
        for vieille in gardees:
            if vieille not in garde:
                shutil.rmtree(os.path.join(copies, vieille), ignore_errors=True)
        print("Hors disque : %s" % (os.path.join(copies, neuves[-1]) if neuves else copies))
        for e in ecarts:
            print("  ! copie hors disque %s" % e)
        if ecarts:
            code = 1
    except OSError as e:
        print("! Copie hors disque ratee : %s" % e)
        ecarts.append(str(e))
        code = 1
    for src, rel in petits_fichiers():
        if os.path.isfile(src):
            try:
                recopier(src, os.path.join(dest, rel))
            except OSError as e:
                print("  ! %s : %s" % (src, e))
                code = 1

    def edits():
        for src, sous in dossiers_edits():
            for dossier, _, noms in os.walk(src):
                for nom in noms:
                    f = os.path.join(dossier, nom)
                    yield f, os.path.join("edits", sous, os.path.relpath(f, src))
    if a.edits and copier_increment(edits(), dest, "Edits"):
        code = 1
    if a.lectures and copier_increment(((f, os.path.join("lectures", rel)) for f, rel in fichiers_media(LECTURES)), dest, "Lectures"):
        code = 1
    if a.pistes and copier_increment(((f, os.path.join("pistes", rel)) for f, rel in fichiers_media(PISTES)), dest, "Pistes"):
        code = 1
    noter_hors_disque(dest, code == 0 and not ecarts, ecarts)
    return code


if __name__ == "__main__":
    sys.exit(main())
