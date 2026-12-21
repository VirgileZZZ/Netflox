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
os.makedirs(os.path.join(T, "css")); open(os.path.join(T, "css", "netflox.css"), "w").write("body{}")
open(os.path.join(T, "css", "secret.json"), "w").write('{"secret": 1}')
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
    c.putrequest("GET", chemin, skip_accept_encoding=True, skip_host="Host" in (entetes or {}))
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
verifie("css/netflox.css servi par le lien", brut("/css/netflox.css", TUNNEL)[0] == 200)
verifie("css/ ne sert qu'une feuille de style", brut("/css/secret.json", TUNNEL)[0] == 404)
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
print("8b. les coups de coeur de l'hote")
maint = int(time.time() * 1000)
CO = {"serie": "serie-test", "edit": "edits/e1.mp4", "j": maint, "jt": maint}
verifie("un invite (tunnel) est refuse", req("__coeur", CO, TUNNEL)[0] == 403)
verifie("l'hote le range dans la fiche", req("__coeur", CO)[0] == 200
        and json.load(open(FICHE, encoding="utf-8")).get("coeurs_edits", {}).get("edits/e1.mp4", {}).get("j") == maint)
verifie("une vieille requete ne defait pas un coeur plus recent",
        req("__coeur", dict(CO, j=0, jt=maint - 5000))[0] == 200
        and json.load(open(FICHE, encoding="utf-8"))["coeurs_edits"]["edits/e1.mp4"]["j"] == maint)
verifie("les coeurs ne passent jamais dans l'index",
        "coeurs_edits" not in json.loads(req(partager.MANIFESTE)[1])["fiches"]["serie-test"])
for nom, corps in (("edit inexistant", dict(CO, edit="edits/zz.mp4")), ("chemin qui remonte", dict(CO, edit="../serie-test/edits/e1.mp4")),
                   ("serie qui remonte", dict(CO, serie="..")), ("heure dans un an", dict(CO, jt=maint + 365 * 86400000)),
                   ("pas un nombre", dict(CO, j="oui")), ("booleen", dict(CO, j=True))):
    verifie("refuse: " + nom, req("__coeur", corps)[0] == 400)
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
codes = [req("__noter", {"cible": E, "note": 5 + i % 5, "invite": "rafale0001"}, RAFALE)[0] for i in range(partager.VOTES_MAX + 2)]
verifie("au-dela de %d votes en 10 min depuis la meme adresse: refuse" % partager.VOTES_MAX,
        codes.count(200) == partager.VOTES_MAX and codes[-1] == 429, (codes.count(200), codes[-1]))
# un bloc IPv6 /64 compte pour une seule adresse
V6 = [req("__noter", {"cible": E, "note": 6, "invite": "v6inv0001"}, {"Cf-Connecting-Ip": "2001:db8:1:2::%x" % (i + 1)})[0]
      for i in range(partager.VOTES_MAX + 2)]
verifie("changer d'adresse dans le meme bloc IPv6 /64 ne remet pas le compteur a zero", V6[-1] == 429, V6[-3:])
codes = [req("__noter", {"cible": E, "note": 7, "invite": "foule%04d" % i}, {"Cf-Connecting-Ip": "198.51.100.%d" % (i % 200 + 1)})[0]
         for i in range(partager.VOTANTS_MAX + 5)]
verifie("au-dela de %d votants sur un episode, un nouvel identifiant est refuse" % partager.VOTANTS_MAX,
        codes[-1] == 400 and json.loads(req(partager.MANIFESTE)[1])["fiches"]["serie-test"]["notes_invites"]["episodes"]["saison1/serie-test_1.mp4"].__len__() <= partager.VOTANTS_MAX,
        codes[-3:])
print("11. une page piegee qui se fait passer pour ce PC (DNS rebinding)")
code = brut("/__moi", {"Host": "quiz.exemple:8790"})[0]
verifie("nom de site etranger refuse (421)", code == 421, code)
r = urllib.request.Request(URL + "__admin/liste", data=b"{}", method="POST",
                           headers={"Content-Type": "application/json", "Host": "evil.example:8790", "Origin": "http://evil.example:8790"})
try:
    code = urllib.request.urlopen(r).status
except urllib.error.HTTPError as e:
    code = e.code
verifie("/__admin/ par un nom etranger, Origin assorti: refuse", code == 421, code)
for nom in ("127.0.0.1:8790", "localhost:8790", "[::1]:8790", "abc-def.trycloudflare.com"):
    verifie("nom accepte : " + nom, brut("/index.html", {"Host": nom})[0] == 200)
print("12. gestion des comptes: la cle en plus de ce PC")
code, corps, _ = req("__admin/liste", {})
verifie("sans la cle: refuse, et la page sait pourquoi", code == 403 and json.loads(corps).get("cle"), code)
code = req("__admin/entrer", {"cle": "mauvaise-cle-mauvaise-cle"})[0]
verifie("une mauvaise cle est refusee", code == 403, code)
code, corps, h = req("__admin/entrer", {"cle": partager.cle_admin()})
cookie_admin = (h.get("Set-Cookie") or "").split(";")[0]
verifie("la bonne cle pose un cookie HttpOnly, SameSite=Strict", code == 200 and "HttpOnly" in h.get("Set-Cookie", "") and "SameSite=Strict" in h.get("Set-Cookie", ""))
code, corps, _ = req("__admin/liste", {}, {"Cookie": cookie_admin})
verifie("avec le cookie: la liste des comptes", code == 200 and json.loads(corps)["ok"], code)
code = req("__admin/liste", {}, dict(TUNNEL, Cookie=cookie_admin))[0]
verifie("le cookie ne vaut rien par le tunnel", code == 403, code)
verifie("le lien de la console porte la cle", partager.cle_admin() in partager.lien_comptes(8790))
print("13. notes: un autre disque n'est jamais vise")
for cible in ("s:E:", "s:C:", "e:C:/Windows/x.mp4", "e:serie-test/C:x.mp4", "s:serie-test "):
    code = req("__noter", {"cible": cible, "note": 5, "invite": "disque0001"}, TUNNEL)[0]
    verifie("%-24s -> 400" % cible, code == 400, code)
print("14. un compte ne sert pas de disque")
st, _, h = req("__compte/inscription", {"pseudo": "Gros", "mdp": "abcdefgh", "donnees": {"n'importe": "quoi" * 50}}, {"Cf-Connecting-Ip": "203.0.113.90"})
G = {"Cf-Connecting-Ip": "203.0.113.90", "Cookie": h.get("Set-Cookie").split(";")[0]}
req("__compte/sauver", {"donnees": {"cle.inconnue": "x" * 1000, "pg.serie-test/a.mp4": {"t": "texte", "at": 1}, "vol": 0.5,
                                    "pg.serie-test/c.mp4": {"t": 10, "d": 100, "at": 5}}}, G)
d = json.loads(req("__moi", entetes=G)[1])["compte"]["donnees"]
verifie("seules les cles connues sont gardees, aux valeurs propres", sorted(d) == ["pg.serie-test/c.mp4", "vol"], sorted(d))
code = req("__compte/sauver", {"donnees": {"edstats": {"e%d" % i: {"v": i, "x": "y" * 100} for i in range(25000)}}}, G)[0]
verifie("au-dela du plafond apres fusion: 413", code == 413, code)
code, corps, _ = req("__admin/donnees", {"id": partager._id_compte("Gros")}, {"Cookie": cookie_admin})
exp = json.loads(corps) if code == 200 else {}
verifie("comptes.html: ses donnees, sans mot de passe ni sessions",
        exp.get("ok") and sorted(exp["donnees"]) == ["pg.serie-test/c.mp4", "vol"]
        and not any(m in corps.decode() if isinstance(corps, bytes) else m in corps for m in ('"hash"', '"sel"', '"sessions"')), exp)
req("__compte/sauver", {"donnees": {"avatar": {"k": "serie-test", "rel": "../../Windows/x.png", "y": 250, "pirate": "x" * 900}}}, G)
av = json.loads(req("__moi", entetes=G)[1])["compte"]["donnees"].get("avatar")
verifie("avatar: un chemin qui remonte est jete, le cadrage borne, le reste ignore", av == {"k": "serie-test", "y": 100}, av)
verifie("ses donnees: refusees par le tunnel", req("__admin/donnees", {"id": partager._id_compte("Gros")}, dict(TUNNEL, Cookie=cookie_admin))[0] == 403)
print("15. le code du partage (facultatif)")
partager.CODE_PARTAGE["valeur"] = "4815"
verifie("sans le code: l'index est refuse (401)", req(partager.MANIFESTE, entetes=TUNNEL)[0] == 401)
verifie("sans le code: une video est refusee", req("videos/serie-test/saison1/serie-test_1.mp4", entetes=TUNNEL)[0] == 401)
verifie("sans le code: la page elle-meme s'ouvre", req("index.html", entetes=TUNNEL)[0] == 200)
verifie("sans le code: on ne note pas", req("__noter", {"cible": E, "note": 5, "invite": "codeless01"}, TUNNEL)[0] == 401)
verifie("un mauvais code est refuse", req("__code", {"code": "0000"}, TUNNEL)[0] == 400)
code, _, h = req("__code", {"code": "4815"}, TUNNEL)
C = dict(TUNNEL, Cookie=(h.get("Set-Cookie") or "").split(";")[0])
verifie("le bon code ouvre l'index", code == 200 and req(partager.MANIFESTE, entetes=C)[0] == 200)
verifie("ce PC n'a jamais a le donner", req(partager.MANIFESTE)[0] == 200)
partager.CODE_PARTAGE["valeur"] = None
print("16. en-tetes de securite")
_, _, h = req("index.html", entetes=TUNNEL)
verifie("CSP sur la page", "script-src 'self'" in (h.get("Content-Security-Policy") or ""), h.get("Content-Security-Policy"))
verifie("nosniff et Referrer-Policy", h.get("X-Content-Type-Options") == "nosniff" and h.get("Referrer-Policy") == "no-referrer")
_, _, h = req("videos/serie-test/saison1/serie-test_1.mp4", entetes=TUNNEL)
verifie("Cache-Control private pour les medias", (h.get("Cache-Control") or "").startswith("private"), h.get("Cache-Control"))
_, _, h = req("js/01-essai.js", entetes=TUNNEL)
verifie("le code de la page part en text/javascript", (h.get("Content-Type") or "").startswith("text/javascript"), h.get("Content-Type"))
print("10. un index efface sous les pieds du serveur est refait")
os.remove(os.path.join(T, partager.MANIFESTE))          # la copie de test, dans le dossier temporaire
code, corps, _ = req(partager.MANIFESTE, entetes=TUNNEL)
verifie("l'invite recoit quand meme l'index (pas l'accueil « choisis ton dossier »)",
        code == 200 and "serie-test" in corps.decode("utf-8", "replace") and os.path.isfile(os.path.join(T, partager.MANIFESTE)), code)
# abime (deux ecrivains a la fois, dans une ancienne version): refait aussi
open(os.path.join(T, partager.MANIFESTE), "w", encoding="utf-8").write('{"files": [["videos/serie-te')
code, corps, _ = req(partager.MANIFESTE, entetes=TUNNEL)
verifie("un index abime est refait avant d'etre servi", code == 200 and "serie-test" in corps.decode("utf-8", "replace")
        and partager.index_lisible(), code)
verifie("les fichiers temporaires de l'index sont propres a chaque ecrivain",
        partager._tmp_unique("x") != "x.tmp" and str(os.getpid()) in partager._tmp_unique("x"))
print("11. comptes: dates abimees, horloge en avance, verrou commun avec l'app")
try:
    f = partager.fusionner_donnees({"pg.a/x.mp4": {"t": 5, "at": "hier"}}, {"pg.a/x.mp4": {"t": 6, "at": 100}})
    verifie("une date mal formee ne bloque plus la sauvegarde", f["pg.a/x.mp4"]["t"] == 6)
except Exception as e:
    verifie("une date mal formee ne bloque plus la sauvegarde", False, e)
futur = time.time() * 1000 + 30 * 86400 * 1000
d = partager.donnees_propres({"pg.a/x.mp4": {"t": 1, "at": futur}})
verifie("une horloge en avance d'un mois est ramenee a l'heure du serveur", d["pg.a/x.mp4"]["at"] <= time.time() * 1000 + 1000, d)
os.makedirs(partager._dossier_comptes(), exist_ok=True)
verrou = os.path.join(partager._dossier_comptes(), ".verrou")
with partager._verrou_comptes:
    pendant = os.path.isfile(verrou)
verifie("le verrou des comptes est un fichier, pris puis rendu", pendant and not os.path.exists(verrou))
open(verrou, "w").write("app 1")
os.utime(verrou, (time.time() - 60, time.time() - 60))
t0 = time.time()
with partager._verrou_comptes:
    repris = open(verrou).read().startswith("partage")
verifie("un verrou oublie (plus de 10 s) est repris tout de suite", repris and time.time() - t0 < 1, round(time.time() - t0, 2))
open(verrou, "w").write("app 2")
t0 = time.time()
with partager._verrou_comptes:
    pass
attente = time.time() - t0
verifie("un verrou tenu par l'app: on attend, 3 s au plus", 2.5 < attente < 4.5, round(attente, 2))
try:
    os.remove(verrou)
except OSError:
    pass

print("12. les positions d'episodes disparus depuis six mois quittent les comptes")
partager.construire_index()
vieux = int(time.time() * 1000) - 200 * 86400 * 1000
fichier = os.path.join(partager._dossier_comptes(), "b" * 32 + ".json")
json.dump({"pseudo": "purge", "donnees": {
    "pg.serie-test/saison1/serie-test_1.mp4": {"t": 3, "at": vieux},          # existe: garde
    "pg.serie-test/saison1/disparu.mp4": {"t": 3, "at": vieux},               # disparu et vieux: part
    "pg.serie-test/saison1/recent.mp4": {"t": 3, "at": int(time.time() * 1000)},   # disparu mais recent: garde
    "vol": 0.5}}, open(fichier, "w", encoding="utf-8"))
n = partager.purger_positions()
d = json.load(open(fichier, encoding="utf-8"))["donnees"]
verifie("une position disparue depuis six mois part, le reste reste",
        n >= 1 and "pg.serie-test/saison1/disparu.mp4" not in d and "pg.serie-test/saison1/serie-test_1.mp4" in d
        and "pg.serie-test/saison1/recent.mp4" in d and d.get("vol") == 0.5, (n, sorted(d)))
srv.shutdown(); shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
sys.exit(0 if ok else 1)
