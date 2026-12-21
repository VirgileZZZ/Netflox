"""La carte « Episode suivant » et son « Annuler », copie isolee: python test/scripts/suivant_annuler.py

Annuler: la carte ne revient plus pour cet episode, et sa fin ne lance pas le
suivant. N le lance toujours. Rouvert plus tard, l'episode la reproposera.
"""
import os, shutil, subprocess, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

T = tempfile.mkdtemp(prefix="netflox-suivant-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
for d in ("js", "css", "icones"):
    shutil.copytree(os.path.join(partager.RACINE, d), os.path.join(T, d))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2):   # plus de 2 minutes: la carte n'est proposee qu'au-dela
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:size=160x90:rate=5:duration=130",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", os.path.join(S1, "serie-test_%d.mp4" % n)], check=True)
partager.RACINE = T
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8794), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CARTE = "() => document.getElementById('nextCard').classList.contains('on')"
EP = "() => S.current && S.current.rel.split('/').pop()"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
    pg = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto("http://127.0.0.1:8794/")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length", timeout=30000)
    print("pause, retour en arriere, generique")
    pg.evaluate("() => openPlayer(S.animes[0].episodes[0])")
    pg.wait_for_function("() => V.duration > 120", timeout=15000)
    pg.evaluate("() => { V.currentTime = V.duration - 20; V.play(); }")
    pg.wait_for_function(CARTE, timeout=5000)
    pg.wait_for_timeout(1500)
    pg.evaluate("() => V.pause()")
    avant = pg.evaluate("() => document.getElementById('nRing').textContent")
    pg.wait_for_timeout(3000)
    verifie("en pause, le compte a rebours se fige", pg.evaluate("() => document.getElementById('nRing').textContent") == avant and pg.evaluate(CARTE), avant)
    pg.evaluate("() => V.play()")
    pg.wait_for_timeout(2300)
    verifie("il repart avec la video", int(pg.evaluate("() => document.getElementById('nRing').textContent")) < int(avant))
    pg.evaluate("() => { V.currentTime = 30; }")
    pg.wait_for_timeout(800)
    verifie("revenu au milieu: la carte s'en va", not pg.evaluate(CARTE))
    pg.wait_for_timeout(11000)
    verifie("et rien ne part tout seul 10 s plus tard", pg.evaluate(EP) == "serie-test_1.mp4" and pg.evaluate("() => V.currentTime") < 60, pg.evaluate(EP))
    pg.evaluate("() => { const r = S.current.rel; S.host.outro[r] = { start: V.duration - 30, end: V.duration - 3 }; V.currentTime = V.duration - 20; }")
    pg.wait_for_function(CARTE, timeout=5000)
    pg.click("#nNo")
    pg.wait_for_timeout(500)
    verifie("Annuler en plein generique: « Passer le generique » revient",
            pg.evaluate("() => document.getElementById('skipIntro').classList.contains('on')") and "fin" in pg.evaluate("() => document.getElementById('skipLabel').textContent"),
            pg.evaluate("() => document.getElementById('skipLabel').textContent"))

    print("annuler, N, Lecture")
    pg.evaluate("() => openPlayer(S.animes[0].episodes[0])")
    pg.wait_for_function("() => V.duration > 120", timeout=15000)
    pg.evaluate("() => { V.currentTime = V.duration - 20; V.play(); }")
    pg.wait_for_function(CARTE, timeout=5000)
    verifie("la carte arrive dans les 22 dernieres secondes", True)
    pg.click("#nNo")
    pg.wait_for_timeout(2500)
    verifie("Annuler: elle ne revient pas en continuant", not pg.evaluate(CARTE))
    verifie("le bouton cache ne garde pas le focus", pg.evaluate("() => document.activeElement.id") not in ("nNo", "nGo"), pg.evaluate("() => document.activeElement.id"))
    pg.keyboard.press(" ")
    pg.wait_for_timeout(300)
    verifie("Espace met bien en pause (et ne reclique pas Annuler)", pg.evaluate("() => V.paused"))
    pg.evaluate("() => V.play()")
    pg.evaluate("() => { V.currentTime = V.duration - 12; }")
    pg.wait_for_timeout(2000)
    verifie("ni en revenant un peu en arriere", not pg.evaluate(CARTE))
    pg.evaluate("() => { V.currentTime = V.duration - 1; }")
    pg.wait_for_function("() => V.ended", timeout=8000)
    pg.wait_for_timeout(1000)
    verifie("a la fin, pas d'enchainement: on reste sur l'episode", pg.evaluate(EP) == "serie-test_1.mp4" and not pg.evaluate("() => P.hidden"), pg.evaluate(EP))
    pg.keyboard.press("n")
    pg.wait_for_timeout(1200)
    verifie("N lance toujours le suivant", pg.evaluate(EP) == "serie-test_2.mp4", pg.evaluate(EP))

    pg.evaluate("() => openPlayer(S.animes[0].episodes[0])")
    pg.wait_for_function("() => V.duration > 120", timeout=15000)
    pg.evaluate("() => { V.currentTime = V.duration - 20; V.play(); }")
    pg.wait_for_timeout(1500)
    verifie("rouvert plus tard: la carte est de nouveau proposee", pg.evaluate(CARTE))
    pg.click("#nGo")
    pg.wait_for_timeout(1200)
    verifie("et Lecture marche toujours", pg.evaluate(EP) == "serie-test_2.mp4", pg.evaluate(EP))
    pg.wait_for_function("() => V.currentTime > 0.5", timeout=10000)
    pg.keyboard.press(" ")
    pg.wait_for_timeout(500)
    verifie("apres Lecture, Espace met en pause sans sauter un episode", pg.evaluate(EP) == "serie-test_2.mp4" and pg.evaluate("() => V.paused"), pg.evaluate(EP))
    b.close()

srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("\n" + ("TOUT EST BON" if ok else "DES ECHECS"))
sys.exit(0 if ok else 1)
