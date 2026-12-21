"""Les cles d'un compte sont ecrites trois fois: dans la page (js/16-compte.js),
le partage (outils/partager.py) et l'app (app/src/compte.rs). Une cle ajoutee
a un seul endroit ne se synchronise plus: ce test le dit tout de suite."""
import os
import re
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def lire(*chemin):
    with open(os.path.join(RACINE, *chemin), encoding="utf-8") as f:
        return f.read()


def prefixes(texte, motif):
    m = re.search(motif, texte)
    assert m, motif
    return set(m.group(1).split("|"))


def cles(texte, motif):
    m = re.search(motif, texte, re.S)
    assert m, motif
    return set(re.findall(r"['\"]([A-Za-z]+)['\"]", m.group(1)))


class ClesDuCompte(unittest.TestCase):
    def setUp(self):
        self.js = lire("js", "16-compte.js")
        self.py = lire("outils", "partager.py")
        self.rs = lire("app", "src", "compte.rs")

    def test_prefixes(self):
        page = prefixes(self.js, r"COMPTE_PREFIXES = /\^\(([a-z|]+)\)")
        partage = prefixes(self.py, r'COMPTE_PREFIXES = re\.compile\(r"\(([a-z|]+)\)')
        self.assertEqual(page, partage)

    def test_cles(self):
        page = cles(self.js, r"COMPTE_CLES = new Set\(\[(.*?)\]\)")
        partage = cles(self.py, r"COMPTE_CLES = \{(.*?)\}")
        self.assertEqual(page, partage)

    def test_fusion_datee(self):
        """Les prefixes dont la plus recente gagne: les memes dans les trois."""
        page = prefixes(self.js, r"COMPTE_PREFIXES = /\^\(([a-z|]+)\)") - {"oubli"}   # oubli: le plus grand nombre
        partage = prefixes(self.py, r're\.match\(r"\(([a-z|]+)\)\\\.", k\) and isinstance\(v, dict\)')
        m = re.search(r"fn prefixe_date.*?\[(.*?)\]", self.rs, re.S)
        app = {p.strip('". ') for p in m.group(1).split(",")}
        self.assertEqual(partage, page)
        self.assertEqual(app, page)


if __name__ == "__main__":
    unittest.main()
