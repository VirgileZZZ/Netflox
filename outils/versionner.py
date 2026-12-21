"""Met a jour le numero de version des scripts et des feuilles de style dans
index.html et comptes.html.

    python outils/versionner.py

Chaque <script src="js/xx.js?v=..."> et <link href="css/xx.css?v=..."> recoit
l'empreinte de son propre fichier: seul un fichier qui a change est redemande
par les navigateurs qui gardent une vieille copie (telephone, appli
installee). Avant, le meme numero etait change a la main sur 19 lignes, et un
oubli servait l'ancien code a cote du nouveau.

Ne touche a rien d'autre dans les pages; ne reecrit une page que si un
numero a change.
"""
import hashlib
import os
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PAGE = RACINE / 'index.html'
PAGES = ('index.html', 'comptes.html')
MOTIF = re.compile(r'(<script src="(js/[\w.-]+\.js)|<link rel="stylesheet" href="(css/[\w.-]+\.css))\?v=[^"]*(")')


def empreinte(chemin: Path) -> str:
    return hashlib.sha1(chemin.read_bytes()).hexdigest()[:10]


def versionner(racine: Path = None, silencieux: bool = False) -> int:
    """`racine`: le dossier de la page (le partage passe le sien, les tests une
    copie). `silencieux`: rien a l'ecran (appele par le partage)."""
    global RACINE
    if racine is not None:
        RACINE = Path(racine)
    dire = (lambda *a, **k: None) if silencieux else print
    code = 0
    for nom in PAGES:
        page = RACINE / nom
        if not page.is_file():
            continue
        with open(page, encoding='utf-8', newline='') as f:
            texte = f.read()
        manquants = []

        def remplacer(m: re.Match) -> str:
            rel = m.group(2) or m.group(3)
            fichier = RACINE / rel
            if not fichier.is_file():
                manquants.append(rel)
                return m.group(0)
            return m.group(1) + '?v=' + empreinte(fichier) + m.group(4)

        neuf, n = MOTIF.subn(remplacer, texte)
        if manquants:
            dire(nom + ' : introuvables :', ', '.join(manquants), file=sys.stderr)
            code = 1
            continue
        if neuf != texte:
            # memes fins de ligne qu'a la lecture: newline='' ne les touche pas;
            # un fichier a cote puis remplace: la page n'est jamais servie a moitie
            tmp = page.with_name('%s.%d.tmp' % (nom, os.getpid()))
            try:
                with open(tmp, 'w', encoding='utf-8', newline='') as f:
                    f.write(neuf)
                os.replace(tmp, page)
            finally:
                if tmp.exists():
                    tmp.unlink()
            dire(f'{nom} : {n} fichiers, numeros mis a jour.')
        else:
            dire(f'{nom} : {n} fichiers, rien a changer.')
    return code


if __name__ == '__main__':
    sys.exit(versionner())
