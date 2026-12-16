"""Protections du serveur de partage, sur une copie isolee: python test/scripts/securite.py"""
import http.client, json, os, shutil, sys, tempfile, threading, time, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import partager
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
T = tempfile.mkdtemp(prefix="netflox-secu-")
shutil.copy(os.path.join(partager.RACINE, "index.html"), T)
S1 = os.path.join(T, "videos", "serie-test", "saison1"); os.makedirs(os.path.join(S1, "sous-titres"))
open(os.path.join(S1, "serie-test_1.mp4"), "wb").write(b"x" * 100)
open(os.path.join(S1, "sous-titres", "serie-test_1.fr.vtt"), "w").write("WEBVTT\n")
FICHE = os.path.join(T, "videos", "serie-test", "bibliotheque.json")
json.dump({"version": 1, "serie": "serie-test", "progression": {"videos": {}}, "favori": True}, open(FICHE, "w"))
open(os.path.join(T, "videos", "serie-test", "travail.tmp"), "w").write("x")
os.makedirs(os.path.join(T, "videos", "serie-test", "edits"))
open(os.path.join(T, "videos", "serie-test", "edits", "e1.mp4"), "wb").write(b"x" * 50)
os.makedirs(os.path.join(T, "js")); open(os.path.join(T, "js", "01-essai.js"), "w").write("// essai")
open(os.path.join(T, "js", "secret.json"), "w").write("{}")
os.makedirs(os.path.join(T, "comptes")); open(os.path.join(T, "comptes", "cle.json"), "w").write('{"secret": 1}')
os.makedirs(os.path.join(T, "src", "utils", "config")); open(os.path.join(T, "src", "utils", "config", "config.json"), "w").write("{}")
open(os.path.join(T, "main.py"), "w").write("# code")
partager.RACINE = T; partager.construire_index()
srv = partager.Serveur(("127.0.0.1", 8790), partager.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8790/"
def req(chemin, data=None, entetes=None, methode=None):
    r = urllib.request.Request(URL + chemin, data=json.dumps(data).encode() if data is not None else None,
                               method=methode or ("POST" if data is not None else "GET"),
                               headers=dict({"Content-Type": "application/json"}, **(entetes or {})))
    try:
        rep = urllib.request.urlopen(r); return rep.status, rep.read(), rep.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers
TUNNEL = {"Cf-Connecting-Ip": "203.0.113.5"}
print("1. ce que le lien laisse voir")
for chemin, attendu in (("videos/serie-test/bibliotheque.json", 404), ("videos/serie-test/notes-invites.json", 404),
                        ("videos/serie-test/travail.tmp", 404), ("videos/", 404), ("videos/serie-test/saison1/", 404),
                        ("outils/partager.py", 404), ("videos/serie-test/saison1/serie-test_1.mp4", 200),
                        ("videos/serie-test/saison1/sous-titres/serie-test_1.fr.vtt", 200), ("index.html", 200)):
    code = req(chemin, entetes=TUNNEL)[0]
    verifie("%-58s -> %d" % (chemin, attendu), code == attendu, code)
verifie("comptes.html refuse par le tunnel", req("comptes.html", entetes=TUNNEL)[0] == 404)
print("2. les votes publies sous empreinte")
E = "e:serie-test/saison1/serie-test_1.mp4"
req("__noter", {"cible": E, "note": 8, "invite": "monvraiid123"}, TUNNEL)
fiches = json.loads(req(partager.MANIFESTE)[1])["fiches"]["serie-test"]["notes_invites"]["episodes"]["saison1/serie-test_1.mp4"]
verifie("le vrai identifiant n'apparait pas dans l'index", "monvraiid123" not in json.dumps(fiches) and len(fiches) == 1, fiches)
moi = json.loads(req("__moi?i=monvraiid123", entetes=TUNNEL)[1])["monVote"]
verifie("/__moi rend l'empreinte qui permet de retrouver sa note", moi in fiches and fiches[moi] == 8)
print("3. une page d'un autre site ne poste rien")
code = req("__noter", {"cible": E, "note": 1, "invite": "monvraiid123"}, dict(TUNNEL, Origin="https://site-malveillant.example"))[0]
verifie("Origin etranger refuse", code == 403, code)
code = req("__noter", {"cible": E, "note": 9, "invite": "monvraiid123"}, dict(TUNNEL, Origin="http://127.0.0.1:8790", Host="127.0.0.1:8790"))[0]
verifie("Origin de la page elle-meme accepte", code == 200, code)
print("4. un fichier abime n'est jamais ecrase")
open(FICHE, "w").write('{"version": 1, "categ')
code = req("__noter", {"cible": E, "note": 7})[0]               # l'hote, depuis sa machine
verifie("note refusee sur une fiche illisible", code == 400, code)
verifie("le fichier abime est intact", open(FICHE).read() == '{"version": 1, "categ')
print("5. un compte sur deux appareils")
st, _, h = req("__compte/inscription", {"pseudo": "Duo", "mdp": "abcdefgh", "donnees": {}}, TUNNEL)
cookie = h.get("Set-Cookie").split(";")[0]
A = dict(TUNNEL, Cookie=cookie)
req("__compte/sauver", {"donnees": {"pg.serie-test/a.mp4": {"t": 900, "at": 2000}, "edvus": {"x": 1}}}, A)
req("__compte/sauver", {"donnees": {"pg.serie-test/a.mp4": {"t": 300, "at": 1000}, "pg.serie-test/b.mp4": {"t": 50, "at": 1500}, "edvus": {"y": 1}}}, A)
d = json.loads(req("__moi", entetes=A)[1])["compte"]["donnees"]
verifie("la position la plus recente gagne (900, pas 300)", d["pg.serie-test/a.mp4"]["t"] == 900, d.get("pg.serie-test/a.mp4"))
verifie("ce que l'autre appareil avait en plus est garde", "pg.serie-test/b.mp4" in d and d["edvus"] == {"x": 1, "y": 1}, d.get("edvus"))
print("6. creation de comptes en rafale")
codes = [req("__compte/inscription", {"pseudo": "Spam%d" % i, "mdp": "abcdefgh"}, {"Cf-Connecting-Ip": "198.51.100.77"})[0] for i in range(7)]
verifie("au-dela de 5 comptes par heure depuis la meme adresse: refuse", codes[:5] == [200] * 5 and codes[5:] == [400, 400], codes)
def brut(chemin, entetes=None):
    """Une requete telle quelle: urllib redresserait certains chemins avant l'envoi."""
    c = http.client.HTTPConnection("127.0.0.1", 8790, timeout=5)
    c.putrequest("GET", chemin, skip_accept_encoding=True)
    for k, v in (entetes or {}).items():
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse(); corps = r.read(); c.close()
    return r.status, corps
print("7. un chemin ne remonte jamais hors de ce qui est partage")
for chemin in ("/js/%2e%2e/videos/serie-test/bibliotheque.json", "/js/%2e%2e/%2e%2e/comptes/cle.json",
               "/js/%2e%2e/comptes/cle.json", "/assets/..%2fcomptes/cle.json", "/icones/%2E%2E/main.py",
               "/js/..%5ccomptes%5ccle.json", "/js/../comptes/cle.json", "/js/%2e%2e/src/utils/config/config.json",
               "/videos/serie-test/saison1/..%2f..%2fserie-test/bibliotheque.json",
               "/videos/serie-test/saison1/%2e%2e/%2e%2e/%2e%2e/comptes/cle.json",
               "//comptes/cle.json", "/js//01-essai.js", "/js/secret.json", "/js/01-essai.js%00.json",
               "/videos/serie-test/saison1/serie-test_1.mp4.", "/videos/serie-test/saison1/serie-test_1.mp4%20",
               "/js/C:%5cWindows%5cwin.ini", "/videos/serie-test/edits/e1.mp4::$DATA"):
    code, corps = brut(chemin, TUNNEL)
    verifie("%-62s -> 404" % chemin, code == 404 and b"secret" not in corps, code)
verifie("js/01-essai.js reste servi", brut("/js/01-essai.js", TUNNEL)[0] == 200)
verifie("l'en-tete Server ne dit plus la version de Python",
        "Python" not in (req("index.html", entetes=TUNNEL)[2].get("Server") or ""), req("index.html")[2].get("Server"))
print("8. l'annotation des edits: l'hote seul")
ED = {"serie": "serie-test", "edits": {"edits/e1.mp4": "saison1/serie-test_1.mp4"}}
verifie("un invite (tunnel) est refuse", req("__spoil", ED, TUNNEL)[0] == 403)
json.dump({"version": 1, "serie": "serie-test", "favori": True}, open(FICHE, "w"))
code = req("__spoil", ED)[0]
d = json.load(open(FICHE, encoding="utf-8"))
verifie("l'hote l'ecrit dans la fiche, le reste intact", code == 200 and d.get("spoil_edits") == {"edits/e1.mp4": "saison1/serie-test_1.mp4"} and d.get("favori") is True, (code, d))
verifie("l'index le donne a la page", json.loads(req(partager.MANIFESTE)[1])["fiches"]["serie-test"].get("spoil_edits") == {"edits/e1.mp4": "saison1/serie-test_1.mp4"})
verifie("'aucun' et 'suite' acceptes", req("__spoil", {"serie": "serie-test", "edits": {"edits/e1.mp4": "suite"}})[0] == 200)
verifie("null retire l'annotation", req("__spoil", {"serie": "serie-test", "edits": {"edits/e1.mp4": None}})[0] == 200
        and "spoil_edits" not in json.load(open(FICHE, encoding="utf-8")))
for nom, corps in (("edit inexistant", {"serie": "serie-test", "edits": {"edits/zz.mp4": "aucun"}}),
                   ("episode inexistant", {"serie": "serie-test", "edits": {"edits/e1.mp4": "saison9/x.mp4"}}),
                   ("chemin qui remonte", {"serie": "serie-test", "edits": {"../serie-test/edits/e1.mp4": "aucun"}}),
                   ("serie qui remonte", {"serie": "..", "edits": {"edits/e1.mp4": "aucun"}}),
                   ("valeur hors liste", {"serie": "serie-test", "edits": {"edits/e1.mp4": "peut-etre"}})):
    verifie("refuse: " + nom, req("__spoil", corps)[0] == 400)
print("9. comptes: mots de passe, sessions, votes")
verifie("mot de passe de 4 caracteres refuse a l'inscription",
        req("__compte/inscription", {"pseudo": "Court", "mdp": "abcd"}, {"Cf-Connecting-Ip": "198.51.100.90"})[0] == 400)
fid = cookie.split("=", 1)[1].split(".")[0]
fc = os.path.join(T, "comptes", fid + ".json")
c = json.load(open(fc, encoding="utf-8"))
for k in c["sessions"]: c["sessions"][k] = int(time.time()) - 200 * 86400
json.dump(c, open(fc, "w", encoding="utf-8"))
verifie("une session restee 200 jours sans servir ne connecte plus", json.loads(req("__moi", entetes=A)[1])["compte"] is None)
for k in c["sessions"]: c["sessions"][k] = int(time.time()) - 3 * 86400
json.dump(c, open(fc, "w", encoding="utf-8"))
verifie("une session de 3 jours connecte toujours", json.loads(req("__moi", entetes=A)[1])["compte"] is not None)
verifie("... et son terme a recule", min(json.load(open(fc, encoding="utf-8"))["sessions"].values()) > time.time() - 60)
RAFALE = {"Cf-Connecting-Ip": "198.51.100.88"}
codes = [req("__noter", {"cible": E, "note": 5 + i % 5, "invite": "rafale%04d" % i}, RAFALE)[0] for i in range(partager.VOTES_MAX + 2)]
verifie("au-dela de %d votes en 10 min depuis la meme adresse: refuse" % partager.VOTES_MAX,
        codes.count(200) == partager.VOTES_MAX and codes[-1] == 429, (codes.count(200), codes[-1]))
print("10. un index efface sous les pieds du serveur est refait")
os.remove(os.path.join(T, partager.MANIFESTE))          # la copie de test, dans le dossier temporaire
code, corps, _ = req(partager.MANIFESTE, entetes=TUNNEL)
verifie("l'invite recoit quand meme l'index (pas l'accueil « choisis ton dossier »)",
        code == 200 and "serie-test" in corps.decode("utf-8", "replace") and os.path.isfile(os.path.join(T, partager.MANIFESTE)), code)
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
sys.exit(0 if ok else 1)
