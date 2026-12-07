#!/usr/bin/env python3
"""Recalcule la somme de la calibration d'une image EMS2000 modifiée (par TunerPro par exemple).

    python3 -I outils/corriger_somme.py <image modifiée> <lecture d'origine>

L'image est corrigée sur place. Refus si l'image change autre chose que la calibration, si elle
touche 0x7F000-0x7FFFF (zone de la DME) ou l'en-tête de la somme : mêmes contrôles que
ecrire_calibration.py, qui refera de toute façon tout avant d'écrire.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecrire_calibration as ec  # noqa: E402
import lire_flash as lf  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    chemin = Path(sys.argv[1])
    img, lecture = chemin.read_bytes(), Path(sys.argv[2]).read_bytes()
    try:
        ec.verifier_image(lecture, "lecture d'origine")
        plages = ec.comparer(lecture, img)
        corrigee = ec.corriger_somme(img, lecture)
    except ec.Refus as err:
        raise SystemExit(f"refus : {err}") from None
    s = lf.sommes(corrigee)
    if any(c != r for c, r in s.values()):
        raise SystemExit("sommes encore fausses : image non écrite")
    chemin.write_bytes(corrigee)
    h = lf.entete_calibration(corrigee)
    print(f"{chemin} : {sum(b - a + 1 for a, b in plages)} octets modifiés en {len(plages)} zones ; "
          f"somme de calibration {lf.mot(img, h):#06x} -> {lf.mot(corrigee, h):#06x} ; trois sommes justes")
