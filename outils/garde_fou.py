"""Le garde-fou d'avant chaque commit : le depot est public.

    python outils/garde_fou.py            ce qui est pret a etre commite (git add)
    python outils/garde_fou.py --tout     tous les fichiers suivis

Refuse (code 1, avec la ligne en cause) :
  - une adresse mail, sauf les adresses « noreply » de GitHub et les
    exemples (exemple.com, example.com...) ;
  - un chemin personnel de Windows (C:\\Users\\<nom>\\..., /c/Users/<nom>/...) ;
  - un fichier de donnees : comptes/, bibliotheque.json, notes-invites.json,
    sauvegardes, journaux, profils, cookies ;
  - un secret qui en a la forme (cle privee, jeton GitHub ou Cloudflare).

Installe comme hook git par :  git config core.hooksPath outils/hooks
Un faux positif se laisse passer en ajoutant « garde-fou: ok » sur la ligne.
"""
import re
import subprocess
import sys

MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MAIL_PERMIS = re.compile(r"(@users\.noreply\.github\.com|@noreply\.github\.com|noreply@|@exemple\.|@example\.|"
                         r"@localhost|@test\.|@[0-9.]+$)", re.I)
# un chemin de profil Windows; %USERPROFILE%, ~ et les dossiers generiques passent
CHEMIN_PERSO = re.compile(r"(?:[A-Za-z]:[\\/]+|/[a-z]/)(?:Users|Utilisateurs)[\\/]+(?!Public\b|Default\b|<|%|\$|\{|\*|\.\.\.)"
                          r"[^\\/\s\"'<>|]+", re.I)
SECRET = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}|"
                    r"\bgithub_pat_[A-Za-z0-9_]{40,}|\bcf_clearance=[A-Za-z0-9._-]{20,}")
FICHIERS_INTERDITS = re.compile(r"(^|/)(comptes/|journaux/|sauvegardes[^/]*/|bibliotheque\.json$|notes-invites\.json$|"
                                r"bibliotheque-index\.json$|netflox\.json$|cookies?(\.txt|\.json)?$|\.env$)", re.I)
PASSE = "garde-fou: ok"
# le garde-fou se decrit lui-meme: ses exemples ne sont pas des fuites
SOI = {"outils/garde_fou.py", "test/unitaires/test_garde_fou.py"}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def a_verifier(tout):
    if tout:
        return [f for f in git("ls-files", "-z").split("\0") if f]
    return [f for f in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0") if f]


def contenu(f, tout):
    if tout:
        try:
            with open(f, "rb") as h:
                brut = h.read()
        except OSError:
            return None
    else:
        brut = subprocess.run(["git", "show", ":" + f], capture_output=True).stdout
    if b"\0" in brut[:8000]:
        return None                              # un binaire (icone, exe): pas de texte a lire
    return brut.decode("utf-8", "replace")


def verifier_texte(nom, texte):
    """Les problemes d'un fichier: [(ligne, raison, extrait)]."""
    soucis = []
    if nom in SOI:
        return soucis
    for i, ligne in enumerate(texte.splitlines(), 1):
        if PASSE in ligne:
            continue
        for m in MAIL.finditer(ligne):
            if not MAIL_PERMIS.search(m.group(0)):
                soucis.append((i, "adresse mail", m.group(0)))
        m = CHEMIN_PERSO.search(ligne)
        if m:
            soucis.append((i, "chemin personnel", m.group(0)))
        m = SECRET.search(ligne)
        if m:
            soucis.append((i, "secret", m.group(0)[:20] + "…"))
    return soucis


def main():
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    tout = "--tout" in sys.argv
    fichiers = a_verifier(tout)
    problemes = 0
    for f in fichiers:
        nom = f.replace("\\", "/")
        if FICHIERS_INTERDITS.search(nom):
            print("  ✗ %s : fichier de donnees, il ne va pas dans le depot public" % nom)
            problemes += 1
            continue
        texte = contenu(f, tout)
        if texte is None:
            continue
        for ligne, raison, extrait in verifier_texte(nom, texte):
            print("  ✗ %s:%d : %s (%s)" % (nom, ligne, raison, extrait))
            problemes += 1
    if problemes:
        print()
        print("Garde-fou : %d souci(s), commit refuse. Le depot est public." % problemes)
        print("Un faux positif ? Ajoute « %s » sur la ligne, ou git commit --no-verify." % PASSE)
        return 1
    if tout:
        print("Garde-fou : %d fichier(s) suivis, rien a signaler." % len(fichiers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
