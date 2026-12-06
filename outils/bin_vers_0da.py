#!/usr/bin/env python3
"""Fabrique un fichier de données WinKFP (.0DA) à partir d'une lecture EMS2000 modifiée.

Principe : on ne fabrique pas un .0DA de toutes pièces. On part du .0DA d'origine de BMW pour
le même logiciel (modèle), on garde tout ce qui n'est pas une donnée (en-tête `;;clé:`,
enregistrements d'adresse 02/04, enregistrements propres à BMW de type 0x10, fin 01) et on ne
remplace que les octets des enregistrements de données (type 00) par ceux du BIN modifié, en
recalculant la somme de chaque ligne Intel HEX.

Format observé sur un .0DA BMW (MSV70, data/WinKFP du dépôt MSV70-9PPL921S) :
- en-tête de commentaires `;` (blocs « Austausch-Datei Daten », `;;ZL_System:`, `;;K_File-Name:`…) ;
- Intel HEX : types 00 (données), 01 (fin), 02 (segment, base × 16), 04 (adresse linéaire haute,
  base × 65536), et un type 0x10 propre à BMW, conservé tel quel.
Le .0DA de l'EMS2000 n'a pas encore été vu : ce script refuse tout ce qu'il ne comprend pas.

Correspondance adresses du .0DA → décalage dans le BIN : `--base` (adresse ECU de l'octet 0
du BIN) ou, par défaut, recherche automatique avec la lecture d'origine (`--origine`) : on prend
le décalage pour lequel les données du modèle sont identiques à la lecture d'origine.

Contrôles avant d'écrire :
- le modèle doit correspondre à la lecture d'origine octet pour octet (même logiciel) ;
- toute différence entre lecture d'origine et BIN modifié doit tomber dans les données du
  .0DA, sinon elle ne serait pas programmée : refus ;
- les trois sommes du BIN modifié doivent être justes (lire_flash.sommes) si c'est une image
  complète de 512 Ko.

Usage :
  bin_vers_0da.py --modele ORIGINE.0da --origine lecture_origine.bin --modifie E85_v1.bin --sortie E85_v1.0da
  bin_vers_0da.py --essai lecture.bin          # aller-retour sur un .0DA reconstitué
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Ligne:
    texte: str                 # ligne d'origine, sans fin de ligne
    type: int | None = None    # None = commentaire ou ligne vide
    adresse: int | None = None  # adresse absolue (données seulement)
    donnees: bytes = b""
    adresse16: int = 0


def somme_ligne(octets: bytes) -> int:
    return (-sum(octets)) & 0xFF


def lire_0da(chemin: str) -> list[Ligne]:
    lignes: list[Ligne] = []
    base = 0
    with open(chemin, "r", encoding="latin-1", newline="") as f:
        contenu = f.read().splitlines()
    for n, brut in enumerate(contenu, 1):
        t = brut.strip()
        if not t.startswith(":"):
            lignes.append(Ligne(brut))
            continue
        try:
            octets = bytes.fromhex(t[1:])
        except ValueError:
            raise SystemExit(f"ligne {n} : Intel HEX illisible")
        if len(octets) < 5 or octets[0] != len(octets) - 5:
            raise SystemExit(f"ligne {n} : longueur incohérente")
        if somme_ligne(octets[:-1]) != octets[-1]:
            raise SystemExit(f"ligne {n} : somme de ligne fausse dans le modèle")
        nb, a16, typ, charge = octets[0], int.from_bytes(octets[1:3], "big"), octets[3], octets[4:-1]
        if typ == 0x00:
            lignes.append(Ligne(brut, typ, base + a16, charge, a16))
        elif typ == 0x02:
            base = int.from_bytes(charge, "big") << 4
            lignes.append(Ligne(brut, typ))
        elif typ == 0x04:
            base = int.from_bytes(charge, "big") << 16
            lignes.append(Ligne(brut, typ))
        elif typ in (0x01, 0x10):
            lignes.append(Ligne(brut, typ))
        else:
            raise SystemExit(f"ligne {n} : type d'enregistrement 0x{typ:02X} inconnu, rien n'est fait")
    return lignes


def ligne_donnees(a16: int, charge: bytes) -> str:
    octets = bytes([len(charge)]) + a16.to_bytes(2, "big") + b"\x00" + charge
    return ":" + (octets + bytes([somme_ligne(octets)])).hex().upper()


def trouver_base(lignes: list[Ligne], origine: bytes) -> int:
    donnees = [l for l in lignes if l.type == 0x00 and l.donnees]
    if not donnees:
        raise SystemExit("aucune donnée dans le modèle")
    candidats: dict[int, int] = {}
    premiere = donnees[0]
    pos = origine.find(premiere.donnees)
    while pos >= 0:
        candidats[premiere.adresse - pos] = 0
        pos = origine.find(premiere.donnees, pos + 1)
    for base in list(candidats):
        ok = 0
        for l in donnees:
            o = l.adresse - base
            if 0 <= o and o + len(l.donnees) <= len(origine) and origine[o:o + len(l.donnees)] == l.donnees:
                ok += 1
        candidats[base] = ok
    if not candidats:
        raise SystemExit("le modèle ne se retrouve pas dans la lecture d'origine : logiciel différent ?")
    base, ok = max(candidats.items(), key=lambda kv: kv[1])
    if ok != len(donnees):
        raise SystemExit(f"le modèle ne correspond qu'à {ok}/{len(donnees)} lignes de la lecture d'origine : logiciel différent, rien n'est fait")
    return base


def fabriquer(lignes: list[Ligne], base: int, origine: bytes, modifie: bytes) -> tuple[list[str], int]:
    if len(origine) != len(modifie):
        raise SystemExit("lecture d'origine et BIN modifié de tailles différentes")
    couverts = bytearray(len(modifie))
    sortie: list[str] = []
    changes = 0
    for l in lignes:
        if l.type != 0x00:
            sortie.append(l.texte)
            continue
        o = l.adresse - base
        if o < 0 or o + len(l.donnees) > len(modifie):
            raise SystemExit(f"données du modèle hors du BIN (adresse 0x{l.adresse:X})")
        if origine[o:o + len(l.donnees)] != l.donnees:
            raise SystemExit(f"modèle et lecture d'origine diffèrent à 0x{l.adresse:X}")
        neuf = modifie[o:o + len(l.donnees)]
        changes += sum(1 for a, b in zip(neuf, l.donnees) if a != b)
        for i in range(o, o + len(l.donnees)):
            couverts[i] = 1
        sortie.append(ligne_donnees(l.adresse16, neuf) if neuf != l.donnees else l.texte)
    hors = [i for i in range(len(modifie)) if origine[i] != modifie[i] and not couverts[i]]
    if hors:
        raise SystemExit(f"{len(hors)} octets modifiés hors des données du .0DA (premier à 0x{hors[0]:X}) : ils ne seraient pas programmés, rien n'est fait")
    return sortie, changes


def controler_sommes(img: bytes) -> None:
    if len(img) != 0x80000:
        print("BIN partiel : sommes non contrôlées ici")
        return
    import lire_flash
    s = lire_flash.sommes(img)
    faux = [k for k, (calc, lu) in s.items() if calc != lu]
    if faux:
        raise SystemExit(f"sommes fausses dans le BIN modifié : {', '.join(faux)} — recalculer avant de fabriquer le .0DA")
    print("trois sommes justes")


def essai(chemin_bin: str) -> int:
    """Aller-retour : .0DA reconstitué (calibration 0x70000-0x7FFFF, base inventée) → modification → relecture."""
    import tempfile
    img = open(chemin_bin, "rb").read()
    base_ecu = 0x100000  # inventée pour l'essai
    debut, fin = 0x70000, 0x80000
    lignes = [";==== essai : en-tête reconstitué ====", ";;ZL_System:        EMS2K", ":020000040000FA"]
    haut = None
    for a in range(debut, fin, 32):
        absolu = base_ecu + a
        if absolu >> 16 != haut:
            haut = absolu >> 16
            o = bytes([2, 0, 0, 4]) + haut.to_bytes(2, "big")
            lignes.append(":" + (o + bytes([somme_ligne(o)])).hex().upper())
        lignes.append(ligne_donnees(absolu & 0xFFFF, img[a:a + 32]))
    lignes.append(":00000001FF")
    with tempfile.TemporaryDirectory() as d:
        modele = os.path.join(d, "modele.0da")
        open(modele, "w", encoding="latin-1").write("\r\n".join(lignes) + "\r\n")
        m = lire_0da(modele)
        base = trouver_base(m, img)
        assert base == base_ecu, hex(base)
        mod = bytearray(img)
        mod[0x70100] ^= 0x01
        mod[0x7F000] ^= 0x80
        sortie, n = fabriquer(m, base, img, bytes(mod))
        assert n == 2, n
        out = os.path.join(d, "sortie.0da")
        open(out, "w", encoding="latin-1").write("\r\n".join(sortie) + "\r\n")
        relu = lire_0da(out)
        image = bytearray(img)
        for l in relu:
            if l.type == 0x00:
                image[l.adresse - base:l.adresse - base + len(l.donnees)] = l.donnees
        assert bytes(image) == bytes(mod)
        try:
            mod2 = bytearray(mod)
            mod2[0x1000] ^= 0xFF
            fabriquer(m, base, img, bytes(mod2))
            raise AssertionError("une modification hors données aurait dû être refusée")
        except SystemExit:
            pass
    print("essai : base retrouvée, 2 octets modifiés reportés, relecture identique, modification hors données refusée")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--modele", help=".0DA d'origine BMW du même logiciel")
    ap.add_argument("--origine", help="lecture d'origine (BIN complet ou partiel)")
    ap.add_argument("--modifie", help="BIN modifié, sommes déjà recalculées")
    ap.add_argument("--sortie", help=".0DA à écrire")
    ap.add_argument("--base", type=lambda s: int(s, 0), help="adresse ECU de l'octet 0 du BIN (sinon trouvée)")
    ap.add_argument("--essai", metavar="BIN", help="aller-retour sur un .0DA reconstitué, n'écrit rien")
    a = ap.parse_args()
    if a.essai:
        return essai(a.essai)
    if not (a.modele and a.origine and a.modifie and a.sortie):
        ap.error("--modele, --origine, --modifie et --sortie sont nécessaires")
    if os.path.exists(a.sortie):
        raise SystemExit(f"{a.sortie} existe déjà")
    origine = open(a.origine, "rb").read()
    modifie = open(a.modifie, "rb").read()
    controler_sommes(modifie)
    lignes = lire_0da(a.modele)
    base = a.base if a.base is not None else trouver_base(lignes, origine)
    sortie, n = fabriquer(lignes, base, origine, modifie)
    with open(a.sortie, "w", encoding="latin-1", newline="") as f:
        f.write("\r\n".join(sortie) + "\r\n")
    print(f"base 0x{base:X}, {n} octets modifiés reportés dans {a.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
