"""Le partage lance par l'app Netflox (outils/partager.py --depuis-app):
le fichier d'etat que la page lit, et l'arret que l'app demande."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

OUTILS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils")
sys.path.insert(0, OUTILS)
import partager as P  # noqa: E402


class EtatDuPartage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="netflox-etat-")
        self.avant = P.RACINE, dict(P._ETAT), list(P._etat_suivi)
        P.RACINE = self.d
        P._ETAT.clear()
        P._etat_suivi[:] = []

    def tearDown(self):
        P.RACINE = self.avant[0]
        P._ETAT.clear(); P._ETAT.update(self.avant[1])
        P._etat_suivi[:] = self.avant[2]
        shutil.rmtree(self.d, ignore_errors=True)

    def lire(self):
        with open(os.path.join(self.d, "journaux", P.ETAT_PARTAGE), encoding="utf-8") as f:
            return json.load(f)

    def test_rien_avant_le_choix_du_mode(self):
        P.etat_partage(etape="Index")
        self.assertFalse(os.path.exists(os.path.join(self.d, "journaux", P.ETAT_PARTAGE)))

    def test_etapes_puis_lien_et_qr(self):
        P.suivre_etat_partage("internet")
        e = self.lire()
        self.assertEqual((e["mode"], e["actif"], e["lien"], e["pid"]), ("internet", False, None, os.getpid()))
        P._etape_pour_l_app("Index", "\x1b[90m12 séries\x1b[0m")
        self.assertEqual((self.lire()["etape"], self.lire()["detail"]), ("Index", "12 séries"))
        P.ecrire_etat_partage("https://abc-def.trycloudflare.com", "internet", False)
        P.etat_partage(note="Cloudflare n'a toujours pas activé ce lien")
        e = self.lire()
        self.assertEqual((e["actif"], e["etape"]), (False, None))
        self.assertEqual(len(e["qr"]), len(e["qr"][0]))
        self.assertTrue(set("".join(e["qr"])) <= {"0", "1"})
        # une fois le lien la, les etapes ne l'ecrasent plus
        P._etape_pour_l_app("Tunnel", "nouvel essai")
        self.assertIsNone(self.lire()["etape"])
        P.etat_partage(actif=True, note=None)
        self.assertTrue(self.lire()["actif"])

    def test_retire_seulement_le_sien(self):
        P.suivre_etat_partage("local")
        chemin = os.path.join(self.d, "journaux", P.ETAT_PARTAGE)
        e = self.lire(); e["pid"] = 1
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(e, f)
        P.retirer_etat_partage()
        self.assertTrue(os.path.exists(chemin), "celui d'un autre partage reste")
        P.etat_partage(note=None)
        P.retirer_etat_partage()
        self.assertFalse(os.path.exists(chemin))

    def test_processus_vivant(self):
        self.assertTrue(P.processus_vivant(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"]); p.wait()
        self.assertFalse(P.processus_vivant(p.pid))
        self.assertFalse(P.processus_vivant(0))


# un faux partage: le vrai main() de partager.py, sans index ni serveur, qui
# attend en dormant comme attendre() — Ctrl+C (KeyboardInterrupt) l'arrete
FAUX = textwrap.dedent("""
    import sys, time
    sys.path.insert(0, sys.argv[1])
    import partager as P
    P.RACINE = sys.argv[2]
    sys.argv = [sys.argv[0]] + sys.argv[3:]
    P.DEPUIS_APP = True
    P.surveiller_l_app()
    P.suivre_etat_partage("local")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("arrete", flush=True)
""")


class ArretParLApp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="netflox-arret-")
        self.script = os.path.join(self.d, "faux.py")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(FAUX)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def lancer(self, *args):
        return subprocess.Popen([sys.executable, self.script, OUTILS, self.d, "--depuis-app", *args],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def attendre_etat(self, p):
        chemin = os.path.join(self.d, "journaux", P.ETAT_PARTAGE)
        for _ in range(100):
            if os.path.exists(chemin) or p.poll() is not None:
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(chemin), p.stderr.read() if p.poll() is not None else "")
        return chemin

    def test_le_fichier_d_arret(self):
        # une demande restee d'avant ne compte pas
        os.makedirs(os.path.join(self.d, "journaux"), exist_ok=True)
        arret = os.path.join(self.d, "journaux", P.ARRET_PARTAGE)
        open(arret, "w").close()
        p = self.lancer()
        chemin = self.attendre_etat(p)
        time.sleep(1.2)
        self.assertIsNone(p.poll(), "la vieille demande d'arret a ete ignoree")
        open(arret, "w").close()
        sortie, _ = p.communicate(timeout=10)
        self.assertIn("arrete", sortie)
        self.assertFalse(os.path.exists(arret), "la demande est consommee")
        self.assertFalse(os.path.exists(chemin), "l'etat part avec le partage")

    def test_l_app_disparait(self):
        parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            p = self.lancer("--parent=%d" % parent.pid)
            self.attendre_etat(p)
            time.sleep(1)
            self.assertIsNone(p.poll())
            parent.kill(); parent.wait()
            sortie, _ = p.communicate(timeout=10)
            self.assertIn("arrete", sortie)
        finally:
            if parent.poll() is None:
                parent.kill()


if __name__ == "__main__":
    unittest.main()
