"""Applique une proposition E85 (v2 par défaut : tutos-reprog/E85_v2.md ; v1 : E85_v1.md) à une copie d'une lecture EMS2000.

Les tables sont retrouvées dans la lecture par `tables_demarrage.py` (signature de code, à partir
de la référence 740904003EHA5). Le script refuse d'écrire si une seule table manque, recalcule la
somme de la calibration (emplacement pointé par 0x10BB8), revérifie les trois sommes et contrôle qu'aucun octet n'a
changé hors des tables visées et de la somme.

Usage : python -I outils/appliquer_e85.py <référence EHA5> <lecture d'origine> <sortie> [v2|v1]
v2 (par défaut) : comme la E85_v7 de la MSV70 ; v1 : première proposition (tutos-reprog/E85_v1.md).
La sortie est un nouveau fichier ; la lecture d'origine n'est jamais modifiée.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lire_flash as lf  # noqa: E402
import tables_demarrage as td  # noqa: E402

# Versions de la proposition. v2 (par défaut) reprend la E85_v7 de la MSV70 de Jonathan (dépôt
# MSV70-9PPL921S, data/Bins/E85_v7.bin, 30/05/2026), la version qu'il roule : c_ti_as_global
# 1,00 -> 1,38 ; cranking ip_mff_cst ×1,5 / 1,4 / 1,3 / 1,2 / 1,1 / 1,05 / 1,0 aux colonnes
# −30 / −20 / −10 / 0 / +17 / +30 / +60 °C, en plus du global ; after-start et film mural non
# touchés (ils suivent le global). v1 = première proposition, plus riche à froid.
VERSIONS = {
    "v2": {
        "injecteur": 1.38,
        "lancement": [(-30, 1.5), (-20, 1.4), (-10, 1.3), (0, 1.2), (17, 1.1), (30, 1.05), (60, 1.0)],
        "apres_demarrage": None,
        "mise_en_temperature": None,
    },
    "v1": {
        "injecteur": 1.47,
        "lancement": [(-30, 2.04), (-20, 1.70), (-10, 1.36), (0, 1.19), (17, 1.00)],
        "apres_demarrage": [(0, 1.30), (20, 1.20), (40, 1.10), (60, 1.00)],
        "mise_en_temperature": [(0, 1.25), (20, 1.15), (40, 1.05), (60, 1.00)],
    },
}
FACTEUR_INJECTEUR = VERSIONS["v2"]["injecteur"]


def temp(octet: int) -> float:
    """Température d'eau des axes 8 bits : octet × 0,75 − 48 °C (échelle probable, voir les docs)."""
    return octet * 0.75 - 48


def interp(points: list[tuple[float, float]], t: float) -> float:
    if t <= points[0][0]:
        return points[0][1]
    for (t0, f0), (t1, f1) in zip(points, points[1:]):
        if t <= t1:
            return f0 + (f1 - f0) * (t - t0) / (t1 - t0)
    return points[-1][1]




def axe8(img: bytes, a: int) -> list[int]:
    return list(img[a + 1:a + 1 + img[a]])


def tables(ref: bytes, img: bytes) -> dict[str, dict]:
    res = {nom: op for nom, op, _ in td.retrouver(ref, img)}
    besoin = [
        "constante d'injecteur",
        "lancement, axe température d'eau", "lancement, courbe principale", "lancement, courbe A (bit 3B.3)",
        "lancement, courbe B", "lancement, courbe C (bit 09.1)", "lancement, courbe D",
        "après-démarrage, axe air d'admission", "après-démarrage, axe température d'eau",
        "après-démarrage, amplitude, boîte auto", "après-démarrage, amplitude, boîte manuelle",
        "mise en température 1 (E532)", "mise en température 2 (E530)",
    ]
    manque = [n for n in besoin if not res.get(n)]
    if manque:
        raise SystemExit("tables introuvables dans cette lecture : " + "; ".join(manque))
    return res


def appliquer(ref: bytes, src: bytes, version: str = "v2") -> tuple[bytearray, list[tuple[int, int]]]:
    v = VERSIONS[version]
    t = tables(ref, src)
    img = bytearray(src)
    zones: list[tuple[int, int]] = []

    def mot(a: int) -> int:
        return struct.unpack_from("<H", img, a)[0]

    def ecrire_mot(a: int, v: float) -> None:
        struct.pack_into("<H", img, a, max(0, min(0xFFFF, round(v))))

    # 1. constante d'injecteur
    a = t["constante d'injecteur"]["adresse"]
    ecrire_mot(a, mot(a) * v["injecteur"])
    zones.append((a, a + 1))

    # 2. carburant de lancement : courbes de 8 mots sur l'axe de température d'eau, ×1,47 × résiduel
    ax = axe8(src, t["lancement, axe température d'eau"]["adresse"])
    for nom in ("lancement, courbe principale", "lancement, courbe A (bit 3B.3)", "lancement, courbe B",
                "lancement, courbe C (bit 09.1)", "lancement, courbe D"):
        base = t[nom]["adresse"]
        for k, o in enumerate(ax):
            ecrire_mot(base + 2 * k, mot(base + 2 * k) * v["injecteur"] * interp(v["lancement"], temp(o)))
        zones.append((base, base + 2 * len(ax) - 1))

    # 3. amplitude de l'après-démarrage : cartes d'octets (air d'admission × température d'eau) ;
    # en v2, rien : c'est une fraction du temps d'injection, qui suit déjà la constante d'injecteur
    lignes = len(axe8(src, t["après-démarrage, axe air d'admission"]["adresse"]))
    cols = axe8(src, t["après-démarrage, axe température d'eau"]["adresse"])
    for nom in ("après-démarrage, amplitude, boîte auto", "après-démarrage, amplitude, boîte manuelle"):
        if v["apres_demarrage"] is None:
            break
        base = t[nom]["adresse"]
        for r in range(lignes):
            for c, o in enumerate(cols):
                i = base + r * len(cols) + c
                img[i] = max(0, min(255, round(img[i] * interp(v["apres_demarrage"], temp(o)))))
        zones.append((base, base + lignes * len(cols) - 1))

    # 4. mise en température : cartes de mots (ligne = température d'eau, colonne = temps)
    for nom in ("mise en température 1 (E532)", "mise en température 2 (E530)"):
        if v["mise_en_temperature"] is None:
            break
        d = t[nom]
        lx, ly = axe8(src, d["axe_x"]), axe8(src, d["axe_y"])
        for r, o in enumerate(lx):
            for c in range(len(ly)):
                i = d["donnees"] + 2 * (r * len(ly) + c)
                ecrire_mot(i, mot(i) * interp(v["mise_en_temperature"], temp(o)))
        zones.append((d["donnees"], d["donnees"] + 2 * len(lx) * len(ly) - 1))

    # 5. somme de la calibration
    calc, _ = lf.sommes(bytes(img))["calibration"]
    if calc < 0:
        raise SystemExit("en-tête de la somme de calibration non reconnu")
    h = lf.entete_calibration(bytes(img))
    struct.pack_into("<H", img, h, calc)
    zones.append((h, h + 1))
    return img, zones


def controler(src: bytes, img: bytes, zones: list[tuple[int, int]]) -> None:
    s = lf.sommes(bytes(img))
    fausses = [n for n, (c, r) in s.items() if c != r]
    if fausses:
        raise SystemExit("sommes fausses après modification : " + ", ".join(fausses))
    hors = [i for i in range(len(src)) if src[i] != img[i] and not any(a <= i <= b for a, b in zones)]
    if hors:
        raise SystemExit(f"{len(hors)} octets modifiés hors des tables visées, à 0x{hors[0]:05X}…")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or (len(sys.argv) == 5 and sys.argv[4] not in VERSIONS):
        raise SystemExit(__doc__)
    version = sys.argv[4] if len(sys.argv) == 5 else "v2"
    ref = Path(sys.argv[1]).read_bytes()
    src = Path(sys.argv[2]).read_bytes()
    sortie = Path(sys.argv[3])
    if sortie.resolve() == Path(sys.argv[2]).resolve():
        raise SystemExit("la sortie doit être un nouveau fichier")
    if any(c != r for c, r in lf.sommes(src).values()):
        raise SystemExit("la lecture d'origine n'a pas ses trois sommes justes : on ne part pas de là")
    img, zones = appliquer(ref, src, version)
    controler(src, img, zones)
    sortie.write_bytes(bytes(img))
    nb = sum(1 for i in range(len(src)) if src[i] != img[i])
    print(f"{sortie} ({version}) : {nb} octets changés dans {len(zones)} zones, trois sommes justes")
    for a, b in zones:
        print(f"  0x{a:05X}-0x{b:05X}")
