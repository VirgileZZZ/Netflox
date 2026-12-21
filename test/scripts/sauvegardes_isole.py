"""Les sauvegardes, sur une bibliotheque factice (jamais la vraie):
   python test/scripts/sauvegardes_isole.py

Ce qui est verifie: une fiche abimee se signale (code 1, sauvegarde.log), la
rotation garde aussi une copie par semaine, --vers copie edits, lectures et
pistes en increment, --restaurer montre d'abord puis remet (apres une
sauvegarde de l'etat actuel), et une serie renommee est signalee."""
import io, json, os, shutil, sys, tempfile, time
from contextlib import redirect_stdout
ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, os.path.join(SRC, 'outils'))
import partager, sauvegarder

ok = True
def verifie(nom, cond, detail=""):
    global ok; ok = ok and bool(cond)
    print(("  OK   " if cond else "  ECHEC") + " " + nom + ("  " + str(detail) if detail != "" else ""))

T = tempfile.mkdtemp(prefix='netflox-sauve-')
DEST = tempfile.mkdtemp(prefix='netflox-sauve-dest-')
partager.RACINE = sauvegarder.RACINE = T
os.environ['APPDATA'] = os.path.join(T, 'appdata')      # les reglages de l'app d'essai, pas les vrais
sauvegarder.meme_disque = lambda a, b: False          # le dossier d'essai est sur le meme disque: on fait comme si
def ecrire(rel, contenu):
    f = os.path.join(T, *rel.split('/')); os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, 'w', encoding='utf-8').write(contenu if isinstance(contenu, str) else json.dumps(contenu))
ecrire('videos/serie-a/bibliotheque.json', {"version": 1, "serie": "serie-a", "notes": {"x.mp4": 8}})
ecrire('videos/serie-a/saison1/serie-a_1.mp4', 'video')
ecrire('videos/serie-a/edits/e1.mp4', 'edit')
ecrire('videos/serie-a/saison1/sous-titres/serie-a_1.fr.vtt', 'WEBVTT')
ecrire('videos/manga/tome-1/chapitre-1/001.png', 'png')
ecrire('videos/serie-b/bibliotheque.json', '{"version": 1, "serie": "ser')        # abimee
ecrire('comptes/' + 'a' * 32 + '.json', {"pseudo": "pote", "donnees": {}})
def lancer(*args):
    sortie = io.StringIO()
    sys.argv = ['sauvegarder.py', *args]
    with redirect_stdout(sortie):
        code = sauvegarder.main()
    return code, sortie.getvalue()

print('1. une sauvegarde qui rate ne le cache plus')
code, sortie = lancer()
verifie('une fiche abimee: code 1, et elle est nommee', code == 1 and 'serie-b' in sortie, (code, sortie.strip()[-200:]))
log = os.path.join(partager.DERNIERE_SAUVEGARDE['dossier'], 'sauvegarde.log')
verifie('le detail est dans sauvegarde.log', os.path.isfile(log) and 'ILLISIBLE' in open(log, encoding='utf-8').read())
ecrire('videos/serie-b/bibliotheque.json', {"version": 1, "serie": "serie-b"})
code, _ = lancer()
verifie('tout va bien: code 0', code == 0, code)
d = partager.DERNIERE_SAUVEGARDE['dossier']
verifie('contenu.json (empreintes) et la marque complet', os.path.isfile(os.path.join(d, 'contenu.json')) and os.path.isfile(os.path.join(d, 'complet')))
avant = sorted(os.listdir(os.path.join(T, partager.SAUVEGARDES)))
code, _ = lancer()
verifie('rien de change: pas de dossier de plus', sorted(os.listdir(os.path.join(T, partager.SAUVEGARDES))) == avant and partager.DERNIERE_SAUVEGARDE['dossier'] == d)
verifie('la copie se verifie intacte', sauvegarder.verifier_copie(d) == [])
ecrire('videos/serie-b/bibliotheque.json', {"version": 1, "serie": "serie-b", "notes": {"e%d.mp4" % i: 7 for i in range(400)}})
lancer()
ecrire('videos/serie-b/bibliotheque.json', {"version": 1, "serie": "serie-b"})
lancer()
verifie('une fiche videe se signale (bien plus petite qu\'avant)', any('serie-b' in r for r in partager.DERNIERE_SAUVEGARDE['retrecies']),
        partager.DERNIERE_SAUVEGARDE['retrecies'])

print('2. la rotation garde aussi une copie par semaine')
noms = ['2026-%02d-%02d_10-00-00-000' % (m, j) for m in range(6, 13) for j in (1, 8, 15, 22)] + \
       ['2026-12-18_%02d-00-00-000' % h for h in range(24)]
garde = partager.a_garder(noms, recentes=10, semaines=13)
verifie('les 10 dernieres', set(sorted(noms)[-10:]) <= garde)
verifie('et une par semaine plus loin (13 semaines)', len(garde - set(sorted(noms)[-10:])) >= 11, len(garde))
verifie('rien d\'avant ces 13 semaines', '2026-06-01_10-00-00-000' not in garde)

print('3. --vers: hors du disque, edits, lectures et pistes en increment')
code, sortie = lancer('--vers', DEST, '--edits', '--lectures', '--pistes')
verifie('code 0', code == 0, sortie.strip()[-300:])
verifie('les edits', os.path.isfile(os.path.join(DEST, 'edits', 'videos', 'serie-a', 'edits', 'e1.mp4')))
verifie('les scans', os.path.isfile(os.path.join(DEST, 'lectures', 'videos', 'manga', 'tome-1', 'chapitre-1', '001.png')))
verifie('les sous-titres', os.path.isfile(os.path.join(DEST, 'pistes', 'videos', 'serie-a', 'saison1', 'sous-titres', 'serie-a_1.fr.vtt')))
verifie('pas les episodes', not any(f.endswith('serie-a_1.mp4') for _, _, fs in os.walk(DEST) for f in fs))
copie = os.path.join(DEST, 'sauvegardes', os.path.basename(partager.DERNIERE_SAUVEGARDE['dossier']))
verifie('la sauvegarde du jour est hors disque, meme sans changement', os.path.isfile(os.path.join(copie, 'complet')), copie)
hd = json.load(open(os.path.join(T, partager.SAUVEGARDES, 'derniere-hors-disque.json'), encoding='utf-8'))
verifie('derniere-hors-disque.json: reussie', hd.get('resultat') == 'ok' and hd.get('reussie'), hd)
verifie('le partage la voit', partager.etat_hors_disque()[0] is not None and partager.etat_hors_disque()[0] < 1)
fiche_copie = os.path.join(copie, 'videos', 'serie-a', 'bibliotheque.json')
open(fiche_copie, 'a').write(' ')
verifie('une copie abimee est reperee', any('serie-a' in e for e in sauvegarder.verifier_copie(copie)), sauvegarder.verifier_copie(copie))
code, sortie = lancer('--lister')
verifie('--lister', code == 0 and 'complete' in sortie and 'Hors disque : il y a' in sortie, sortie.strip()[-200:])
code, sortie = lancer('--vers', DEST, '--lectures')
verifie('le second passage ne recopie rien', 'dont 0 copie' in sortie, sortie.strip()[-120:])

print('4. restaurer: montrer d\'abord, puis remettre')
sauve = partager.DERNIERE_SAUVEGARDE['dossier']
ecrire('videos/serie-a/bibliotheque.json', {"version": 1, "serie": "serie-a"})          # la note a disparu
os.rename(os.path.join(T, 'videos', 'serie-b'), os.path.join(T, 'videos', 'serie-b2'))
code, sortie = lancer('--restaurer', sauve, '--essai')
fiche = json.load(open(os.path.join(T, 'videos', 'serie-a', 'bibliotheque.json'), encoding='utf-8'))
verifie('--essai liste ce qui differe, sans rien toucher', code == 0 and 'differe' in sortie and 'notes' not in fiche, sortie.strip())
verifie('une serie renommee est signalee', 'serie-b' in sortie and "n'existe plus" in sortie)
avant = set(os.listdir(os.path.join(T, partager.SAUVEGARDES)))
code, sortie = lancer('--restaurer', sauve)
fiche = json.load(open(os.path.join(T, 'videos', 'serie-a', 'bibliotheque.json'), encoding='utf-8'))
verifie('la fiche est remise', code == 0 and fiche.get('notes') == {"x.mp4": 8}, sortie.strip()[-200:])
verifie('apres une sauvegarde de l\'etat d\'avant', len(set(os.listdir(os.path.join(T, partager.SAUVEGARDES))) - avant) == 1)
code, sortie = lancer('--restaurer', sauve, '--essai')
verifie('relancee: rien a remettre', 'Rien a remettre' in sortie, sortie.strip())

shutil.rmtree(T, ignore_errors=True); shutil.rmtree(DEST, ignore_errors=True)
print()
print('TOUT EST BON' if ok else 'DES ECHECS')
sys.exit(0 if ok else 1)
