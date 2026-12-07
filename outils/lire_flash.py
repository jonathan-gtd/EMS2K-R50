#!/usr/bin/env python3
"""Lecture de la flash de la DME Siemens EMS2000 (Mini R50/R53) par la prise de diagnostic.

Sans logiciel payant : le service READ_MEMORY du fichier de diagnostic BMW EMS2K.prg, rejoué
directement sur un câble K+DCAN à puce FTDI vu comme port série (COMx sous Windows,
/dev/ttyUSBx sous Linux). La DME parle sur la broche 7 de la prise OBD : l'interrupteur 7+8 du
câble n'est pas nécessaire (il l'est pour le combiné).

Format des télégrammes (EMS2K.prg, relevé avec l'interpréteur EDIABAS de BimmerData)
-------------------------------------------------------------------------------------
Liaison DS2 : 9600 bauds, 8 bits, parité paire, 1 stop. Le câble renvoie l'écho de chaque
octet envoyé (une seule ligne K) : on le relit et on le compare avant d'attendre la réponse.

    requête : B8 13 F7 <n> <n octets> <xor>
    réponse : B8 F7 13 <n> <n octets> <xor>      longueur totale = n + 5
    <xor>   : OU exclusif de tous les octets qui précèdent

Paramètres de INITIALISIERUNG : attente de la réponse 2000 ms, régénération 100 ms entre la fin
d'une réponse et la requête suivante, fin de télégramme 20 ms.

    IDENT                       1A 80              -> 5A 80 <identification>
    START_DIAGNOSTIC_SESSION    10 <mode>          -> 50 <mode>   (81 standard, 86 développement)
    READ_MEMORY                 23 <a2 a1 a0> <L>  -> 63 <L octets>
        exemple : B8 13 F7 05 23 07 00 00 FE 83   (254 octets à partir de 0x070000)
        adresse sur 24 bits, poids fort d'abord ; L de 1 à 254.
        EMS2K.prg donne la flash à 0x70000-0xEFFFF (512 Ko).
    réponse négative            7F <service> <code> (78 = réponse en attente, on patiente)

Si la DME refuse READ_MEMORY sur la flash (code 33, accès refusé), il faut d'abord l'accès de
sécurité (SEED_KEY de EMS2K.prg). La clé est calculée par le job lui-même : ce script ne le fait
pas. Voir outils/README.md.

Ordre du fichier
----------------
On ne sait pas encore comment les adresses de READ_MEMORY tombent dans le fichier de 512 Ko des
outils de reprogrammation. Le script écrit donc deux fichiers :
    <date>_EMS2K_brut.bin  dans l'ordre de lecture (offset = adresse - début) ;
    <date>_EMS2K_full.bin  offset = adresse modulo 0x80000 (0x70000-0x7FFFF = calibration).
et dit lequel contient la table du CRC-16/ARC (pointée par 0x10BA4 : 0x11232 en EHA5, 0x11382 sur
la Mini EHM2 ; c'est l'ordre « full »), puis contrôle les trois sommes de
contrôle (data/docs/memoire-et-checksums.md).

Chaque bloc est lu deux fois, et gardé seulement si les deux lectures sont identiques. La lecture
reprend où elle s'était arrêtée (fichier .etat à côté).

Usage :
    python lire_flash.py --port COM5 --essai          # IDENT + un bloc, pour tester l'accès
    python lire_flash.py --port COM5                  # lecture complète (environ 30 min)
    python lire_flash.py --port COM5 --session 0x86   # en session développement si refusé

Chargeur de batterie branché, contact mis, moteur arrêté.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds2 import Ds2, ErreurDs2, RefusDme, hexa  # noqa: F401  (transport commun)

DEBUT_FLASH = 0x70000
FIN_FLASH = 0xEFFFF  # incluse
TAILLE_FICHIER = 0x80000
# Pointeurs longs du programme, à la même place dans tous les logiciels vus (EHA5, EST5, NST2,
# EWS5, EST6 et la Mini de Jonathan, EHM2 111442A0). Ce qu'ils désignent change d'un logiciel à
# l'autre : table CRC à 0x11232 (EHA5) ou 0x11382 (EHM2) ; en-tête de la somme de calibration à
# 0x77FE0 (EHA5) ou 0x7EFD8 (EHM2).
POINTEUR_TABLE_CRC = 0x10BA4
POINTEUR_ENTETE_CAL = 0x10BB8


# --- contrôles de l'image (algorithme décrit dans data/docs/memoire-et-checksums.md) ---------------

def table_arc() -> list[int]:
    table = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
        table.append(c)
    return table


ARC = table_arc()


def mot(img: bytes, i: int) -> int:
    return img[i] | (img[i + 1] << 8)


def pointeur_long(img: bytes, i: int) -> int:
    a = mot(img, i + 2) * 0x10000 + mot(img, i)
    return a - 0x80000 if a >= 0x80000 else a


def crc_arc(img: bytes, depart: int, plages: list[tuple[int, int]]) -> int:
    acc = depart
    for debut, fin in plages:
        for a in range(debut, fin + 1):
            acc = (acc >> 8) ^ ARC[(acc ^ img[a]) & 0xFF]
    return acc


def table_crc(img: bytes) -> int:
    """Emplacement de la table CRC-16/ARC désigné par le programme, -1 s'il n'y est pas."""
    if len(img) != TAILLE_FICHIER:
        return -1
    t = pointeur_long(img, POINTEUR_TABLE_CRC)
    if not 0 <= t <= TAILLE_FICHIER - 512:
        return -1
    return t if all(mot(img, t + 2 * i) == ARC[i] for i in range(256)) else -1


def a_la_table_crc(img: bytes) -> bool:
    return table_crc(img) >= 0


def entete_calibration(img: bytes) -> int:
    """Emplacement de l'en-tête de la somme de calibration (somme, nombre de plages, plages)."""
    h = pointeur_long(img, POINTEUR_ENTETE_CAL)
    if not 0x70000 <= h <= TAILLE_FICHIER - 0x20:
        raise IndexError("en-tête de calibration hors de la calibration")
    return h


def sommes(img: bytes) -> dict[str, tuple[int, int]]:
    """{nom: (calculée, rangée)} pour démarrage, programme, calibration ; calculée = -1 si
    l'en-tête n'est pas reconnu (pas une image EMS2000 complète)."""

    def plages(base: int, nombre: int) -> list[tuple[int, int]]:
        if nombre > 64:
            raise IndexError("trop de plages")
        return [(pointeur_long(img, base + 8 * k), pointeur_long(img, base + 4 + 8 * k)) for k in range(nombre)]

    def calibration() -> tuple[int, int, list[tuple[int, int]]]:
        h = entete_calibration(img)
        return h, mot(img, pointeur_long(img, 0x10BBC)), plages(h + 4, img[h + 2])

    entetes = {
        "démarrage": lambda: (0x3ED4, mot(img, 0x3FE6), [(pointeur_long(img, 0x3ED8), pointeur_long(img, 0x3EDC))]),
        "programme": lambda: (0x10010, mot(img, pointeur_long(img, 0x10B9C)), plages(0x10014, mot(img, 0x10012))),
        "calibration": calibration,
    }
    out = {}
    for nom, lire in entetes.items():
        try:
            rangee_a, d, p = lire()
            if not p or any(not (0 <= a <= b < len(img)) for a, b in p):
                raise IndexError("plage hors du fichier")
            out[nom] = (crc_arc(img, d, p), mot(img, rangee_a))
        except IndexError:
            out[nom] = (-1, -1)
    return out


# --- lecture ----------------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Lecture de la flash EMS2000 par READ_MEMORY (DS2)")
    ap.add_argument("--port", required=True, help="port série du câble K+DCAN (COM5, /dev/ttyUSB0…)")
    ap.add_argument("--sortie", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lectures"))
    ap.add_argument("--prefixe", default=dt.date.today().isoformat(), help="début du nom des fichiers (date du jour)")
    ap.add_argument("--debut", type=lambda s: int(s, 0), default=DEBUT_FLASH)
    ap.add_argument("--fin", type=lambda s: int(s, 0), default=FIN_FLASH, help="dernière adresse, incluse")
    ap.add_argument("--bloc", type=int, default=254)
    ap.add_argument("--essais", type=int, default=5, help="essais par bloc avant d'abandonner")
    ap.add_argument("--session", type=lambda s: int(s, 0), help="ouvrir d'abord une session (0x81, 0x86…)")
    ap.add_argument("--simple", action="store_true", help="une seule lecture par bloc (deux fois plus rapide)")
    ap.add_argument("--essai", action="store_true", help="IDENT et un seul bloc, puis s'arrêter")
    args = ap.parse_args()

    if not 1 <= args.bloc <= 254:
        ap.error("--bloc doit être entre 1 et 254")
    os.makedirs(args.sortie, exist_ok=True)
    base = os.path.join(args.sortie, f"{args.prefixe}_EMS2K")
    journal = open(base + ".log", "a", encoding="utf-8")

    def note(texte: str) -> None:
        ligne = f"{dt.datetime.now():%H:%M:%S} {texte}"
        print(ligne, flush=True)
        journal.write(ligne + "\n")
        journal.flush()

    taille = args.fin - args.debut + 1
    brut = bytearray(b"\xFF" * taille)
    faits: set[int] = set()
    etat = base + ".etat"
    if os.path.exists(etat) and os.path.exists(base + "_brut.bin.partiel"):
        e = json.load(open(etat))
        if (e["debut"], e["fin"], e["bloc"]) == (args.debut, args.fin, args.bloc):
            brut[:] = open(base + "_brut.bin.partiel", "rb").read()
            faits = set(e["faits"])
            note(f"reprise : {len(faits)} blocs déjà lus")

    note(f"port {args.port}, plage {args.debut:#07x}-{args.fin:#07x}, blocs de {args.bloc} octets")
    ligne = Ds2(args.port, journal)
    try:
        ident = ligne.ident()
        note(f"IDENT : {hexa(ident)}")
        note(f"IDENT (texte) : {''.join(chr(b) if 32 <= b < 127 else '.' for b in ident)}")
        if args.session is not None:
            ligne.session(args.session)
            note(f"session {args.session:#04x} ouverte")

        adresses = list(range(args.debut, args.fin + 1, args.bloc))
        if args.essai:
            adresses = adresses[:1]
        t0 = time.monotonic()
        lus = 0
        for adresse in adresses:
            if adresse in faits and not args.essai:
                continue
            n = min(args.bloc, args.fin + 1 - adresse)
            for essai in range(1, args.essais + 1):
                try:
                    a = ligne.lire_memoire(adresse, n)
                    if not args.simple:
                        b = ligne.lire_memoire(adresse, n)
                        if a != b:
                            raise ErreurDs2(f"deux lectures différentes à {adresse:#07x}")
                    break
                except RefusDme as err:
                    note(f"{adresse:#07x} : {err}")
                    if err.code in (0x33, 0x31, 0x11, 0x12):
                        note("arrêt : la DME refuse cette lecture (voir outils/README.md)")
                        return 2
                    time.sleep(0.5)
                except ErreurDs2 as err:
                    note(f"{adresse:#07x} essai {essai} : {err}")
                    time.sleep(0.5)
            else:
                note(f"abandon à {adresse:#07x} après {args.essais} essais ; relancer reprend ici")
                return 1
            brut[adresse - args.debut : adresse - args.debut + n] = a
            faits.add(adresse)
            lus += 1
            if args.essai:
                note(f"{adresse:#07x} : {hexa(a[:32])}…")
                note("essai réussi : la DME accepte READ_MEMORY sur la flash")
                return 0
            if lus % 32 == 0:
                open(base + "_brut.bin.partiel", "wb").write(brut)
                json.dump({"debut": args.debut, "fin": args.fin, "bloc": args.bloc, "faits": sorted(faits)}, open(etat, "w"))
                reste = (len(adresses) - len(faits)) * (time.monotonic() - t0) / lus
                note(f"{len(faits)}/{len(adresses)} blocs, encore environ {reste / 60:.0f} min")
    finally:
        ligne.fermer()

    open(base + "_brut.bin", "wb").write(brut)
    for f in (base + "_brut.bin.partiel", etat):
        if os.path.exists(f):
            os.remove(f)
    note(f"écrit {base}_brut.bin ({len(brut)} octets)")

    if (args.debut, args.fin) == (DEBUT_FLASH, FIN_FLASH):
        full = bytearray(TAILLE_FICHIER)
        for i, octet in enumerate(brut):
            full[(args.debut + i) % TAILLE_FICHIER] = octet
        open(base + "_full.bin", "wb").write(full)
        note(f"écrit {base}_full.bin (offset = adresse modulo 0x80000)")
        for nom, img in (("full", bytes(full)), ("brut", bytes(brut))):
            if a_la_table_crc(img):
                note(f"table CRC-16/ARC trouvée à {table_crc(img):#07x} dans {nom} : c'est le bon ordre")
                for somme, (calc, rangee) in sommes(img).items():
                    etat_somme = "juste" if calc == rangee else "FAUSSE (ou en-tête non reconnu)"
                    note(f"  somme {somme} : calculée {calc:#06x}, rangée {rangee:#06x} -> {etat_somme}")
            else:
                note(f"pas de table CRC-16/ARC à l'emplacement pointé par {POINTEUR_TABLE_CRC:#07x} dans {nom}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
