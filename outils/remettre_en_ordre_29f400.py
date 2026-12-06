#!/usr/bin/env python3
"""Remet en ordre une lecture directe de la puce flash 29F400 d'une EMS2000.

    python3 -I outils/remettre_en_ordre_29f400.py LECTURE_PUCE.bin SORTIE.bin

Sur le circuit de la DME, les 16 lignes de données de la puce ne sont pas câblées dans
l'ordre du processeur : une lecture faite au programmateur (puce dessoudée ou sur pince)
donne des mots dont les bits sont permutés. Les adresses, elles, sont dans l'ordre.

Permutation trouvée le 07/12/2026 sur une lecture puce de Cooper 2003 automatique
(740904003EHA5) : en la cherchant pour faire apparaître la table CRC-16/ARC à 0x11232, puis
en levant les ambiguïtés sur le secteur de démarrage, commun aux logiciels étudiés. Après
remise en ordre, les trois sommes de contrôle de l'image sont justes.

BIT_PUCE_VERS_IMAGE[j] = i : le bit j d'un mot lu sur la puce est le bit i du mot vu par le
processeur. Mots de 16 bits petit-boutistes.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

BIT_PUCE_VERS_IMAGE = {
    0: 15, 1: 13, 2: 11, 3: 9, 4: 0, 5: 2, 6: 4, 7: 6,
    8: 14, 9: 12, 10: 10, 11: 8, 12: 1, 13: 3, 14: 5, 15: 7,
}


def remettre_en_ordre(puce: bytes) -> bytes:
    if len(puce) % 2:
        raise ValueError("taille impaire")
    table = []
    for c in range(0x10000):
        v = 0
        for j, i in BIT_PUCE_VERS_IMAGE.items():
            v |= ((c >> j) & 1) << i
        table.append(v)
    out = bytearray(len(puce))
    for w in range(0, len(puce), 2):
        struct.pack_into("<H", out, w, table[struct.unpack_from("<H", puce, w)[0]])
    return bytes(out)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.splitlines()[3].strip())
        return 2
    img = remettre_en_ordre(Path(sys.argv[1]).read_bytes())
    Path(sys.argv[2]).write_bytes(img)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lire_flash import sommes  # noqa: E402
    for nom, (calc, rang) in sommes(img).items():
        print(f"{nom} : {'juste' if calc == rang else 'FAUSSE'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
