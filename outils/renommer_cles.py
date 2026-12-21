"""Un fichier de la bibliotheque a change de nom: ce qui etait range sous
l'ancien nom le suit.

    python outils/renommer_cles.py "videos\\serie\\saison1\\x_5.ts" "videos\\serie\\saison1\\x_5.mp4"
    ... --essai     montre ce qui changerait, sans rien ecrire

Les notes, les reperes de generique, les titres, les annotations des edits
(spoil_edits: la cle de l'edit comme l'episode vise), les votes des invites
et la progression des comptes (pg.<serie>/<chemin>) sont tous ranges sous le
nom exact du fichier. Une conversion qui change l'extension (.ts ou .mov vers
.mp4) les perdait de vue. Convertir-Video l'appelle apres un remplacement.

Les fiches sont reecrites comme par le partage (temporaire, fsync, remplacement
atomique; une fiche illisible n'est jamais ecrasee), les comptes sous le meme
verrou que le partage et l'app (comptes/.verrou).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import partager  # noqa: E402


def _renommer(obj, ancien, nouveau, prefixes=("",)):
    """Copie de obj ou chaque cle et chaque chaine egale a <prefixe><ancien>
    devient <prefixe><nouveau>. Rend (copie, nombre de changements)."""
    n = 0
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            v2, m = _renommer(v, ancien, nouveau, prefixes)
            n += m
            for p in prefixes:
                if isinstance(k, str) and k == p + ancien:
                    k = p + nouveau
                    n += 1
                    break
            out[k] = v2
        return out, n
    if isinstance(obj, list):
        out = []
        for v in obj:
            v2, m = _renommer(v, ancien, nouveau, prefixes)
            out.append(v2)
            n += m
        return out, n
    if isinstance(obj, str):
        for p in prefixes:
            if obj == p + ancien:
                return p + nouveau, 1
    return obj, 0


def morceaux(chemin):
    """(dossier de la serie, nom de la serie, chemin sous la serie) ou None."""
    base = partager._base_media()
    if not base:
        return None
    rel = os.path.relpath(os.path.abspath(chemin), base)
    if rel.startswith(".."):
        return None
    parts = rel.replace(os.sep, "/").split("/")
    if len(parts) < 2:
        return None
    return os.path.join(base, parts[0]), parts[0], "/".join(parts[1:])


def renommer(ancien, nouveau, essai=False, dire=print):
    a, b = morceaux(ancien), morceaux(nouveau)
    if not a or not b or a[0] != b[0]:
        dire("Les deux fichiers doivent etre dans la meme serie, sous videos/.")
        return 2
    dossier, serie, rel_a = a
    rel_b = b[2]
    if rel_a == rel_b:
        return 0
    total = 0
    for nom in (partager.ACCOMPAGNEMENT, partager.NOTES_INVITES):
        f = os.path.join(dossier, nom)
        if not os.path.isfile(f):
            continue
        try:
            data = partager._lire_pour_ecrire(f, None)
        except partager.FichierAbime:
            dire("  ! %s illisible : laisse tel quel" % nom)
            continue
        neuf, n = _renommer(data, rel_a, rel_b)
        if n:
            dire("  %s : %d cle(s)" % (nom, n))
            total += n
            if not essai:
                partager._ecrire(f, neuf)
    comptes = partager._dossier_comptes()
    if os.path.isdir(comptes):
        with partager._verrou_comptes:
            for nom in sorted(os.listdir(comptes)):
                if not nom.endswith(".json"):
                    continue
                f = os.path.join(comptes, nom)
                try:
                    data = partager._lire_pour_ecrire(f, None)
                except partager.FichierAbime:
                    continue
                if not isinstance(data, dict) or not isinstance(data.get("donnees"), dict):
                    continue
                donnees, n = _renommer(data["donnees"], serie + "/" + rel_a, serie + "/" + rel_b,
                                       prefixes=("", "pg.", "e:"))
                if n:
                    dire("  compte %s : %d cle(s)" % (data.get("pseudo", nom), n))
                    total += n
                    if not essai:
                        partager._ecrire(f, dict(data, donnees=donnees))
    dire(("Essai : %d cle(s) changeraient." if essai else "%d cle(s) suivent le nouveau nom.") % total)
    return 0


def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if len(args) != 2:
        print(__doc__)
        return 2
    return renommer(args[0], args[1], essai="--essai" in sys.argv)


if __name__ == "__main__":
    sys.exit(main())
