#!/usr/bin/env python3
"""Retrouve dans une image EMS2000 les tables connues d'une image de référence.

    python3 -I outils/trouver_tables.py REFERENCE.bin CIBLE.bin [--tout]

Méthode : on construit le catalogue des deux images à partir du code (ems2k_tables.py),
puis on aligne les deux suites d'appels de tables (difflib) sur une « signature » :
routine, dimensions, dimensions des axes. Deux logiciels de la même famille appellent leurs
tables dans le même ordre ; une table alignée garde sa fonction, même si elle a changé
d'adresse. On contrôle ensuite chaque correspondance : mêmes dimensions, axes de même forme.

Les tables nommées (NOMMEES) sont données aux adresses du logiciel 740904003NST2 : ce sont
les seules qu'on a identifiées (voir data/docs/cartographies-connues.md). Le script n'écrit rien
dans les images.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ems2k_tables import Table, acces_directs, catalogue  # noqa: E402

REFERENCE_NOMMEE = "740904003NST2"

# adresse dans 740904003NST2 -> (nom, confiance)
NOMMEES: dict[int, tuple[str, str]] = {
    0x7C972: ("Temps mort des injecteurs selon la tension", "forte"),
    0x7C962: ("Courbe 8 points voisine des temps morts (axe 0x745F3)", "faible"),
    0x7C982: ("Facteur de correction de l'injection, régime × charge (1,0 = 32768)", "moyenne"),
    0x762E4: ("Avance « Secondary Spark Advance » (adriancl)", "moyenne"),
    0x75EE2: ("Avance, carte 16×12 (primaire, 2 ou 3 selon adriancl)", "faible"),
    0x76124: ("Avance, carte 16×12 (primaire, 2 ou 3 selon adriancl)", "faible"),
    0x76214: ("Avance, carte 16×12 (primaire, 2 ou 3 selon adriancl)", "faible"),
}
# constante lue directement (pas de routine) juste après l'appel de la carte 0x7C982
CONSTANTE_INJECTEUR = 0x70D50


def logiciel(img: bytes) -> str:
    m = re.search(rb"7[04][0-9A-F]{7}[A-Z]{3,4}[0-9]", img)
    return m.group().decode() if m else "inconnu"


def signature(img: bytes, t: Table) -> tuple:
    ra = (t.a.compte(img), t.a.largeur) if t.a else None
    rb = (t.b.compte(img), t.b.largeur) if t.b else None
    return (t.routine, t.genre, t.dims(img), ra, rb)


def aligner(ref: bytes, cible: bytes) -> dict[int, tuple[Table, Table]]:
    cr, cc = catalogue(ref), catalogue(cible)
    sr = [signature(ref, t) for t in cr]
    sc = [signature(cible, t) for t in cc]
    m = difflib.SequenceMatcher(a=sr, b=sc, autojunk=False)
    paires: dict[int, tuple[Table, Table]] = {}
    for bloc in m.get_matching_blocks():
        for k in range(bloc.size):
            tr, tc = cr[bloc.a + k], cc[bloc.b + k]
            paires.setdefault(tr.adresse, (tr, tc))
    return paires


def constante_injecteur(img: bytes, carte_correction: int | None) -> int | None:
    """Premier accès direct à la page 0x70000 après l'appel de la carte de correction."""
    if carte_correction is None:
        return None
    appels = [t.code for t in catalogue(img) if t.adresse == carte_correction]
    if not appels:
        return None
    for code in appels:
        fen = img[code:code + 0x40]
        for i in range(0, len(fen) - 4, 2):
            if fen[i] in (0xF2, 0xF3) and (fen[i + 1] & 0xF0) == 0xF0:
                adr = 0x70000 + (fen[i + 2] | fen[i + 3] << 8)
                if adr < 0x74000 and acces_directs(img, adr):
                    return adr
    return None


def forme(img: bytes, t: Table) -> str:
    r, c = t.dims(img)
    taille = f"{r}" if t.genre == "courbe" else f"{r}×{c}"
    bits = 8 * t.largeur
    return f"{t.genre} {taille}, {bits} bits"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("reference")
    p.add_argument("cible")
    p.add_argument("--tout", action="store_true", help="lister toutes les tables alignées")
    a = p.parse_args()
    ref, cible = Path(a.reference).read_bytes(), Path(a.cible).read_bytes()
    lr, lc = logiciel(ref), logiciel(cible)
    print(f"référence {lr}, cible {lc}")
    paires = aligner(ref, cible)
    nr = len({t.adresse for t in catalogue(ref)})
    print(f"{len(paires)} tables alignées sur {nr}")

    if lr == REFERENCE_NOMMEE:
        print("\nTables nommées :")
        for adr, (nom, conf) in NOMMEES.items():
            if adr in paires:
                tr, tc = paires[adr]
                ok = signature(ref, tr) == signature(cible, tc)
                axes = []
                for ax in (tc.a, tc.b):
                    if ax:
                        axes.append(f"axe 0x{ax.adresse:05X} ({ax.compte(cible)} pts, {8 * ax.largeur} bits)")
                print(f"  0x{adr:05X} -> 0x{tc.adresse:05X}  {forme(cible, tc)}, {', '.join(axes)}"
                      f"  [{nom} ; confiance {conf}{'' if ok else ' ; SIGNATURE DIFFÉRENTE'}]")
            else:
                print(f"  0x{adr:05X} -> non retrouvée  [{nom}]")
        corr = paires.get(0x7C982)
        cst = constante_injecteur(cible, corr[1].adresse if corr else None)
        txt = f"0x{cst:05X}" if cst else "non retrouvée"
        print(f"  constante d'injecteur 0x{CONSTANTE_INJECTEUR:05X} -> {txt}  [mot 16 bits, facteur 0,000030503175 ms/(mg/coup)]")
    else:
        print(f"(noms donnés seulement avec la référence {REFERENCE_NOMMEE})")

    if a.tout:
        for adr in sorted(paires):
            tr, tc = paires[adr]
            print(f"  0x{tr.adresse:05X} -> 0x{tc.adresse:05X}  {forme(cible, tc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
