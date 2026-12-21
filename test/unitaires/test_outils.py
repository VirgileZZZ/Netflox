"""Tests rapides des outils Python, sans navigateur ni reseau (moins de 10 s).

    python -m unittest discover -s test/unitaires

Les parties delicates qui n'avaient pas de test: la lecture de la sortie de
cloudflared, l'index (fichiers en cours d'ecriture, noms illisibles), les
ecritures atomiques, la rotation des sauvegardes, le nettoyage des noms de
dossier, les tables IMDb abimees, et le QR code (relu par OpenCV s'il est la).
"""
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

OUTILS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils")
sys.path.insert(0, OUTILS)
import partager  # noqa: E402
import notes_imdb  # noqa: E402
import qr  # noqa: E402


def poser(chemin, octets=b"x"):
    with open(chemin, "wb") as f:
        f.write(octets)


def lire(chemin):
    with open(chemin, "rb") as f:
        return f.read()

# des lignes vraies de cloudflared (2025-2026), et des pieges
SORTIE_CLOUDFLARED = [
    ("2026-12-15T20:01:02Z INF Requesting new quick Tunnel on trycloudflare.com...", None),
    ("2026-12-15T20:01:03Z INF |  https://brave-lion-tea-cup.trycloudflare.com                                |", "lien"),
    ("2026-12-15T20:01:04Z INF Registered tunnel connection connIndex=0 connection=abc location=cdg08 protocol=quic", "enregistre"),
    ("2026-12-15T20:01:02Z ERR Error unmarshaling QuickTunnel response: error code: 1015 error=\"failed to unmarshal quick Tunnel: invalid character 'e'\"", "trop"),
    ("2026-12-15T20:01:02Z ERR failed to request quick Tunnel: 429 Too Many Requests", "trop"),
    ("2026-12-15T20:01:02Z INF Starting metrics server on 127.0.0.1:20429/metrics", None),      # 429 dans un port
    ("2026-12-15T20:01:02Z INF Settings: map[url:https://api.trycloudflare.com]", None),           # l'API, pas un lien
    ("2026-12-15T20:01:05Z ERR Failed to dial a quic connection error=\"timeout: no recent network activity\"", "erreur"),
]


class Cloudflared(unittest.TestCase):
    def test_lignes_enregistrees(self):
        for ligne, attendu in SORTIE_CLOUDFLARED:
            r = partager.analyser_cloudflared(ligne)
            self.assertEqual(r[0] if r else None, attendu, ligne)

    def test_le_lien_seul(self):
        r = partager.analyser_cloudflared(SORTIE_CLOUDFLARED[1][0])
        self.assertEqual(r[1], "https://brave-lion-tea-cup.trycloudflare.com")


class Index(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="netflox-unit-")
        self.racine = partager.RACINE
        partager.RACINE = self.t
        s1 = os.path.join(self.t, "videos", "serie", "saison1")
        os.makedirs(s1)
        os.makedirs(os.path.join(self.t, "videos", "serie", "converti"))
        for nom in ("serie_1.mp4", "serie_2.tmp-encode.mp4", "serie_3.mp4.part", "serie_4.720p.x264-crf21.mp4"):
            poser(os.path.join(s1, nom), b"x")
        poser(os.path.join(self.t, "videos", "serie", "converti", "serie_1.mp4"), b"x")
        vieux = time.time() - 3600
        for nom in os.listdir(s1):
            os.utime(os.path.join(s1, nom), (vieux, vieux))

    def tearDown(self):
        partager.RACINE = self.racine
        shutil.rmtree(self.t, ignore_errors=True)

    def chemins(self, **k):
        partager.construire_index(**k)
        with open(os.path.join(self.t, partager.MANIFESTE), encoding="utf-8") as f:
            return {l[0] for l in json.load(f)["files"]}

    def test_en_cours_d_ecriture_jamais_montre(self):
        c = self.chemins()
        self.assertIn("serie/saison1/serie_1.mp4", c)
        self.assertIn("serie/saison1/serie_4.720p.x264-crf21.mp4", c)
        self.assertNotIn("serie/saison1/serie_2.tmp-encode.mp4", c)
        self.assertFalse(any("converti" in x for x in c))

    def test_frais_attend_le_tour_suivant(self):
        poser(os.path.join(self.t, "videos", "serie", "saison1", "serie_5.mp4"), b"x")
        self.assertNotIn("serie/saison1/serie_5.mp4", self.chemins(ignorer_frais=True))
        self.assertIn("serie/saison1/serie_5.mp4", self.chemins())

    @unittest.skipUnless(os.name == "nt", "noms Windows")
    def test_nom_illisible_compte_sans_tout_arreter(self):
        try:
            poser(os.path.join(self.t, "videos", "serie", "saison1", "serie_6\ud83d.mp4"), b"x")
        except (OSError, UnicodeEncodeError):
            self.skipTest("ce systeme refuse le nom")
        c = self.chemins()
        self.assertIn("serie/saison1/serie_1.mp4", c)
        self.assertGreaterEqual(partager.IGNORES["n"], 1)

    def test_ecriture_ratee_sans_reste(self):
        cible = os.path.join(self.t, "x.json")
        with self.assertRaises(TypeError):
            partager._ecrire(cible, {"pas json": object()})
        self.assertEqual([n for n in os.listdir(self.t) if n.endswith(".tmp")], [])


class Sauvegardes(unittest.TestCase):
    def test_rotation(self):
        noms = ["2026-%02d-%02d_10-00-00-000" % (m, j) for m in range(6, 13) for j in (1, 8, 15, 22)]
        garde = partager.a_garder(noms, recentes=5, semaines=4)
        self.assertTrue(set(sorted(noms)[-5:]) <= garde)
        self.assertNotIn("2026-06-01_10-00-00-000", garde)

    def test_dossier_inconnu_jamais_touche(self):
        self.assertIn("a-moi", partager.a_garder(["a-moi"], recentes=0, semaines=0))


class SousTitres(unittest.TestCase):
    def test_doublons_fusionnes_et_dans_l_ordre(self):
        import dedoublonner_sous_titres as d
        r = lambda a, b, t: {"debut": a, "fin": b, "reglages": "", "id": "", "texte": t}
        garde, n = d.dedoublonner([r(5, 7, "B"), r(4, 6, "C"), r(6, 8, "B"), r(3, 5.5, "<i>B</i>")])
        self.assertEqual(n, 2)
        self.assertEqual([(b["debut"], b["texte"]) for b in garde], [(3, "B"), (4, "C")])
        self.assertEqual(garde[0]["fin"], 8)


class Noms(unittest.TestCase):
    def test_etiquettes(self):
        for brut, propre in (("mushoku-tensei-1080p-vostfr-multisub", "mushoku tensei"),
                             ("re-zero-multi-sub", "re zero"),
                             ("one-piece-4k-hdr-x265", "one piece"),
                             ("frieren", "frieren"),
                             ("vinland-saga-vf", "vinland saga")):
            self.assertEqual(notes_imdb.nom_propre(brut), propre)

    def test_saison_episode(self):
        self.assertEqual(notes_imdb.saison_episode("saison4/re-zero_15.mp4"), (4, 15))
        self.assertIsNone(notes_imdb.saison_episode("films/le-film.mp4"))


class TablesImdb(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="netflox-imdb-")

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def table(self, nom, lignes):
        f = os.path.join(self.t, nom)
        with gzip.open(f, "wt", encoding="utf-8") as g:
            g.write("tconst\taverageRating\tnumVotes\n" + "".join(l + "\n" for l in lignes))
        return f

    def test_abimee_refusee(self):
        f = self.table("bon.tsv.gz", ["tt1\t8.1\t100"] * 2000)
        self.assertTrue(notes_imdb.gzip_entier(f))
        coupe = os.path.join(self.t, "coupe.tsv.gz")
        brut = lire(f)
        poser(coupe, brut[: len(brut) // 2])
        self.assertFalse(notes_imdb.gzip_entier(coupe))
        html = os.path.join(self.t, "html.tsv.gz")
        poser(html, gzip.compress(b"<html>erreur</html>"))
        self.assertFalse(notes_imdb.gzip_entier(html))

    def test_notes_filtrees(self):
        f = self.table("notes.tsv.gz", ["tt1\t8.1\t100", "tt2\t7.0\t50", "tt3\t6.0\t10"])
        self.assertEqual(set(notes_imdb.charger_notes(f)), {"tt1", "tt2", "tt3"})
        self.assertEqual(notes_imdb.charger_notes(f, {"tt2"}), {"tt2": (7.0, 50)})


class Couleurs(unittest.TestCase):
    def test_brut_hors_console(self):
        avant = list(partager._COULEURS)
        try:
            partager._COULEURS[:] = [False]
            self.assertEqual(partager.couleur("ok", "92"), "ok")
            partager._COULEURS[:] = [True]
            self.assertIn("\033[92m", partager.couleur("ok", "92"))
        finally:
            partager._COULEURS[:] = avant


class QrCode(unittest.TestCase):
    URL = "https://brave-lion-tea-cup.trycloudflare.com"

    def test_structure(self):
        m = qr.modules(self.URL)
        n = len(m)
        self.assertEqual((n - 17) % 4, 0)
        for y0, x0 in ((0, 0), (0, n - 7), (n - 7, 0)):          # les trois reperes
            self.assertTrue(all(m[y0][x0 + i] and m[y0 + 6][x0 + i] for i in range(7)))
            self.assertTrue(all(m[y0 + 2][x0 + 2 + i] for i in range(3)))
        self.assertEqual([m[6][x] for x in range(8, n - 8)], [i % 2 == 0 for i in range(n - 16)])   # ligne de rythme

    def test_marge_de_quatre(self):
        l = qr.lignes_console(self.URL)
        self.assertEqual(len(l[0]), len(qr.modules(self.URL)) + 8)

    def test_relu_par_opencv(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest("OpenCV absent")
        m = qr.modules(self.URL)
        marge, k = 4, 8
        n = len(m) + 2 * marge
        img = np.full((n * k, n * k), 255, np.uint8)
        for y, ligne in enumerate(m):
            for x, noir in enumerate(ligne):
                if noir:
                    img[(y + marge) * k:(y + marge + 1) * k, (x + marge) * k:(x + marge + 1) * k] = 0
        texte, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        self.assertEqual(texte, self.URL)


if __name__ == "__main__":
    unittest.main()
