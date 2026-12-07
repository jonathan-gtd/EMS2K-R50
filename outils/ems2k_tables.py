"""Catalogue des tables d'une image EMS2000 (512 Ko), retrouvé à partir du code C167.

Principe (relevé sur les lectures de référence, voir data/docs/structure-des-tables.md) :

- Le code charge une table dans deux registres, décalage puis page de 16 Ko :
  `MOV Rn,#décalage` (E6 Fn) puis `MOV Rn+1,#page` (E6 Fn+1), page 0x1C à 0x1F
  (0x70000 à 0x7FFFF), puis appelle une routine du segment 0x0A (`CALLS 0x0A,routine`).
- Routines d'axe : elles cherchent la valeur d'entrée dans un axe et mémorisent la position.
  Deux axes courants : A (0x2170 octets, 0x2224 mots) et B (0x2112 octets, 0x21C6 mots).
  Un axe = un octet de compte n, puis n valeurs croissantes ; en mots, un octet de bourrage
  avant les valeurs (alignées sur un mot).
- Routines de table, qui lisent la ou les dernières positions d'axe :
  0x2380 courbe d'octets sur A, 0x2342 courbe de mots sur A,
  0x23BE carte d'octets A×B, 0x2278 carte de mots A×B.
  Les cartes sont rangées ligne par ligne : nA lignes de nB valeurs (B varie le plus vite).
- Les autres routines (0x256C, 0x24E6, 0x2526, 0x2558, 0x2538, 0x25A4, 0x248C, 0x24C4) ne
  sont pas encore décrites : leurs tables sont listées avec le type « autre ».
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

TAILLE = 0x80000
AXE_A = {0x2170: 1, 0x2224: 2}
AXE_B = {0x2112: 1, 0x21C6: 2}
TABLES = {
    0x2380: ("courbe", 1),
    0x2342: ("courbe", 2),
    0x23BE: ("carte", 1),
    0x2278: ("carte", 2),
}


@dataclass(frozen=True)
class Axe:
    adresse: int
    largeur: int  # 1 octet, 2 mots

    def compte(self, img: bytes) -> int:
        return img[self.adresse]

    def debut_valeurs(self) -> int:
        if self.largeur == 1:
            return self.adresse + 1
        return self.adresse + 2 if self.adresse % 2 == 0 else self.adresse + 1

    def valeurs(self, img: bytes) -> list[int]:
        n, d = self.compte(img), self.debut_valeurs()
        if self.largeur == 1:
            return list(img[d:d + n])
        return [struct.unpack_from("<H", img, d + 2 * k)[0] for k in range(n)]


@dataclass
class Table:
    adresse: int
    routine: int | None
    code: int  # adresse de l'appel dans l'image
    a: Axe | None = None
    b: Axe | None = None
    appels: list[int] = field(default_factory=list)

    @property
    def genre(self) -> str:
        return TABLES.get(self.routine, ("autre", 0))[0]

    @property
    def largeur(self) -> int:
        return TABLES.get(self.routine, ("autre", 0))[1]

    def dims(self, img: bytes) -> tuple[int, int]:
        if self.genre == "courbe" and self.a:
            return (self.a.compte(img), 1)
        if self.genre == "carte" and self.a and self.b:
            return (self.a.compte(img), self.b.compte(img))
        return (0, 0)

    def taille(self, img: bytes) -> int:
        r, c = self.dims(img)
        return r * c * self.largeur


def references(img: bytes) -> list[tuple[int, int, tuple[int, int] | None]]:
    """(adresse de l'appel, adresse de la table, (segment, routine) appelée)."""
    out = []
    n = len(img)
    for i in range(0, n - 8, 2):
        if img[i] != 0xE6 or (img[i + 1] & 0xF0) != 0xF0:
            continue
        reg = img[i + 1] & 0x0F
        dec = struct.unpack_from("<H", img, i + 2)[0]
        for k in (4, 8):
            j = i + k
            if j + 4 > n or img[j] != 0xE6 or img[j + 1] != 0xF0 | (reg + 1):
                continue
            page = struct.unpack_from("<H", img, j + 2)[0]
            if not 0x1C <= page <= 0x1F:
                continue
            appel = None
            for c in range(j + 4, min(n - 4, j + 40), 2):
                if img[c] == 0xDA:  # CALLS seg,adresse
                    appel = (img[c + 1], struct.unpack_from("<H", img, c + 2)[0])
                    break
            out.append((i, page * 0x4000 + (dec & 0x3FFF), appel))
            break
    return sorted(out)


CONNUES = (*AXE_A, *AXE_B, *TABLES)


def decalage_routines(img: bytes) -> int:
    """Décalage des routines du segment 0x0A par rapport aux adresses ci-dessus (0 pour les
    logiciels 740904003, +0x2F0 pour 740A08003EHM2 de la Mini). Pris là où les huit routines
    connues reçoivent ensemble le plus d'appels (CALLS 0x0A,routine)."""
    appels: dict[int, int] = {}
    for i in range(0, len(img) - 4, 2):
        if img[i] == 0xDA and img[i + 1] == 0x0A:
            r = struct.unpack_from("<H", img, i + 2)[0]
            appels[r] = appels.get(r, 0) + 1

    def score(d: int) -> int:
        n = [appels.get(r + d, 0) for r in CONNUES]
        return sum(n) if all(n) else 0

    meilleur = max(range(-0x1000, 0x1000, 2), key=score)
    if score(meilleur) == 0:
        raise ValueError("routines de table du segment 0x0A introuvables")
    return meilleur


def catalogue(img: bytes) -> list[Table]:
    """Toutes les tables appelées, dans l'ordre du code, avec leurs axes courants. Les routines
    sont ramenées aux adresses de référence (decalage_routines)."""
    if len(img) != TAILLE:
        raise ValueError(f"image de {len(img)} octets, 512 Ko attendus")
    dec = decalage_routines(img)
    tables: list[Table] = []
    a = b = None
    precedent = -(1 << 30)
    for code, adresse, appel in references(img):
        if code - precedent > 400:  # autre fonction : on oublie les axes
            a = b = None
        precedent = code
        routine = appel[1] - dec if appel and appel[0] == 0x0A else None
        if routine in AXE_A:
            a = Axe(adresse, AXE_A[routine])
        elif routine in AXE_B:
            b = Axe(adresse, AXE_B[routine])
        else:
            tables.append(Table(adresse, routine, code, a, b))
    return tables


def acces_directs(img: bytes, adresse: int) -> list[int]:
    """Accès directs à une constante de la page 0x70000 (DPP0 = 0x1C) : MOV Rw,mem (F2 Fn)."""
    if not 0x70000 <= adresse < 0x74000:
        return []
    cible = struct.pack("<H", adresse - 0x70000)
    out, i = [], img.find(cible)
    while i >= 0:
        if i >= 2 and img[i - 2] in (0xF2, 0xF3) and (img[i - 1] & 0xF0) == 0xF0:
            out.append(i - 2)
        i = img.find(cible, i + 1)
    return out
