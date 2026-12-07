#!/usr/bin/env python3
"""Transpose le XDF (adresses de la référence 740904003EHA5) sur une autre lecture EMS2000.

    python3 -I outils/xdf_pour_lecture.py <référence EHA5> <lecture> <XDF d'entrée> <XDF de sortie>

Chaque adresse du XDF d'entrée est cherchée dans la lecture par les deux méthodes du dépôt :
l'alignement des appels de tables (trouver_tables.aligner) et les signatures de code des tables
de démarrage et des constantes (tables_demarrage.retrouver). Une table n'est gardée que si toutes
ses adresses sont retrouvées ; les dimensions sont relues dans la lecture (compte des axes). Les
éléments non retrouvés sont retirés du XDF et listés. La somme de calibration suit le pointeur
du programme (lire_flash.entete_calibration). Le script ne lit que les fichiers.
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lire_flash as lf  # noqa: E402
import tables_demarrage as td  # noqa: E402
from trouver_tables import aligner, logiciel  # noqa: E402


def correspondances(ref: bytes, cible: bytes) -> tuple[dict[int, int], list[tuple[int, int, int]]]:
    """(adresse exacte -> adresse, [(début, fin, décalage)] pour une adresse au milieu d'une table)."""
    exact: dict[int, int] = {}
    plages: list[tuple[int, int, int]] = []

    def axe(ar, ac):
        if ar is None or ac is None:
            return
        for k in (0, 1, 2):
            exact.setdefault(ar.adresse + k, ac.adresse + k)

    for tr, tc in aligner(ref, cible).values():
        exact.setdefault(tr.adresse, tc.adresse)
        axe(tr.a, tc.a)
        axe(tr.b, tc.b)
        taille = tr.taille(ref)
        if taille:
            plages.append((tr.adresse, tr.adresse + taille - 1, tc.adresse - tr.adresse))

    r_ref = {nom: op for nom, op, _ in td.retrouver(ref, ref)}
    r_cib = {nom: op for nom, op, _ in td.retrouver(ref, cible)}
    for nom, op in r_ref.items():
        oc = r_cib.get(nom)
        if not op or not oc:
            continue
        for cle in ("adresse", "donnees", "axe_x", "axe_y"):
            if cle in op and cle in oc:
                for k in (0, 1, 2):
                    exact[op[cle] + k] = oc[cle] + k
    exact[lf.entete_calibration(ref)] = lf.entete_calibration(cible)
    return exact, plages


def nouvelle_adresse(a: int, exact: dict[int, int], plages) -> int | None:
    if a in exact:
        return exact[a]
    for debut, fin, dec in plages:
        if debut <= a <= fin:
            return a + dec
    return None


def transposer(ref: bytes, cible: bytes, entree: str, sortie: str) -> list[str]:
    exact, plages = correspondances(ref, cible)
    arbre = ET.parse(entree)
    racine = arbre.getroot()
    retires = []
    for elem in list(racine):
        if elem.tag not in ("XDFTABLE", "XDFCONSTANT"):
            continue
        titre = elem.findtext("title") or "?"
        donnees = elem.findall(".//EMBEDDEDDATA[@mmedaddress]")
        nouvelles = {}
        for d in donnees:
            a = int(d.get("mmedaddress"), 16)
            n = nouvelle_adresse(a, exact, plages)
            if n is None:
                break
            nouvelles[d] = n
        else:
            for d, n in nouvelles.items():
                d.set("mmedaddress", f"0x{n:X}")
            redimensionner(elem, cible)
            desc = elem.find("description")
            if desc is not None and desc.text:
                desc.text = re.sub(r"Adresses de la disposition .*?NON VÉRIFIÉ SUR LA MINI : contrôler sur sa lecture "
                                   r"avec outils/trouver_tables\.py avant toute modification\.",
                                   "Adresse retrouvée sur la lecture de la Mini (740A08003EHM2) par outils/xdf_pour_lecture.py.",
                                   desc.text, flags=re.S)
            continue
        racine.remove(elem)
        retires.append(titre)
    entete = racine.find("XDFHEADER")
    entete.find("deftitle").text = f"Siemens EMS2000 - Mini R50 W10 - logiciel {logiciel(cible)}"
    entete.find("description").text = (
        f"Fichier de 512 Ko lu par outils/lire_flash.py (fichier _full.bin), logiciel {logiciel(cible)}. "
        "Adresses retrouvées par outils/xdf_pour_lecture.py à partir de la disposition 740904003EHA5. "
        "TunerPro ne recalcule pas la somme de calibration : après modification, lancer "
        "outils/corriger_somme.py avant toute écriture. Octets petit-boutistes (C167).")
    ET.indent(arbre, space="  ")
    arbre.write(sortie, encoding="utf-8", xml_declaration=True)
    return retires


def redimensionner(elem, img: bytes) -> None:
    """Relit les comptes des axes dans la lecture et met les dimensions du XDF d'accord."""
    if elem.tag != "XDFTABLE":
        return
    axes = {ax.get("id"): ax for ax in elem.findall("XDFAXIS")}
    comptes = {}
    for nom in ("x", "y"):
        ax = axes.get(nom)
        d = ax.find("EMBEDDEDDATA") if ax is not None else None
        if d is None or d.get("mmedaddress") is None:
            continue
        a = int(d.get("mmedaddress"), 16)
        largeur = int(d.get("mmedelementsizebits", "8"))
        attendu = int(ax.findtext("indexcount") or 0)
        # l'adresse du XDF est celle des valeurs ; le compte (octet) est juste avant, ou deux avant
        # pour un axe de mots aligné (octet de bourrage). Si aucun candidat n'est un compte plausible
        # (axe sans compte, comme certaines linéarisations), on garde la dimension de la référence.
        candidats = [img[a - 1]] if largeur == 8 else [img[a - 1], img[a - 2]]
        if attendu in candidats:
            n = attendu
        elif largeur == 8 and 2 <= candidats[0] <= 32 and attendu:
            n = candidats[0]  # même axe, autre dimension (mise en température 2 : 8 x 7 sur la Mini)
        else:
            n = attendu
        comptes[nom] = n
        ax.find("indexcount").text = str(n)
    z = axes.get("z")
    if z is not None and comptes:
        d = z.find("EMBEDDEDDATA")
        if "x" in comptes:
            d.set("mmedcolcount", str(comptes["x"]))
        if "y" in comptes:
            d.set("mmedrowcount", str(comptes["y"]))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    ref = Path(sys.argv[1]).read_bytes()
    cible = Path(sys.argv[2]).read_bytes()
    retires = transposer(ref, cible, sys.argv[3], sys.argv[4])
    print(f"{sys.argv[4]} écrit pour {logiciel(cible)}")
    for t in retires:
        print(f"  retiré (non retrouvé) : {t}")
