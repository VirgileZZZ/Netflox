"""Notes IMDb: episodes ajoutes (note + titre) et nouvelle serie reconnue sans --complet.
    python test/scripts/imdb_nouveaux.py   (copie isolee; la vraie bibliotheque n'est pas touchee)"""
import json, os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outils"))
import notes_imdb as N
ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))
VRAIE = os.path.join(N.RACINE, "videos")
T = tempfile.mkdtemp(prefix="netflox-imdb-")
shutil.copytree(N.CACHE, os.path.join(T, "cache"))
N.RACINE, N.CACHE = T, os.path.join(T, "cache")
V = os.path.join(T, "videos")

# 1. une serie connue dont on « ajoute » les episodes 9 et 10
CY = "cyberpunk-edgerunners-1080p-vostfr-multisub"
os.makedirs(os.path.join(V, CY, "saison1"))
sc = json.load(open(os.path.join(VRAIE, CY, "bibliotheque.json"), encoding="utf-8"))
vraies = dict(sc["notes_episodes_imdb"]); vrais_titres = dict(sc.get("titres_episodes") or {})
for k in ("saison1/cyberpunk-edgerunners_9.mp4", "saison1/cyberpunk-edgerunners_10.mp4"):
    sc["notes_episodes_imdb"].pop(k, None); (sc.get("titres_episodes") or {}).pop(k, None)
json.dump(sc, open(os.path.join(V, CY, "bibliotheque.json"), "w", encoding="utf-8"))
for n in range(1, 11): open(os.path.join(V, CY, "saison1", "cyberpunk-edgerunners_%d.mp4" % n), "wb").close()
# les autres series connues: absentes de la copie -> on les retire du cache copie
series = json.load(open(os.path.join(N.CACHE, "series.json"), encoding="utf-8"))
json.dump({CY: series[CY]}, open(os.path.join(N.CACHE, "series.json"), "w", encoding="utf-8"))

# 2. un dossier tout neuf: Death Note, sous un autre nom, avec la note de la serie
DN = "death-note-nouveau-720p-vostfr"
os.makedirs(os.path.join(V, DN, "saison1"))
for n in range(1, 4): open(os.path.join(V, DN, "saison1", "death-note_%d.mp4" % n), "wb").close()
note_dn = json.load(open(os.path.join(VRAIE, "death-note-720p-vostfr", "bibliotheque.json"), encoding="utf-8")).get("note_imdb")
json.dump({"version": 1, "note_imdb": note_dn}, open(os.path.join(V, DN, "bibliotheque.json"), "w", encoding="utf-8"))

journal = []
t = time.time()
res = N.maj(log=lambda m: (journal.append(m), print("     | " + m)))
print("     (%.0fs)" % (time.time() - t))
sc2 = json.load(open(os.path.join(V, CY, "bibliotheque.json"), encoding="utf-8"))
for k in ("saison1/cyberpunk-edgerunners_9.mp4", "saison1/cyberpunk-edgerunners_10.mp4"):
    # IMDb bouge: une note gagne un dixieme, un titre change de forme. On
    # compare a ce que la bibliotheque avait, a ces ecarts pres.
    note, titre = sc2["notes_episodes_imdb"].get(k), sc2.get("titres_episodes", {}).get(k)
    verifie("episode ajoute: note  " + k[-8:], note is not None and vraies.get(k) is not None and abs(note - vraies[k]) <= 0.3, (note, vraies.get(k)))
    verifie("episode ajoute: titre " + k[-8:], bool(titre) and (vrais_titres.get(k) or "").lower()[:8] in titre.lower(), (titre, vrais_titres.get(k)))
verifie("les autres notes intactes", all(sc2["notes_episodes_imdb"][k] == v for k, v in sc["notes_episodes_imdb"].items()))
s3 = json.load(open(os.path.join(N.CACHE, "series.json"), encoding="utf-8"))
verifie("nouvelle serie reconnue sans --complet", s3.get(DN, {}).get("tconst") == "tt0877057", s3.get(DN))
dn = json.load(open(os.path.join(V, DN, "bibliotheque.json"), encoding="utf-8"))
verifie("  et ses episodes notes", len(dn.get("notes_episodes_imdb", {})) == 3, dn.get("notes_episodes_imdb"))
verifie("la grosse table des noms rendue", not os.path.exists(os.path.join(N.CACHE, N.NOMS)))

print("3. second lancement: plus rien a faire, rien a telecharger")
journal.clear(); t = time.time()
res = N.maj(log=lambda m: (journal.append(m), print("     | " + m)))
verifie("rien d'ajoute, aucune table reprise", res[0] == 0 and not any("Mo" in m or "nouvelle" in m for m in journal), "%.1fs" % (time.time() - t))

print("4. un dossier qu'on ne reconnait pas: essaye une fois, puis laisse tranquille")
X = "zzqx-serie-inconnue"
os.makedirs(os.path.join(V, X, "saison1")); open(os.path.join(V, X, "saison1", "zzqx_1.mp4"), "wb").close()
journal.clear(); N.maj(log=lambda m: (journal.append(m), print("     | " + m)))
verifie("premier lancement: on essaye", any("nouvelle" in m for m in journal))
journal.clear(); t = time.time(); N.maj(log=lambda m: (journal.append(m), print("     | " + m)))
verifie("lancement suivant: pas de nouvel essai (ni 220 Mo)", not any("nouvelle" in m for m in journal), "%.1fs" % (time.time() - t))
open(os.path.join(V, X, "saison1", "zzqx_2.mp4"), "wb").close()
journal.clear(); N.maj(log=lambda m: (journal.append(m), print("     | " + m)))
verifie("un episode en plus: on reessaye", any("nouvelle" in m for m in journal))
shutil.rmtree(T, ignore_errors=True)
print("\nTOUT EST BON" if ok else "\nDES ECHECS")
raise SystemExit(0 if ok else 1)      # un echec se voit aussi au code de sortie
