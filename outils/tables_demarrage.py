"""Tables du carburant au démarrage et à froid de l'EMS2000, retrouvées par signature de code.

Les tables de démarrage ne sont pas toutes lues par les routines d'axe et de table classiques :
certaines passent par un descripteur (12 octets : données, axe X, axe Y, chacun en décalage +
page) ou par les routines « par paliers » (0x256C, 0x25A4…). Ce script repère, dans le code
de la lecture de référence 740904003EHA5, l'instruction qui désigne chaque table, en tire une
signature (suite des codes d'instruction et des registres autour, adresses masquées), puis
cherche la même signature dans une autre lecture pour y lire l'adresse de la même table.

Usage : python -I outils/tables_demarrage.py <référence EHA5> <lecture> [<lecture>…]
Ne lit que les fichiers, n'écrit rien. Méthode : data/docs/structure-des-tables.md.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import c167  # noqa: E402
from ems2k_tables import decalage_routines  # noqa: E402

DEBUT_CODE, FIN_CODE = 0x10000, 0x70000
AVANT, APRES = 12, 4

# (nom, adresse de l'instruction dans EHA5, genre)
#  genre « table » : MOV R12,#décalage puis MOV R13,#page → adresse de la table
#  genre « desc »  : MOV R12,#descripteur (page DPP1) → données et axes du descripteur
#  genre « const » : instruction lisant une constante de la calibration
REPERES = [
    ("lancement, axe température d'eau", 0x51508, "table"),
    ("lancement, courbe principale", 0x51518, "table"),
    ("lancement, courbe A (bit 3B.3)", 0x515CE, "table"),
    ("lancement, courbe B", 0x515E2, "table"),
    ("lancement, courbe C (bit 09.1)", 0x51646, "table"),
    ("lancement, courbe D", 0x51658, "table"),
    ("après-démarrage, axe air d'admission", 0x50D26, "table"),
    ("après-démarrage, axe température d'eau", 0x50D36, "table"),
    ("après-démarrage, amplitude, boîte auto", 0x50D4A, "table"),
    ("après-démarrage, amplitude, boîte manuelle", 0x50D5C, "table"),
    ("après-démarrage, axe compteur", 0x50D84, "table"),
    ("après-démarrage, décroissance auto (bit 37.9)", 0x50DAC, "table"),
    ("après-démarrage, décroissance auto", 0x50DCA, "table"),
    ("après-démarrage, décroissance manuelle (bit 37.9)", 0x50DEC, "table"),
    ("après-démarrage, décroissance manuelle", 0x50E0A, "table"),
    ("mise en température 1 (E532)", 0x50FE6, "desc"),
    ("mise en température 2 (E530)", 0x51030, "desc"),
    ("mise en température 1, seuil d'eau", 0x50FC8, "const"),
    ("mise en température 2, seuil d'eau", 0x51012, "const"),
    ("pleine charge, carte", 0x50EA2, "desc"),
    ("pleine charge, pas de montée", 0x50EFC, "const"),
    ("pleine charge, plafond", 0x50EC8, "const"),
    ("carburant principal (remplissage), carte", 0x57088, "table"),
    ("constante d'injecteur", 0x5709E, "const"),
    ("temps d'injection minimal", 0x50BA0, "const"),
    ("temps morts", 0x568B0, "table"),
    ("adaptation lambda, borne haute 1", 0x401D4, "const"),
    ("adaptation lambda, borne basse 1", 0x401E2, "const"),
    ("adaptation lambda, borne haute 2", 0x401F2, "const"),
    ("adaptation lambda, borne basse 2", 0x40200, "const"),
    ("adaptation lambda, seuil d'eau", 0x4016E, "const"),
]

MASQUE_B1 = {0x8A, 0x9A, 0xAA, 0xBA, 0xBB} | {cc << 4 | 0xD for cc in range(16)} | {
    cc << 4 | 0xE for cc in range(16)} | {cc << 4 | 0xF for cc in range(16)}


def instructions(img: bytes, debut: int = DEBUT_CODE, fin: int = FIN_CODE):
    """Décodage linéaire (adresse, code, octet 1, mot) ; se resynchronise de lui-même. Les appels
    de la bibliothèque du segment 0x0A sont ramenés aux adresses de référence (le logiciel
    740A08003EHM2 de la Mini les a tous 0x2F0 plus loin)."""
    dec = decalage_routines(img)
    pc = debut
    out = []
    while pc < fin - 4:
        op = img[pc]
        n = c167.longueur(op)
        w = struct.unpack_from("<H", img, pc + 2)[0] if n == 4 else 0
        if op == 0xDA and img[pc + 1] == 0x0A:
            w = (w - dec) & 0xFFFF
        out.append((pc, op, img[pc + 1], w))
        pc += n
    return out


def cle(ins) -> tuple:
    _, op, b1, w = ins
    if op in MASQUE_B1:
        b1 = 0
    if op == 0xDA:  # CALLS : routine de la bibliothèque, ramenée aux adresses de référence
        return (op, b1, w)
    return (op, b1)


def signature(liste, i, avant=AVANT, apres=APRES):
    return tuple(cle(x) for x in liste[i - avant:i + apres + 1])


def index(liste):
    return {ins[0]: k for k, ins in enumerate(liste)}


def operande(img, liste, k, genre):
    pc, op, b1, w = liste[k]
    if genre == "table":
        dec = w
        _, op2, b12, page = liste[k + 1]
        if op2 != 0xE6 or not 0x1C <= page <= 0x1F:
            return None
        return {"adresse": page * 0x4000 + (dec & 0x3FFF)}
    if genre == "desc":
        f = 0x10000 + (w & 0x3FFF)  # DPP1 = 0x24 : 0x90000, soit 0x10000 dans l'image
        mots = struct.unpack_from("<6H", img, f)
        adr = [mots[2 * j + 1] * 0x4000 + (mots[2 * j] & 0x3FFF) for j in range(3)]
        return {"descripteur": 0x90000 + (w & 0x3FFF), "donnees": adr[0], "axe_x": adr[1], "axe_y": adr[2]}
    if genre == "const":
        return {"adresse": 0x1C * 0x4000 + (w & 0x3FFF)}
    return None


def cle_large(ins) -> tuple:
    """Comme cle, sans la routine appelée (une routine hors de la bibliothèque peut bouger) ni le
    numéro de bit des BCLR/BSET (nE, nF : un autre indicateur, même structure)."""
    _, op, b1, _ = ins
    if op & 0x0F in (0x0E, 0x0F):
        return (op & 0x0F, 0)
    return (op, 0 if op in MASQUE_B1 else b1)


def retrouver(ref: bytes, img: bytes):
    lr, li = instructions(ref), instructions(img)
    ir = index(lr)
    fenetres = [(AVANT, APRES), (6, 2)]  # la plus longue d'abord ; la courte seulement si unique
    tables = []
    for av, ap in fenetres:
        t = {}
        for k in range(av, len(li) - ap - 1):
            t.setdefault(signature(li, k, av, ap), []).append(k)
        tables.append(t)
    trouves: dict[int, int] = {}  # indice dans la référence -> indice dans la cible
    attente = []
    for nom, code, genre in REPERES:
        k = ir.get(code)
        if k is None:
            attente.append((nom, None, genre, "repère absent de la référence"))
            continue
        for (av, ap), t in zip(fenetres, tables):
            cands = t.get(signature(lr, k, av, ap), [])
            if len(cands) == 1:
                trouves[k] = cands[0]
                attente.append((nom, k, genre, f"fenêtre {av}+{ap}"))
                break
        else:
            attente.append((nom, k, genre, None))

    # dernier recours : signature courte sans les routines appelées, et la correspondance la plus
    # proche de l'endroit attendu d'après le repère trouvé le plus proche dans la référence
    large = {}
    for k in range(6, len(li) - 3):
        large.setdefault(tuple(cle_large(x) for x in li[k - 6:k + 3]), []).append(k)
    res = []
    for nom, k, genre, note in attente:
        if k is None:
            res.append((nom, None, note))
            continue
        if note is None:
            cands = large.get(tuple(cle_large(x) for x in lr[k - 6:k + 3]), [])
            voisin = min(trouves, key=lambda v: abs(v - k), default=None)
            if voisin is not None and cands:
                attendu = trouves[voisin] + (k - voisin)
                ecarts = sorted((abs(c - attendu), c) for c in cands)
                if ecarts[0][0] <= 8 and (len(ecarts) == 1 or ecarts[1][0] > ecarts[0][0]):
                    trouves[k] = ecarts[0][1]
                    note = f"fenêtre 6+2 sans routines, à {ecarts[0][0]} instructions de l'endroit attendu"
            if note is None:
                res.append((nom, None, "pas de correspondance unique"))
                continue
        k2 = trouves[k]
        res.append((nom, operande(img, li, k2, genre), f"code 0x{li[k2][0]:05X}, {note}"))
    return res


def logiciel(img: bytes) -> str:
    import re
    m = re.search(rb"7[04][0-9A-F]{7}[A-Z]{3,4}[0-9]", img)
    return m.group().decode() if m else "?"


if __name__ == "__main__":
    ref = Path(sys.argv[1]).read_bytes()
    for chemin in sys.argv[2:]:
        img = Path(chemin).read_bytes()
        print(f"== {logiciel(img)}")
        for nom, op, note in retrouver(ref, img):
            if op is None:
                print(f"  {nom:52} -- {note}")
            else:
                txt = ", ".join(f"{k} 0x{v:05X}" for k, v in op.items())
                print(f"  {nom:52} {txt}  ({note})")
