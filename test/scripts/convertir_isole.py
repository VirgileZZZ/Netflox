"""Convertir-Video, sur une copie isolee: remplacer une source .ts par un .mp4.

    python test/scripts/convertir_isole.py

Verifie: la sortie prend la bonne extension, l'original part a la Corbeille
(jamais supprime pour de bon) et seulement apres la mise en place de la
sortie, notes et progression suivent le nouveau nom (renommer_cles.py), et le
code de sortie dit le nombre d'echecs. Les reponses aux questions du script
arrivent par l'entree standard: rien ne s'ouvre a l'ecran.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ok = True


def verifie(nom, cond, detail=""):
    global ok
    ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))


if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    print("ffmpeg absent: rien a essayer")
    sys.exit(0)

T = tempfile.mkdtemp(prefix="netflox-convertir-")
shutil.copy(os.path.join(PROJET, "Convertir-Video.ps1"), T)
os.makedirs(os.path.join(T, "outils"))
for f in ("partager.py", "renommer_cles.py", "qr.py", "notes_imdb.py"):
    shutil.copy(os.path.join(PROJET, "outils", f), os.path.join(T, "outils"))
S1 = os.path.join(T, "videos", "serie", "saison1")
os.makedirs(S1)
os.makedirs(os.path.join(T, "comptes"))
SRC = os.path.join(S1, "serie_1.ts")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:d=3:r=25",
                "-f", "lavfi", "-i", "sine=f=440:d=3", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                "-shortest", SRC], check=True)
with open(os.path.join(T, "videos", "serie", "bibliotheque.json"), "w", encoding="utf-8") as f:
    json.dump({"version": 1, "serie": "serie", "notes_episodes": {"saison1/serie_1.ts": 8},
               "generiques": {"saison1/serie_1.ts": {"start": 0, "end": 1}}}, f)
with open(os.path.join(T, "comptes", "a" * 32 + ".json"), "w", encoding="utf-8") as f:
    json.dump({"pseudo": "pote", "donnees": {"pg.serie/saison1/serie_1.ts": {"t": 2, "d": 3}}}, f)

# conteneur MP4, H.264, 720p max, CRF 21, rapide, sauter les conformes, desentrelacer,
# remplacer la source, confirmer, puis Entree pour fermer
reponses = "\n".join(["1", "1", "2", "2", "1", "o", "o", "3", "o", "", ""]) + "\n"
# l'original est garde sous .ancien au lieu de partir dans la vraie Corbeille de Windows
ENV = dict(os.environ, NETFLOX_SANS_CORBEILLE="1")
r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(T, "Convertir-Video.ps1"), SRC],
                   input=reponses, capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=ENV)
sortie = r.stdout + r.stderr
print("1. remplacer la source .ts par un .mp4")
mp4 = os.path.join(S1, "serie_1.mp4")
verifie("la sortie prend l'extension .mp4 (plus un MKV renomme en .mp4)", os.path.isfile(mp4), sortie[-400:])
verifie("l'original n'est plus sous son nom", not os.path.exists(SRC))
verifie("il est garde (ici sous .ancien, sinon a la Corbeille), jamais supprime", os.path.isfile(SRC + ".ancien"), os.listdir(S1))
verifie("pas de nom de travail qui traine", not [n for n in os.listdir(S1) if ".tmp-encode." in n], os.listdir(S1))
verifie("le script dit ou est passe l'original", ".ancien" in sortie, sortie[-300:])
verifie("code de sortie 0 (aucun echec)", r.returncode == 0, r.returncode)
fiche = json.load(open(os.path.join(T, "videos", "serie", "bibliotheque.json"), encoding="utf-8"))
verifie("la note suit le nouveau nom", fiche.get("notes_episodes") == {"saison1/serie_1.mp4": 8}, fiche)
verifie("les generiques aussi", "saison1/serie_1.mp4" in fiche.get("generiques", {}))
compte = json.load(open(os.path.join(T, "comptes", "a" * 32 + ".json"), encoding="utf-8"))
verifie("la progression du compte aussi", "pg.serie/saison1/serie_1.mp4" in compte["donnees"], compte["donnees"])

print("2. un fichier illisible ne fait pas tomber le lot")
faux = os.path.join(S1, "serie_2.ts")
with open(faux, "wb") as f:
    f.write(b"pas une video")
r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(T, "Convertir-Video.ps1"), faux, mp4],
                   input=reponses, capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=ENV)
verifie("le fichier illisible est garde tel quel", os.path.isfile(faux))
verifie("et le reste du lot se termine", "Termine" in r.stdout, r.stdout[-300:])

shutil.rmtree(T, ignore_errors=True)
print()
print("TOUT EST BON" if ok else "DES ECHECS")
sys.exit(0 if ok else 1)
