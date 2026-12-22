"""Lance les tests de Netflox et donne un verdict.

    python test/lancer.py              les tests isoles: chacun fabrique sa fausse
                                       bibliotheque dans un dossier temporaire.
                                       Ta vraie bibliotheque n'est jamais lue ni
                                       ecrite. Quelques minutes.
    python test/lancer.py edits ux     seulement ceux dont le nom contient un de ces mots
    python test/lancer.py --vraie      en plus, ceux qui s'appuient sur ta vraie
                                       bibliotheque (F:/SERIES/videos): ils refont
                                       l'index du partage. Refuse pendant un partage.
    python test/lancer.py --reseau     en plus, imdb_nouveaux.py (telecharge ~220 Mo)
    python test/lancer.py --exe=<chemin de Netflox.exe>   l'app a tester

Code de sortie: 0 si tout est bon, 1 sinon. Le detail d'un echec est affiche.
Les sondes (mesures et captures sans verdict) sont dans test/sondes/.
"""
import os
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
SCRIPTS = os.path.join(ICI, "scripts")

# fausse bibliotheque dans un dossier temporaire: rien de la vraie
ISOLES = ["securite", "convertir_isole", "spoilers", "coups_de_coeur", "annoter_suite", "edits_isole", "lecteurs_isole",
          "ux_isole", "sauvegardes_isole", "scans_zoom", "suivant_annuler", "adresses", "compte_hote",
          "comptes", "generiques_hote", "notes_invites", "idees_isole", "telecharger_isole", "mobile_isole",
          "app_netflox", "app_outils"]
# s'appuient sur ta vraie bibliotheque (des series par leur nom, l'index du partage)
VRAIE = ["edits_son_boucle", "confort", "nouveautes", "spoilers_reel", "apercu", "banniere_en_cours",
         "cadrage_affiches", "clic_droit", "ecran_chargement", "edits_episode", "fil_stable", "films",
         "index_compact", "liste_et_gestes", "logo", "priorite_edits", "reco", "vu_90"]
RESEAU = ["imdb_nouveaux"]


def partage_en_cours():
    """Un partage tourne-t-il? Il ecrit le meme index que les tests --vraie."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                            "ForEach-Object { $_.CommandLine }"], capture_output=True, text=True, timeout=30)
        return any("partager.py" in l for l in r.stdout.splitlines())
    except (OSError, subprocess.SubprocessError):
        return False


def main():
    args = sys.argv[1:]
    mots = [a for a in args if not a.startswith("--")]
    exe = [a for a in args if a.startswith("--exe=")]
    liste = [("isole", n) for n in ISOLES]
    if "--vraie" in args:
        if partage_en_cours():
            print("Un partage tourne : les tests sur ta vraie bibliotheque referaient son index. Arrete-le d'abord.")
            return 2
        liste += [("vraie", n) for n in VRAIE]
    if "--reseau" in args:
        liste += [("reseau", n) for n in RESEAU]
    if mots:
        liste = [(g, n) for g, n in liste if any(m in n for m in mots)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")

    resultats = []
    # la logique des edits, sans navigateur
    if not mots or any(m in "algo-edits" for m in mots):
        t0 = time.time()
        r = subprocess.run(["node", os.path.join(RACINE, "outils", "tests-algo-edits.js")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RACINE)
        resultats.append(("tests-algo-edits.js", r.returncode == 0, time.time() - t0, r.stdout + r.stderr))
        print("%s  %-24s %5.0f s" % ("OK    " if r.returncode == 0 else "ECHEC ", "tests-algo-edits.js", time.time() - t0), flush=True)
    # les outils Python, sans navigateur ni reseau (quelques secondes)
    if not mots or any(m in "unitaires" for m in mots):
        t0 = time.time()
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", os.path.join(RACINE, "test", "unitaires")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RACINE, env=env)
        resultats.append(("unitaires", r.returncode == 0, time.time() - t0, r.stdout + r.stderr))
        print("%s  %-24s %5.0f s" % ("OK    " if r.returncode == 0 else "ECHEC ", "unitaires", time.time() - t0), flush=True)
    for genre, nom in liste:
        chemin = os.path.join(SCRIPTS, nom + ".py")
        if not os.path.isfile(chemin):
            continue
        de_l_app = nom in ("app_netflox", "app_outils")
        if de_l_app and not exe and not os.path.isfile(os.path.join(RACINE, "app", "target", "release", "Netflox.exe")):
            print("--     %-24s pas d'exe (cargo build --release, ou --exe=)" % nom)
            continue
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, chemin] + (exe if de_l_app else []), capture_output=True,
                               text=True, encoding="utf-8", errors="replace", cwd=RACINE, env=env, timeout=900)
            sortie, bon = r.stdout + r.stderr, r.returncode == 0 and "DES ECHECS" not in r.stdout
        except subprocess.TimeoutExpired as e:
            sortie, bon = (e.stdout or "") + "\n(plus de 15 minutes: arrete)", False
        duree = time.time() - t0
        resultats.append((nom, bon, duree, sortie))
        print("%s  %-24s %5.0f s%s" % ("OK    " if bon else "ECHEC ", nom, duree, "" if genre == "isole" else "  (" + genre + ")"), flush=True)

    rates = [r for r in resultats if not r[1]]
    for nom, _, _, sortie in rates:
        print("\n---- %s ----" % nom)
        lignes = [l for l in sortie.splitlines() if "ECHEC" in l or "Error" in l or "Traceback" in l]
        print("\n".join(lignes[-15:] or sortie.splitlines()[-15:]))
    print("\n%d test(s), %d echec(s), %.0f s" % (len(resultats), len(rates), sum(r[2] for r in resultats)))
    return 1 if rates else 0


if __name__ == "__main__":
    sys.exit(main())
