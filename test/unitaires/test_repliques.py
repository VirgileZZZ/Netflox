"""La recherche dans les dialogues cote partage (outils/repliques.py)."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import repliques as R  # noqa: E402


class Formats(unittest.TestCase):
    def test_srt_fins_de_ligne_abimees(self):
        t = "1\r\r\n00:00:01,000 --> 00:00:02,000\r\r\n<i>Il fait nuit.</i>\r\r\n\r\r\n2\r\r\n00:01:03,500 --> 00:01:05,500\r\r\nLa suite\r\r\n"
        self.assertEqual(R.repliques_de(t, "srt"), [(1.0, "Il fait nuit."), (63.5, "La suite")])

    def test_ass_virgules_et_dessin(self):
        t = ("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
             "Dialogue: 0,0:00:02.50,0:00:03.00,Default,,0,0,0,,{\\i1}Un, deux\\Ntrois\n"
             "Dialogue: 0,0:00:04.00,0:00:05.00,Default,,0,0,0,,{\\p1}m 0 0 l 1 1\n")
        self.assertEqual(R.repliques_de(t, "ass"), [(2.5, "Un, deux trois")])

    def test_decodage(self):
        self.assertEqual(R.decoder("réveil".encode("cp1252")), "réveil")
        self.assertEqual(R.decoder("\ufeffréveil".encode("utf-8")), "réveil")
        self.assertEqual(R.decoder("réveil".encode("utf-16")), "réveil")

    def test_langue(self):
        self.assertEqual(R.langue_de("s/saison1/sous-titres/s_1.fr2.vtt"), "fr")
        self.assertEqual(R.langue_de("s/saison1/sous-titres/s_1.pt-BR.srt"), "pt")
        self.assertEqual(R.langue_de("s/saison1/sous-titres/s_1.vtt"), "und")


class Recherche(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="netflox-repl-")
        st = os.path.join(self.dossier, "s", "saison1", "sous-titres")
        os.makedirs(st)
        with open(os.path.join(st, "s_1.fr.vtt"), "w", encoding="utf-8", newline="") as f:
            f.write("WEBVTT\n\n00:00:03.000 --> 00:00:04.000\nJe suis ton père.\n\n00:00:05.000 --> 00:00:06.000\nTon père est là, je suis sûr.\n")
        with open(os.path.join(st, "s_1.fr.srt"), "w", encoding="utf-8", newline="") as f:
            f.write("1\n00:00:03,000 --> 00:00:04,000\nJe suis ton père.\n")
        self.rels = ["s/saison1/sous-titres/s_1.fr.vtt", "s/saison1/sous-titres/s_1.fr.srt"]
        self.r = R.Repliques(self.dossier, lambda: self.rels)

    def tearDown(self):
        shutil.rmtree(self.dossier, ignore_errors=True)

    def test_phrase_dabord_et_vtt_seul(self):
        res = self.r.chercher("ton pere")
        self.assertEqual(res["total"], 2)                       # le .srt du meme episode n'est pas compte
        self.assertTrue(res["resultats"][0]["phrase"])
        self.assertEqual({x["sub"] for x in res["resultats"]}, {self.rels[0]})

    def test_debut_de_mot(self):
        self.assertEqual(self.r.chercher("ere")["total"], 0)       # « ere » n'est le debut d'aucun mot
        self.assertEqual(self.r.chercher("sur")["total"], 1)       # « sûr », accent ignore

    def test_fichier_change(self):
        self.assertEqual(self.r.chercher("dragon")["total"], 0)
        chemin = os.path.join(self.dossier, "s", "saison1", "sous-titres", "s_1.fr.vtt")
        with open(chemin, "a", encoding="utf-8", newline="") as f:
            f.write("\n00:00:09.000 --> 00:00:10.000\nUn dragon !\n")
        os.utime(chemin, (1, 1))
        self.assertEqual(self.r.chercher("dragon")["total"], 1)

    def test_langues_gardees(self):
        """Passer toutes les langues ne garde en memoire que les dernieres."""
        self.r.chercher("ton pere", "fr")
        self.assertTrue(any(R.langue_de(r) == "fr" for r in self.r.fichiers))
        for langue in ("en", "de", "es", "it"):
            self.r.chercher("ton pere", langue)
        self.assertEqual(self.r.langues, ["en", "de", "es", "it"])
        self.assertFalse(any(R.langue_de(r) == "fr" for r in self.r.fichiers))
        self.assertEqual(self.r.chercher("ton pere", "fr")["total"], 2)    # relue a la demande


if __name__ == "__main__":
    unittest.main()
