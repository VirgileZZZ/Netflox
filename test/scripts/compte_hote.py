"""Le meme compte sur la machine de l'hote et par le lien: plus de note en double.
    python test/scripts/compte_hote.py   (copie isolee)"""
import json, os, shutil, sys, tempfile, threading, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
from playwright.sync_api import sync_playwright
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
T = tempfile.mkdtemp(prefix="netflox-hote-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T); shutil.copytree(os.path.join(partager.RACINE, "js"), os.path.join(T, "js")); shutil.copytree(os.path.join(partager.RACINE, "css"), os.path.join(T, "css"))
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(S1)
for n in (1, 2, 3): open(os.path.join(S1, "serie-test_%d.mp4" % n), "wb").write(b"x")
FICHE = os.path.join(T, "videos", "serie-test", "bibliotheque.json"); INV = os.path.join(T, "videos", "serie-test", "notes-invites.json")
json.dump({"version": 1, "serie": "serie-test", "notes_episodes_imdb": {"saison1/serie-test_%d.mp4" % n: 8.0 for n in (1, 2, 3)}}, open(FICHE, "w"))
partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8785), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8785/"
E = lambda n: "e:serie-test/saison1/serie-test_%d.mp4" % n
R = lambda n: "saison1/serie-test_%d.mp4" % n
lire = lambda f: json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
def onglet(ctx):
    pg = ctx.new_page(); pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(URL); pg.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && COMPTE.dispo", timeout=30000)
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-test'; render(); }"); pg.wait_for_timeout(300)
    return pg
def compte(pg, onglet_, pseudo, mdp):
    pg.click("#btnCompte"); pg.click('[data-cp-onglet="%s"]' % onglet_)
    pg.fill("#comptePanel input[name=pseudo]", pseudo); pg.fill("#comptePanel input[name=mdp]", mdp)
    pg.click("#comptePanel button[type=submit]"); pg.wait_for_timeout(900)
    pg.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-test'; render(); }"); pg.wait_for_timeout(300)
def noter(pg, n, v):
    pg.locator('[data-rate="%s"] [data-rate-n="%d"]' % (E(n), v)).first.click(force=True); pg.wait_for_timeout(500)
tunnel = lambda b, ip: b.new_context(viewport={"width": 1280, "height": 800}, extra_http_headers={"Cf-Connecting-Ip": ip})

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    print("1. le cas d'avant: meme compte, sur le PC puis par le lien")
    pc = onglet(b.new_context(viewport={"width": 1280, "height": 800}))
    compte(pc, "inscription", "Moi", "abcdefgh")
    noter(pc, 1, 9)
    lien_ctx = tunnel(b, "198.51.100.1"); lien = onglet(lien_ctx)
    compte(lien, "connexion", "Moi", "abcdefgh")
    verifie("par le lien, encore invite", lien.evaluate("() => S.estHote") is False)
    noter(lien, 1, 8); noter(lien, 2, 7)
    iid = lien.evaluate("() => inviteId()")
    verifie("le doublon d'avant se reproduit", lire(FICHE)["notes_episodes"][R(1)] == 9 and lire(INV)["episodes"][R(1)].get(iid) == 8)

    print("2. la case « compte de l'hote »")
    verifie("visible sur le PC", pc.evaluate("() => { ouvrirCompte(); return !!document.querySelector('[data-cp=hote]'); }"))
    verifie("absente par le lien", not lien.evaluate("() => { ouvrirCompte(); return !!document.querySelector('[data-cp=hote]'); }"))
    code = lien.evaluate("async () => (await fetch('__compte/hote', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ actif: true }) })).status")
    verifie("refusee si demandee par le lien", code == 403, code)
    pc.check("[data-cp=hote]"); pc.wait_for_timeout(1500)
    f, inv = lire(FICHE), lire(INV)
    verifie("ep1: la note de l'hote (9) est gardee, le doublon (8) retire", f["notes_episodes"][R(1)] == 9 and iid not in (inv.get("episodes") or {}).get(R(1), {}), inv)
    verifie("ep2: le vote du lien (7) devient la note de l'hote", f["notes_episodes"].get(R(2)) == 7)
    lien.reload(); lien.wait_for_function("() => typeof S !== 'undefined' && S.animes.length && COMPTE.dispo")
    lien.evaluate("() => { S.view = 'anime'; S.animeKey = 'serie-test'; render(); }"); lien.wait_for_timeout(300)
    verifie("par le lien, maintenant reconnu comme l'hote", lien.evaluate("() => S.estHote") is True)
    noter(lien, 3, 6)
    verifie("une note par le lien va dans la fiche de l'hote", lire(FICHE)["notes_episodes"].get(R(3)) == 6 and R(3) not in (lire(INV).get("episodes") or {}))
    c = lien.evaluate("(c) => noteCible(c)", E(1))
    verifie("ep1 = hote 9 + IMDb 8 = 8,5, plus de voix d'invite", c["note"] == 8.5 and c["inv"] is None, c)

    print("3. un ami: votes sans compte, puis connexion")
    a = onglet(tunnel(b, "198.51.100.2")); compte(a, "inscription", "Ami", "abcdefgh")
    id_ami = a.evaluate("() => inviteId()")
    v = onglet(tunnel(b, "198.51.100.3"))                       # nouveau lien, pas connecte
    noter(v, 2, 8); id_anonyme = v.evaluate("() => inviteId()")
    compte(v, "connexion", "Ami", "abcdefgh"); v.wait_for_timeout(1500)
    votes = lire(INV)["episodes"][R(2)]
    verifie("le vote anonyme rejoint le compte, sans doublon", id_anonyme not in votes and votes.get(id_ami) == 8, votes)
    print("4. deux onglets sur le meme compte")
    o1 = onglet(a.context); o2 = onglet(a.context)
    noter(o1, 3, 9); noter(o2, 3, 8)
    votes = lire(INV)["episodes"][R(3)]
    verifie("un seul vote, le dernier", votes == {id_ami: 8}, votes)
    b.close()
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
