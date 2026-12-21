# -*- coding: utf-8 -*-
"""Un QR code, sans rien installer: pour que le lien du partage se scanne
depuis la console, telephone pointe sur l'ecran.

Mode octets, correction M (15 %), versions 1 a 10 (jusqu'a 213 octets: un
lien trycloudflare en fait une soixantaine). L'algorithme suit la norme
ISO/IEC 18004 comme la decrit qrcodegen de Project Nayuki (MIT) — les tables
et les etapes sont les siennes, reduites a ce qu'il faut ici.

    modules("https://...")   -> liste de lignes de booleens (True = noir)
    lignes_console(...)      -> le dessin en demi-blocs, deux modules par ligne
"""

# par version (index 0 inutilise), correction M
_ECC_PAR_BLOC = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]
_NB_BLOCS = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]
_FORMAT_M = 0                       # bits de format du niveau M
_MASQUES = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _bit(x, i):
    return (x >> i) & 1 != 0


def _modules_bruts(ver):
    n = (16 * ver + 128) * ver + 64
    if ver >= 2:
        na = ver // 7 + 2
        n -= (25 * na - 10) * na - 55
        if ver >= 7:
            n -= 36
    return n


def _octets_donnees(ver):
    return _modules_bruts(ver) // 8 - _ECC_PAR_BLOC[ver] * _NB_BLOCS[ver]


def _mul(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _diviseur(degre):
    r = [0] * (degre - 1) + [1]
    racine = 1
    for _ in range(degre):
        for j in range(degre):
            r[j] = _mul(r[j], racine)
            if j + 1 < degre:
                r[j] ^= r[j + 1]
        racine = _mul(racine, 0x02)
    return r


def _reste(donnees, diviseur):
    r = [0] * len(diviseur)
    for b in donnees:
        f = b ^ r.pop(0)
        r.append(0)
        for i, c in enumerate(diviseur):
            r[i] ^= _mul(c, f)
    return r


def _avec_correction(donnees, ver):
    nb, ecc = _NB_BLOCS[ver], _ECC_PAR_BLOC[ver]
    bruts = _modules_bruts(ver) // 8
    courts = nb - bruts % nb
    long_court = bruts // nb
    div = _diviseur(ecc)
    blocs, k = [], 0
    for i in range(nb):
        d = donnees[k:k + long_court - ecc + (0 if i < courts else 1)]
        k += len(d)
        e = _reste(d, div)
        if i < courts:
            d = d + [0]
        blocs.append(d + e)
    out = []
    for i in range(len(blocs[0])):
        for j, b in enumerate(blocs):
            if i != long_court - ecc or j >= courts:
                out.append(b[i])
    return out


def _alignements(ver, taille):
    if ver == 1:
        return []
    na = ver // 7 + 2
    pas = (ver * 8 + na * 3 + 5) // (na * 4 - 4) * 2
    return list(reversed([taille - 7 - i * pas for i in range(na - 1)] + [6]))


class _Grille:
    def __init__(self, ver):
        self.ver = ver
        self.n = ver * 4 + 17
        self.m = [[False] * self.n for _ in range(self.n)]
        self.fonction = [[False] * self.n for _ in range(self.n)]

    def poser(self, x, y, noir):
        self.m[y][x] = noir
        self.fonction[y][x] = True

    def motifs(self):
        n = self.n
        for i in range(n):
            self.poser(6, i, i % 2 == 0)
            self.poser(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.poser(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = _alignements(self.ver, n)
        na = len(pos)
        for i in range(na):
            for j in range(na):
                if (i, j) in ((0, 0), (0, na - 1), (na - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.poser(pos[i] + dx, pos[j] + dy, max(abs(dx), abs(dy)) != 1)
        self.format(0)
        if self.ver >= 7:
            r = self.ver
            for _ in range(12):
                r = (r << 1) ^ ((r >> 11) * 0x1F25)
            bits = self.ver << 12 | r
            for i in range(18):
                b = _bit(bits, i)
                a, c = n - 11 + i % 3, i // 3
                self.poser(a, c, b)
                self.poser(c, a, b)

    def format(self, masque):
        n = self.n
        d = _FORMAT_M << 3 | masque
        r = d
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        bits = (d << 10 | r) ^ 0x5412
        for i in range(6):
            self.poser(8, i, _bit(bits, i))
        self.poser(8, 7, _bit(bits, 6))
        self.poser(8, 8, _bit(bits, 7))
        self.poser(7, 8, _bit(bits, 8))
        for i in range(9, 15):
            self.poser(14 - i, 8, _bit(bits, i))
        for i in range(8):
            self.poser(n - 1 - i, 8, _bit(bits, i))
        for i in range(8, 15):
            self.poser(8, n - 15 + i, _bit(bits, i))
        self.poser(8, n - 8, True)

    def remplir(self, octets):
        n, i, droite = self.n, 0, self.n - 1
        while droite >= 1:
            if droite == 6:
                droite = 5
            for v in range(n):
                for j in range(2):
                    x = droite - j
                    monte = ((droite + 1) & 2) == 0
                    y = n - 1 - v if monte else v
                    if not self.fonction[y][x] and i < len(octets) * 8:
                        self.m[y][x] = _bit(octets[i >> 3], 7 - (i & 7))
                        i += 1
            droite -= 2

    def masquer(self, k):
        f = _MASQUES[k]
        for y in range(self.n):
            for x in range(self.n):
                if not self.fonction[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]

    def penalite(self):
        """Les quatre regles de la norme: longues suites, carres, faux
        reperes, desequilibre noir/blanc. Le masque le moins penalise se lit
        le mieux."""
        n, m, p = self.n, self.m, 0
        lignes = [m[y] for y in range(n)] + [[m[y][x] for y in range(n)] for x in range(n)]
        motif = (True, False, True, True, True, False, True)
        for l in lignes:
            suite, prec = 0, None
            for c in l:
                if c == prec:
                    suite += 1
                else:
                    if suite >= 5:
                        p += 3 + suite - 5
                    suite, prec = 1, c
            if suite >= 5:
                p += 3 + suite - 5
            for i in range(n - 6):
                if tuple(l[i:i + 7]) == motif:
                    avant = l[max(0, i - 4):i]
                    apres = l[i + 7:i + 11]
                    if (i < 4 or not any(avant)) or (i + 11 > n or not any(apres)):
                        p += 40
        for y in range(n - 1):
            for x in range(n - 1):
                c = m[y][x]
                if c == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    p += 3
        noirs = sum(sum(r) for r in m)
        total = n * n
        k = (abs(noirs * 20 - total * 10) + total - 1) // total - 1
        return p + max(0, k) * 10


def modules(texte):
    """La grille du QR code de ce texte. ValueError s'il est trop long."""
    donnees = texte.encode("utf-8")
    for ver in range(1, len(_NB_BLOCS)):
        compte = 8 if ver < 10 else 16
        capacite = _octets_donnees(ver) * 8
        if 4 + compte + 8 * len(donnees) <= capacite:
            break
    else:
        raise ValueError("trop long pour un QR code de version 10")
    bits = []

    def ajouter(val, n):
        bits.extend((val >> i) & 1 for i in reversed(range(n)))
    ajouter(0b0100, 4)
    ajouter(len(donnees), compte)
    for b in donnees:
        ajouter(b, 8)
    ajouter(0, min(4, capacite - len(bits)))
    ajouter(0, (-len(bits)) % 8)
    octets = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    bourrage = 0xEC
    while len(octets) < capacite // 8:
        octets.append(bourrage)
        bourrage ^= 0xEC ^ 0x11
    tout = _avec_correction(octets, ver)

    meilleur = None
    for k in range(8):
        g = _Grille(ver)
        g.motifs()
        g.remplir(tout)
        g.masquer(k)
        g.format(k)
        p = g.penalite()
        if meilleur is None or p < meilleur[0]:
            meilleur = (p, g)
    return meilleur[1].m


def lignes_console(texte, marge=4):
    """Le QR code en demi-blocs: chaque caractere porte deux modules l'un
    sur l'autre, ce qui le rend carre dans une police de console. Noir sur
    blanc, marge blanche de 4 modules (la norme): c'est ce que les telephones lisent le
    mieux, quel que soit le fond de la fenetre."""
    m = modules(texte)
    n = len(m) + 2 * marge
    blanc = [False] * n
    grille = [blanc] * marge + [[False] * marge + r + [False] * marge for r in m] + [blanc] * marge
    if len(grille) % 2:
        grille.append(blanc)
    out = []
    for y in range(0, len(grille), 2):
        haut, bas = grille[y], grille[y + 1]
        out.append("".join("█" if a and b else "▀" if a else "▄" if b else " " for a, b in zip(haut, bas)))
    return out
