"""Comptes legers des invites, sur une copie isolee: python test/scripts/comptes.py -> test/comptes/"""
import glob, json, os, shutil, sys, tempfile, threading, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
PROJET = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # la racine du projet, ou qu'il soit
OUT = PROJET + r"\test\comptes"; os.makedirs(OUT, exist_ok=True)
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
T = tempfile.mkdtemp(prefix="netflox-comptes-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
shutil.copytree(os.path.join(partager.RACINE, "js"), os.path.join(T, "js")); shutil.copytree(os.path.join(partager.RACINE, "css"), os.path.join(T, "css"))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2, 3): open(os.path.join(S1, "serie-test_%d.mp4" % n), "wb").write(b"x")
partager.RACINE = T
partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8783), partager.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8783/"
PG = "pg.serie-test/saison1/serie-test_2.mp4"
comptes = lambda: [json.load(open(f, encoding="utf-8")) for f in glob.glob(os.path.join(T, "comptes", "*.json"))]

def ami(b, n):
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, extra_http_headers={"Cf-Connecting-Ip": "198.51.100.%d" % n})
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e)); pg.on("dialog", lambda d: d.accept())
    pg.goto(URL); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && COMPTE.dispo", timeout=30000)
    return pg
def remplir(pg, onglet, pseudo, mdp):
    if pg.locator("#comptePanel").is_hidden(): pg.click("#btnCompte")
    pg.click('[data-cp-onglet="%s"]' % onglet)
    pg.fill("#comptePanel input[name=pseudo]", pseudo); pg.fill("#comptePanel input[name=mdp]", mdp)
    pg.click("#comptePanel button[type=submit]"); pg.wait_for_timeout(700)

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    print("1. un ami anonyme cree son compte")
    a = ami(b, 1)
    verifie("bouton compte visible, anonyme", a.locator("#btnCompte:not([hidden])").count() == 1 and not a.evaluate("() => COMPTE.actif"))
    a.evaluate("(k) => store.set(k, { t: 300, d: 1400, done: false, at: Date.now() })", PG)
    id_a = a.evaluate("() => inviteId()")
    a.click("#btnCompte"); a.wait_for_timeout(200); a.click('[data-cp-onglet="inscription"]'); a.wait_for_timeout(200)
    a.screenshot(path=os.path.join(OUT, "1-panneau-anonyme.png"), clip={"x": 880, "y": 0, "width": 400, "height": 420})
    remplir(a, "inscription", "Max", "pizza4242")
    verifie("connecte apres inscription", a.evaluate("() => COMPTE.actif && COMPTE.pseudo") == "Max")
    c = comptes()
    verifie("compte enregistre avec sa progression et son identifiant de vote", len(c) == 1 and PG in c[0]["donnees"] and c[0]["donnees"].get("inviteId") == id_a)
    verifie("mot de passe absent du fichier", "pizza4242" not in json.dumps(c))
    verifie("cookie invisible pour la page (HttpOnly)", a.evaluate("() => document.cookie") == "")
    a.screenshot(path=os.path.join(OUT, "2-connecte.png"), clip={"x": 880, "y": 0, "width": 400, "height": 80})
    a.evaluate("(k) => store.set(k, { t: 900, d: 1400, done: false, at: Date.now() })", PG)
    a.wait_for_timeout(6500)
    verifie("ce qu'il regarde est sauve tout seul", comptes()[0]["donnees"][PG]["t"] == 900)
    a.reload(); a.wait_for_function("() => typeof S !== 'undefined' && COMPTE.dispo")
    verifie("rechargement: toujours connecte (cookie)", a.evaluate("() => COMPTE.actif"))

    print("2. le meme ami, sur un nouveau lien (navigateur vierge)")
    n = ami(b, 2)
    n.wait_for_timeout(1800)
    verifie("rien ne s'impose au chargement", "compte" not in (n.locator("#toast").inner_text() or "").lower())
    # l'invitation attend un premier geste qui merite d'etre garde (une note, Ma liste...)
    n.evaluate("() => inviterCompte()"); n.wait_for_timeout(1300)
    verifie("on lui propose de se connecter", "compte" in (n.locator("#toast").inner_text() or "").lower())
    remplir(n, "connexion", "max", "mauvais")
    verifie("mauvais mot de passe refuse", "incorrect" in n.locator(".cp-err").inner_text())
    remplir(n, "connexion", "max", "pizza4242")
    verifie("connecte (pseudo sans tenir compte des majuscules)", n.evaluate("() => COMPTE.pseudo") == "Max")
    verifie("il retrouve sa progression", n.evaluate("(k) => (store.get(k, {}) || {}).t", PG) == 900)
    verifie("et son identifiant de vote", n.evaluate("() => inviteId()") == id_a)
    n.click("#btnCompte"); n.wait_for_timeout(200)
    n.screenshot(path=os.path.join(OUT, "3-panneau-connecte.png"), clip={"x": 880, "y": 0, "width": 400, "height": 260})
    n.click('[data-cp="deconnexion"]'); n.wait_for_timeout(200)
    n.click('[data-cp="deconnexion-ok"]'); n.wait_for_timeout(600)
    verifie("deconnexion", not n.evaluate("() => COMPTE.actif") and n.evaluate("async () => (await (await fetch('__moi')).json()).compte") is None)

    print("3. abus")
    z = ami(b, 3)
    remplir(z, "inscription", "max", "autre-mdp")
    verifie("pseudo deja pris", "pris" in z.locator(".cp-err").inner_text())
    for _ in range(9): remplir(z, "connexion", "Max", "x" * 5)   # 8 rates comptent, le 9e est bloque
    verifie("trop d'essais: on fait attendre", "Trop" in z.locator(".cp-err").inner_text())
    remplir(z, "connexion", "Max", "pizza4242")
    verifie("meme le bon mot de passe attend", not z.evaluate("() => COMPTE.actif"))
    fid = os.path.basename(glob.glob(os.path.join(T, "comptes", "*.json"))[0])
    try: code = urllib.request.urlopen(URL + "comptes/" + fid).status
    except urllib.error.HTTPError as e: code = e.code
    verifie("fichiers des comptes jamais servis", code == 404, code)
    r = urllib.request.Request(URL + "__compte/inscription", data=json.dumps({"pseudo": "Lea", "mdp": "abcdefgh"}).encode(), method="POST",
                               headers={"Content-Type": "application/json", "Cf-Visitor": '{"scheme":"https"}', "Cf-Connecting-Ip": "203.0.113.9"})
    sc = urllib.request.urlopen(r).headers.get("Set-Cookie")
    verifie("cookie: HttpOnly, SameSite, Secure en https", all(x in sc for x in ("HttpOnly", "SameSite=Lax", "Secure", "Max-Age=%d" % partager.SESSION_DUREE)), sc.split(";", 1)[1])
    b.close()
srv.shutdown()
shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
