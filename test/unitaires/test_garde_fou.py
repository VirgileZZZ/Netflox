"""Le garde-fou d'avant commit (outils/garde_fou.py) : ce qu'il refuse, ce qu'il laisse passer."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import garde_fou as g  # noqa: E402


class GardeFou(unittest.TestCase):
    def raisons(self, texte, nom="js/x.js"):
        return [r for _, r, _ in g.verifier_texte(nom, texte)]

    def test_adresse_mail(self):
        self.assertEqual(self.raisons("auteur : quelquun@exemple-mail.fr"), ["adresse mail"])
        self.assertEqual(self.raisons("Author: X <X@users.noreply.github.com>"), [])
        self.assertEqual(self.raisons("contact@example.com"), [])

    def test_chemin_personnel(self):
        self.assertEqual(self.raisons(r"C:\Users\Quelquun\Videos\x.mp4"), ["chemin personnel"])
        self.assertEqual(self.raisons("/c/Users/Quelquun/projet"), ["chemin personnel"])
        self.assertEqual(self.raisons(r"%USERPROFILE%\AppData et C:\Users\Public\x"), [])

    def test_faux_positif_assume(self):
        self.assertEqual(self.raisons("quelquun@exemple-mail.fr  # garde-fou: ok"), [])

    def test_secret(self):
        self.assertEqual(self.raisons("jeton = ghp_" + "a" * 36), ["secret"])

    def test_fichiers_de_donnees(self):
        for f in ("comptes/abc.json", "videos/x/bibliotheque.json", "journaux/partage.log", "sauvegardes-auto/x"):
            self.assertTrue(g.FICHIERS_INTERDITS.search(f), f)
        self.assertFalse(g.FICHIERS_INTERDITS.search("js/16-compte.js"))


if __name__ == "__main__":
    unittest.main()
