"""Notes a trois voix (IMDb, hote, invites) via le partage, sur une copie isolee.
    python test/scripts/notes_invites.py -> test/notes-invites/"""
import json, os, shutil, sys, tempfile, threading, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\notes-invites"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

# une bibliotheque jetable: la page, son code, une serie de 3 episodes
T = tempfile.mkdtemp(prefix="netflox-notes-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
shutil.copytree(os.path.join(partager.RACINE, "js"), os.path.join(T, "js")); shutil.copytree(os.path.join(partager.RACINE, "css"), os.path.join(T, "css"))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2, 3):
    open(os.path.join(S1, "serie-test_%d.mp4" % n), "wb").write(b"x")
FICHE = os.path.join(T, "videos", "serie-test", "bibliotheque.json")
INV = os.path.join(T, "videos", "serie-test", "notes-invites.json")
json.dump({"version": 1, "serie": "serie-test",
           "notes_episodes_imdb": {"saison1/serie-test_1.mp4": 8.0, "saison1/serie-test_2.mp4": 8.0},
           "notes_episodes": {"saison1/serie-test_1.mp4": 9.0}}, open(FICHE, "w"))
partager.RACINE = T
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8782), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8782/"
E1, E2 = "e:serie-test/saison1/serie-test_1.mp4", "e:serie-test/saison1/serie-test_2.mp4"

def page(b, invite):
    ctx = b.new_context(viewport={"width": 1280, "height": 800},
                        extra_http_headers={"Cf-Connecting-Ip": "203.0.113.%d" % invite} if invite else {})
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(URL); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && S.peutNoter", timeout=30000)
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-test'; render(); }"); pg.wait_for_timeout(400)
    return pg
def noter(pg, cible, n):
    pg.locator('[data-rate="%s"] [data-rate-n="%d"]' % (cible, n)).first.click(force=True); pg.wait_for_timeout(500)
note = lambda pg, c: pg.evaluate("(c) => noteCible(c)", c)
lire = lambda f: json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    print("1. l'hote, sur sa machine")
    h = page(b, 0)
    verifie("reconnu comme hote", h.evaluate("() => S.estHote") is True)
    c = note(h, E1); verifie("ep1: hote 9 + IMDb 8 -> 8,5", c["note"] == 8.5, c)
    noter(h, E2, 7)
    verifie("l'hote note ep2 a 7: ecrit dans bibliotheque.json", lire(FICHE).get("notes_episodes", {}).get("saison1/serie-test_2.mp4") == 7)
    verifie("rien dans le fichier des invites", not os.path.exists(INV))
    h.screenshot(path=os.path.join(OUT, "1-hote.png"))

    print("2. un invite, par le tunnel")
    a = page(b, 1)
    verifie("reconnu comme invite", a.evaluate("() => S.estHote") is False)
    verifie("ses etoiles se cliquent", a.locator('[data-rate="%s"].set' % E1).count() == 1)
    noter(a, E1, 9)
    inv = lire(INV); ida = a.evaluate("() => inviteId()")
    verifie("vote de l'invite dans notes-invites.json", inv.get("episodes", {}).get("saison1/serie-test_1.mp4", {}).get(ida) == 9, inv)
    verifie("bibliotheque.json de l'hote intact", lire(FICHE).get("notes_episodes", {}).get("saison1/serie-test_1.mp4") == 9.0)
    c = note(a, E1)
    print("    ep1 avec un invite d'accord (9):", c["note"], "poids", round(c["inv"]["w"], 2))
    verifie("un invite d'accord pese presque plein", c["inv"]["w"] > .8 and 8.5 < c["note"] <= 8.7, c)
    a.locator('[data-rate="%s"]' % E1).first.hover(); a.wait_for_timeout(200)
    print("    detail affiche:", a.locator('[data-rate="%s"]' % E1).first.get_attribute("title"))

    print("3. un invite qui note n'importe quoi")
    bb = page(b, 2)
    noter(bb, E1, 2)
    c2 = note(bb, E1)
    print("    ep1 avec un 2 en plus:", c2["note"], "votes", c2["inv"]["n"], "poids", round(c2["inv"]["w"], 3))
    verifie("le vote a 2 ne bouge presque rien", c2["inv"]["n"] == 2 and abs(c2["note"] - c["note"]) <= .1, c2)
    noter(bb, E2, 1)
    c3 = note(bb, E2)
    verifie("ep2 (hote 7, IMDb 8) avec un seul vote a 1: reste a 7,5", c3["note"] == 7.5 and c3["inv"]["w"] < .01, c3)
    bb.locator('[data-rate="%s"]' % E2).first.hover(); bb.wait_for_timeout(200)
    print("    detail affiche:", bb.locator('[data-rate="%s"]' % E2).first.get_attribute("title"))
    bb.screenshot(path=os.path.join(OUT, "2-invite.png"))

    print("4. recharger, retirer, refuser")
    a.reload(); a.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && S.peutNoter")
    verifie("apres rechargement, les deux votes sont la", note(a, E1)["inv"]["n"] == 2)
    a.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-test'; render(); }"); a.wait_for_timeout(300)
    noter(a, E1, 9)
    verifie("recliquer sa note la retire", ida not in lire(INV).get("episodes", {}).get("saison1/serie-test_1.mp4", {}))
    def post(d, cf=True):
        r = urllib.request.Request(URL + "__noter", data=json.dumps(d).encode(), method="POST",
                                   headers={"Content-Type": "application/json", **({"Cf-Connecting-Ip": "1.2.3.4"} if cf else {})})
        try: return urllib.request.urlopen(r).status
        except urllib.error.HTTPError as e: return e.code
    verifie("chemin hors bibliotheque refuse", post({"cible": "e:serie-test/../../index.html", "note": 5, "invite": "abcdefgh12"}) == 400)
    verifie("note 11 refusee", post({"cible": E1, "note": 11, "invite": "abcdefgh12"}) == 400)
    verifie("episode inconnu refuse", post({"cible": "e:serie-test/saison1/nope.mp4", "note": 5, "invite": "abcdefgh12"}) == 400)
    verifie("invite sans identifiant refuse", post({"cible": E1, "note": 5}) == 400)
    b.close()
srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
