# -*- coding: utf-8 -*-
"""La recherche dans les dialogues, cote partage.

Tape une replique, tu tombes sur la scene a la seconde pres. Par le lien, la
page ne va pas telecharger tous les sous-titres de la bibliotheque (des
dizaines de Mo a travers le tunnel) : elle demande au partage, qui les lit
ici une fois, les garde en memoire et y cherche.

    GET /__repliques?q=je+suis+ton+pere&langue=fr

Les fichiers sont ceux de l'index (sous-titres/*.vtt, .srt, .ass). Ils ne
sont lus qu'a la premiere recherche dans une langue, puis relus seulement
s'ils ont change. La page fait la meme chose de son cote quand elle lit le
dossier elle-meme (js/20-dialogues.js) : memes regles de decoupe et de
recherche, pour les memes resultats.
"""
import bisect
import os
import re
import threading
import unicodedata

EXTENSIONS = {"vtt", "srt", "ass", "ssa"}
LANGUE = re.compile(r"^(.+)\.([A-Za-z]{2,3}\d?(?:-[A-Za-z]{2,4})?)$")
TEMPS = re.compile(r"^\s*((?:\d+:)?\d{1,2}:\d{1,2}(?:[.,]\d{1,3})?)\s*-->\s*((?:\d+:)?\d{1,2}:\d{1,2}(?:[.,]\d{1,3})?)")
UN_TEMPS = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?$")
BALISE = re.compile(r"<[^>]*>")
ASS_BLOC = re.compile(r"\{[^}]*\}")
ASS_DESSIN = re.compile(r"\{[^}]*\\p[1-9]")
LIMITE = 300                 # au-dela, la recherche est trop vague pour etre utile
LANGUES_GARDEES = 4          # les sous-titres lus de 4 langues au plus restent en memoire
LONGUEUR_MAX = 120


def lire_temps(s):
    m = UN_TEMPS.match(str(s).strip())
    if not m:
        return None
    h, mi, se, frac = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + (float("0." + frac) if frac else 0.0)


def texte_nu(t):
    t = BALISE.sub("", t).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return " ".join(t.split())


def normaliser(t):
    """Comme normaliserTexte dans la page: sans accents, minuscules, que des
    lettres et des chiffres separes par une espace."""
    t = unicodedata.normalize("NFD", str(t))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def decoder(brut):
    """Les sous-titres arrivent en UTF-8, parfois en UTF-16 (ASS) ou en
    Windows-1252 (vieux SRT)."""
    if brut.startswith((b"\xff\xfe", b"\xfe\xff")):
        return brut.decode("utf-16", "replace")
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252", "replace")


def repliques_de(texte, ext):
    """[(debut, texte)] d'un fichier, dans l'ordre."""
    # « \r\r\n » (un fichier passe deux fois par Windows) compte pour un seul retour
    brut = re.sub(r"\r+\n|\r", "\n", texte.lstrip("\ufeff"))
    out = []
    if ext in ("ass", "ssa"):
        dans, cols = False, None
        for ligne in brut.split("\n"):
            l = ligne.strip()
            if l.startswith("[") and l.endswith("]"):
                dans = l.lower() == "[events]"
                continue
            if not dans:
                continue
            bas = l.lower()
            if bas.startswith("format:"):
                cols = [c.strip().lower() for c in l.split(":", 1)[1].split(",")]
                continue
            if not bas.startswith("dialogue:"):
                continue
            c = cols or ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
            champs = l.split(":", 1)[1].split(",")
            if "text" not in c or len(champs) < len(c):
                continue
            tx = ",".join(champs[c.index("text"):])
            if ASS_DESSIN.search(tx):
                continue
            debut = lire_temps(champs[c.index("start")]) if "start" in c else None
            t = " ".join(ASS_BLOC.sub("", tx).replace("\\N", " ").replace("\\n", " ").replace("\\h", " ").split())
            if debut is not None and t:
                out.append((debut, t))
        out.sort(key=lambda r: r[0])
        return out
    for bloc in re.split(r"\n[ \t]*\n", brut):
        lignes = bloc.split("\n")
        for i, l in enumerate(lignes):
            m = TEMPS.match(l)
            if m:
                debut = lire_temps(m.group(1))
                t = texte_nu(ASS_BLOC.sub("", " ".join(lignes[i + 1:])))
                if debut is not None and t:
                    out.append((debut, t))
                break
    return out


def langue_de(rel):
    """« serie/saison1/sous-titres/serie_3.fr2.vtt » -> « fr » (la langue de
    base: fr2, la piste des passages forces, compte avec fr)."""
    nom = rel.rsplit("/", 1)[-1]
    base = nom.rsplit(".", 1)[0]
    m = LANGUE.match(base)
    if not m:
        return "und"
    return re.sub(r"\d+$", "", m.group(2).lower()).split("-")[0]


class _Fichier:
    __slots__ = ("cle", "debuts", "textes", "joint", "bornes")

    def __init__(self, cle, repliques):
        self.cle = cle
        self.debuts = [d for d, _ in repliques]
        self.textes = [t for _, t in repliques]
        normes = [normaliser(t) for t in self.textes]
        # une seule chaine par fichier: str.find (en C) au lieu d'une boucle Python par replique
        self.joint = "\n" + "\n".join(normes) + "\n"
        self.bornes, pos = [], 1
        for n in normes:
            self.bornes.append(pos)
            pos += len(n) + 1


class Repliques:
    """Les sous-titres lus, par chemin. `racine`: le dossier des videos;
    `lister`: une fonction qui rend les chemins des sous-titres de l'index."""

    def __init__(self, racine, lister):
        self.racine = racine
        self.lister = lister
        self.fichiers = {}
        self.langues = []            # les plus recemment cherchees a la fin
        self.verrou = threading.Lock()

    def _garder(self, langue):
        """Un invite qui passe toutes les langues une a une ne charge pas
        tous les sous-titres de la bibliotheque en memoire: au-dela de
        LANGUES_GARDEES, la langue cherchee il y a le plus longtemps part."""
        if langue in self.langues:
            self.langues.remove(langue)
        self.langues.append(langue)
        while len(self.langues) > LANGUES_GARDEES:
            vieille = self.langues.pop(0)
            for rel in [r for r in self.fichiers if langue_de(r) == vieille]:
                del self.fichiers[rel]

    def _a_jour(self, langue):
        vus = set()
        for rel in self.lister():
            if rel.rsplit(".", 1)[-1].lower() not in EXTENSIONS or langue_de(rel) != langue:
                continue
            vus.add(rel)
            chemin = os.path.join(self.racine, *rel.split("/"))
            try:
                st = os.stat(chemin)
            except OSError:
                continue
            cle = (st.st_mtime_ns, st.st_size)
            deja = self.fichiers.get(rel)
            if deja and deja.cle == cle:
                continue
            try:
                with open(chemin, "rb") as f:
                    texte = decoder(f.read())
            except OSError:
                continue
            self.fichiers[rel] = _Fichier(cle, repliques_de(texte, rel.rsplit(".", 1)[-1].lower()))
        for rel in [r for r in self.fichiers if langue_de(r) == langue and r not in vus]:
            del self.fichiers[rel]
        # un .srt et un .vtt du meme episode: le .vtt seul, comme dans le lecteur
        garder = {}
        for rel in vus:
            if rel in self.fichiers:
                base = rel.rsplit(".", 1)[0]
                if base not in garder or rel.endswith(".vtt"):
                    garder[base] = rel
        return sorted(garder.values())

    def chercher(self, q, langue="fr", limite=LIMITE):
        """{"resultats": [{"sub", "t", "texte", "phrase"}], "total", "tronque"}."""
        brut = normaliser(str(q)[:LONGUEUR_MAX])
        jetons = [j for j in brut.split(" ") if len(j) >= 2] or [j for j in brut.split(" ") if j]
        if len(brut) < 3 or not jetons:
            return {"resultats": [], "total": 0, "tronque": False}
        langue = re.sub(r"[^a-z]", "", str(langue).lower())[:3] or "fr"
        with self.verrou:
            self._garder(langue)
            rels = self._a_jour(langue)
            trouves = []
            premier = max(jetons, key=len)          # le plus long: le moins d'occurrences a verifier
            for rel in rels:
                f = self.fichiers[rel]
                vus, pos = set(), f.joint.find(premier)
                while pos >= 0:
                    i = bisect.bisect_right(f.bornes, pos) - 1
                    if i not in vus:
                        vus.add(i)
                        n = " " + f.joint[f.bornes[i]:f.joint.find("\n", f.bornes[i])]
                        if all((" " + j) in n for j in jetons):
                            trouves.append((0 if (" " + brut) in n else 1, rel, f.debuts[i], f.textes[i]))
                    pos = f.joint.find(premier, pos + 1)
        trouves.sort(key=lambda r: r[0])
        total = len(trouves)
        return {"resultats": [{"sub": rel, "t": round(t, 2), "texte": tx, "phrase": not ordre}
                              for ordre, rel, t, tx in trouves[:limite]],
                "total": total, "tronque": total > limite}
