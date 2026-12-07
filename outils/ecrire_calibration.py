#!/usr/bin/env python3
"""Écriture de la calibration de la DME Siemens EMS2000 (Mini R50/R53) par la prise de diagnostic.

Sans logiciel payant ni WinKFP : les services de programmation du fichier BMW EMS2K.prg, rejoués en
DS2 sur le câble K+DCAN (même liaison que lire_flash.py, module ds2.py). Seule la calibration est
effacée et réécrite : 64 Ko à l'adresse 0x070000 de la DME, soit 0x70000-0x7FFFF du fichier de
512 Ko. Le démarrage et le programme ne sont jamais touchés.

Séquence (télégrammes produits par les jobs de EMS2K.prg, voir data/docs/ecriture.md)
---------------------------------------------------------------------------------------
    START_DIAGNOSTIC_SESSION 0x85   10 85 01            session de programmation à 9600 bauds
    SEED_KEY 7                      27 07 -> 67 07 <graine 2 octets>
                                    27 08 <clé 2 octets> (clé calculée ici, voir cle())
    DATA_LOESCHEN                   31 01               efface la calibration seule
    FLASH_SCHREIBEN_ADRESSE         34 07 00 00 00 01 00 00   (0x070000, 0x10000 octets)
    FLASH_SCHREIBEN × 263           36 <250 octets>     (dernier bloc : 36 octets)
    FLASH_SCHREIBEN_ENDE            37
    CHECK_REPROG_DEPENDING          31 02               somme et cohérence calculées par la DME
    REPORT_REPROG_STATUS            31 03 -> 71 03 <état>
    relecture 0x070000-0x07FFFF     23 … (READ_MEMORY), comparée octet par octet
    SG_RESET                        11 01

La session à 62 500 bauds (10 85 06 00 F4 24) n'est pas proposée : non essayée sur une vraie DME.

Garde-fous (tous bloquants)
---------------------------
- --lecture : la lecture complète d'origine de CETTE DME (lire_flash.py), 512 Ko, table CRC et
  trois sommes justes.
- l'image à écrire : même taille, même logiciel, démarrage et programme identiques à la lecture
  à l'octet près ; seule la calibration peut différer ; sa somme doit être juste (--corriger-somme
  la recalcule si seules des données de cartographie ont changé).
- avant toute écriture, des blocs du programme sont relus dans la DME et comparés à la lecture :
  un écart veut dire que la lecture n'est pas celle de cette DME, on s'arrête.
- tension de batterie lue (STATUS_UBATT) : sous 12,5 V on s'arrête (chargeur obligatoire).
- confirmation tapée au clavier.
- --a-blanc déroule tout (session, clé, contrôles) sans effacer ni écrire.
- après écriture, la calibration est relue et comparée.
- en cas d'échec après l'effacement, la marche à suivre est affichée : la DME répond encore en
  diagnostic, on relance avec --origine pour réécrire la calibration d'origine.

Usage
-----
    python ecrire_calibration.py --port COM5 --lecture LECTURE.bin --origine --a-blanc
    python ecrire_calibration.py --port COM5 --lecture LECTURE.bin --origine
    python ecrire_calibration.py --port COM5 --lecture LECTURE.bin --image E85_v1.bin

Chargeur de batterie branché, contact mis, moteur arrêté, boîtier flexfuel retiré si on écrit une
calibration E85.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds2 import Ds2, ErreurDs2, RefusDme, hexa  # noqa: E402
from lire_flash import TAILLE_FICHIER, a_la_table_crc, crc_arc, entete_calibration, mot, pointeur_long, sommes  # noqa: E402

CAL_DEBUT = 0x70000  # dans le fichier
CAL_FIN = 0x7FFFF  # incluse
CAL_ADRESSE_DME = 0x070000
MORCEAU = 0x1000  # une demande de téléchargement (34) par morceau de 4 Ko
ZONE_ECRITE = 0xF000  # 0x070000-0x07EFFF ; 0x07F000-0x07FFFF est à la DME (clé de calibration)
CAL_TAILLE = 0x10000
BLOC_ECRITURE = 128  # la DME en accepte 250 (74 FB) ; 128 limite la casse quand l'USB coupe un envoi
BLOC_LECTURE = 254
TENSION_MIN = 12.5

# blocs du programme et du démarrage relus avant d'écrire (offsets dans le fichier, 254 octets)
TEMOINS = (0x03E00, 0x10000, 0x11200, 0x10B00, 0x20000, 0x40000, 0x57000, 0x6FF00)

LOGICIEL = re.compile(rb"7[04][0-9A-F]{7}[A-Z]{3,4}[0-9]")


class Refus(Exception):
    """Un garde-fou s'oppose à l'écriture."""


def lire_fichier(chemin: str) -> bytes:
    with open(chemin, "rb") as f:
        return f.read()


# --- clé de SEED_KEY ------------------------------------------------------------------------------

def cle(graine: int, mode: int = 7) -> int:
    """Clé de 2 octets pour la graine de 2 octets, comme la calcule le job SEED_KEY de EMS2K.prg
    en mode 7 (programmation).

    Registre à décalage de 16 bits initialisé à la graine. Nombre de tours : les 4 bits faibles de
    l'octet fort de la graine, combinés par OU exclusif avec 4, plus 5 (de 5 à 20 tours). À chaque
    tour, le bit entrant est le OU exclusif des bits 14, 6, 5, 1 et 0 ; la valeur est décalée d'un
    rang vers la gauche, gardée sur 16 bits, et le bit entrant devient le bit 0. La clé est la
    valeur finale. Vérifié sur les 65 536 graines contre le job exécuté par l'interpréteur EDIABAS
    (data/docs/ecriture.md). Le mode 3 donne d'autres clés : il n'est pas utilisé ici.
    """
    if mode != 7:
        raise ValueError("seul le mode 7 (programmation) est connu")
    if not 0 <= graine <= 0xFFFF:
        raise ValueError("graine sur 2 octets")
    v = graine
    for _ in range((((graine >> 8) ^ 0x34) & 0x0F) + 5):
        entrant = ((v >> 14) ^ (v >> 6) ^ (v >> 5) ^ (v >> 1) ^ v) & 1
        v = ((v << 1) | entrant) & 0xFFFF
    return v


# --- tension (STATUS_UBATT) --------------------------------------------------------------------

# Le job STATUS_UBATT de EMS2K.prg lit l'octet 22 de l'enregistrement qui suit 61 13, à
# 28,8 V / 255 par pas (relevé en faisant varier chaque octet de la réponse, data/docs/ecriture.md).
OCTET_TENSION = 22
PAS_TENSION = 28.8 / 255


def tension_de(enregistrement: bytes) -> float | None:
    """Tension batterie après relais à partir de la réponse 61 13 (sans 61 13)."""
    if len(enregistrement) <= OCTET_TENSION:
        return None
    return enregistrement[OCTET_TENSION] * PAS_TENSION


def enregistrement_tension(volts: float) -> bytes:
    """Réponse 61 13 (sans 61 13) portant [volts], pour la DME simulée."""
    rec = bytearray(24)
    rec[OCTET_TENSION] = max(0, min(255, round(volts / PAS_TENSION)))
    return bytes(rec)


# --- fichier ------------------------------------------------------------------------------------

def adresse_dme(offset: int) -> int:
    """Offset du fichier de 512 Ko -> adresse de READ_MEMORY (offset = adresse modulo 0x80000)."""
    return offset if offset >= CAL_DEBUT else offset + 0x80000


def logiciels(img: bytes) -> list[str]:
    return sorted({m.group().decode() for m in LOGICIEL.finditer(img)})


def verifier_image(img: bytes, nom: str) -> None:
    if len(img) != TAILLE_FICHIER:
        raise Refus(f"{nom} : {len(img)} octets, pas une image EMS2000 de 512 Ko")
    if not a_la_table_crc(img):
        raise Refus(f"{nom} : pas de table CRC-16/ARC à l'emplacement pointé par le programme, pas une image EMS2000 dans le bon ordre")
    for somme, (calc, rangee) in sommes(img).items():
        if calc != rangee:
            raise Refus(f"{nom} : somme {somme} fausse (calculée {calc:#06x}, rangée {rangee:#06x})")


def somme_calibration(img: bytes) -> tuple[int, int, list[tuple[int, int]]]:
    """(emplacement de la somme, valeur de départ, plages) de la somme de calibration, comme
    lire_flash.sommes : l'emplacement est pointé par le programme (0x77FE0 en EHA5, 0x7EFD8 sur
    la Mini EHM2)."""
    h = entete_calibration(img)
    depart = mot(img, pointeur_long(img, 0x10BBC))
    plages = [(pointeur_long(img, h + 4 + 8 * k), pointeur_long(img, h + 8 + 8 * k)) for k in range(img[h + 2])]
    return h, depart, plages


def corriger_somme(img: bytes, lecture: bytes) -> bytes:
    """Recalcule la somme de calibration si son en-tête est celui de la lecture."""
    h, depart, plages = somme_calibration(img)
    if h != entete_calibration(lecture) or img[h + 2:h + 0x20] != lecture[h + 2:h + 0x20]:
        raise Refus(f"l'en-tête de la somme de calibration ({h:#07x}) a été modifié : refus de le recalculer")
    if not plages or any(not (CAL_DEBUT <= a <= b <= CAL_FIN) for a, b in plages):
        raise Refus("plages de la somme de calibration hors de la calibration")
    if any(a <= h + 1 and b >= h for a, b in plages):
        raise Refus("la somme de calibration serait dans ses propres plages")
    calc = crc_arc(img, depart, plages)
    out = bytearray(img)
    out[h] = calc & 0xFF
    out[h + 1] = calc >> 8
    return bytes(out)


def comparer(lecture: bytes, img: bytes) -> list[tuple[int, int]]:
    """Plages modifiées de la calibration ; refus si un octet change hors de la calibration ou
    dans la zone de la DME (0x7F000-0x7FFFF, qu'elle écrit elle-même)."""
    if img[CAL_DEBUT + ZONE_ECRITE:CAL_FIN + 1] != lecture[CAL_DEBUT + ZONE_ECRITE:CAL_FIN + 1]:
        raise Refus("l'image change 0x7F000-0x7FFFF : zone de la DME (clé de calibration), non inscriptible")
    hors = [i for i in range(TAILLE_FICHIER) if (i < CAL_DEBUT or i > CAL_FIN) and lecture[i] != img[i]]
    if hors:
        raise Refus(f"{len(hors)} octets diffèrent hors de la calibration (premier à {hors[0]:#07x}) : "
                    "démarrage et programme doivent être identiques à la lecture")
    if logiciels(lecture) != logiciels(img):
        raise Refus(f"logiciel différent : lecture {logiciels(lecture)}, image {logiciels(img)}")
    plages: list[tuple[int, int]] = []
    for i in range(CAL_DEBUT, CAL_FIN + 1):
        if lecture[i] != img[i]:
            if plages and plages[-1][1] >= i - 4:
                plages[-1] = (plages[-1][0], i)
            else:
                plages.append((i, i))
    return plages


# --- liaison ------------------------------------------------------------------------------------

class Dme:
    """Les jobs de EMS2K.prg utilisés ici, sur une ligne DS2."""

    def __init__(self, ligne: Ds2, note):
        self.l = ligne
        self.note = note

    def tension(self) -> float | None:
        """STATUS_UBATT (21 13) : tension batterie après relais, en volts ; None si illisible."""
        try:
            return tension_de(self.l.echange(bytes([0x21, 0x13]))[2:])
        except (ErreurDs2, IndexError):
            return None

    def session_programmation(self) -> None:
        self.l.echange(bytes([0x10, 0x85, 0x01]))

    def acces(self, mode: int = 7) -> None:
        rep = self.l.echange(bytes([0x27, mode]))
        if len(rep) < 4:
            raise ErreurDs2(f"graine absente : {hexa(rep)}")
        graine = (rep[2] << 8) | rep[3]
        if graine == 0:
            self.note("graine 0000 : la DME est déjà déverrouillée")
            return
        k = cle(graine, mode)
        self.note(f"graine {graine:04X} -> clé {k:04X}")
        self.l.echange(bytes([0x27, mode + 1, k >> 8, k & 0xFF]))

    def effacer_calibration(self) -> None:
        self.l.echange(bytes([0x31, 0x01]), attente=5.0, attente_max=120.0)

    def demande_telechargement(self, adresse: int, taille: int) -> None:
        self.l.echange(bytes([0x34, adresse >> 16, (adresse >> 8) & 0xFF, adresse & 0xFF, 0x00,
                              taille >> 16, (taille >> 8) & 0xFF, taille & 0xFF]), attente=5.0)

    def transfert(self, donnees: bytes) -> None:
        self.l.echange(bytes([0x36]) + donnees, attente=5.0, attente_max=30.0)  # renvois : Ds2.echange

    def fin_transfert(self) -> None:
        self.l.echange(bytes([0x37]), attente=5.0, attente_max=60.0)

    def controle(self) -> bytes:
        return self.l.echange(bytes([0x31, 0x02]), attente=5.0, attente_max=120.0)

    def etat(self) -> int | None:
        rep = self.l.echange(bytes([0x31, 0x03]))
        if len(rep) >= 4:
            return (rep[2] << 8) | rep[3]
        return rep[2] if len(rep) == 3 else None

    def reset(self) -> None:
        self.l.echange(bytes([0x11, 0x01]), attente=5.0)

    def lire(self, adresse: int, longueur: int) -> bytes:
        return self.l.lire_memoire(adresse, longueur)


ETATS = {
    0: "erreur de référence du démarrage",
    1: "erreur de référence du logiciel",
    2: "erreur de référence de la calibration",
    3: "logiciel incompatible avec le démarrage",
    4: "calibration incompatible avec le logiciel",
    5: "références cohérentes",
    6: "DME verrouillée (accès de sécurité manquant)",
    7: "configuration correcte",
    8: "logiciel correct",
    9: "clé du logiciel correcte",
    10: "clé du logiciel non écrite",
    11: "somme du logiciel correcte",
    12: "calibration correcte",
    13: "clé de la calibration correcte",
    14: "clé de la calibration non écrite",
}


def decrire_etat(v: int | None) -> str:
    if v is None:
        return "illisible"
    bits = [ETATS.get(b, f"bit {b}") for b in range(16) if v & (1 << b)]
    return f"{v:#06x} : " + (", ".join(bits) if bits else "aucun indicateur")


# --- déroulé ------------------------------------------------------------------------------------

def relire_et_comparer(dme: Dme, lecture: bytes, note) -> None:
    """Les témoins du programme et du démarrage doivent être identiques à la lecture."""
    for off in TEMOINS:
        lu = dme.lire(adresse_dme(off), BLOC_LECTURE)
        if lu != lecture[off:off + BLOC_LECTURE]:
            raise Refus(f"le bloc {off:#07x} lu dans la DME (adresse {adresse_dme(off):#07x}) diffère de la lecture : "
                        "ce n'est pas la lecture de cette DME, ou l'ordre du fichier n'est pas le bon")
    note(f"{len(TEMOINS)} blocs du programme et du démarrage identiques à la lecture : c'est bien cette DME")


def etat_calibration(dme: Dme, lecture: bytes, img: bytes) -> str:
    h = entete_calibration(lecture)
    lu = dme.lire(CAL_ADRESSE_DME + h - CAL_DEBUT, 32)
    if lu == lecture[h:h + 32]:
        return "celle de la lecture d'origine"
    if lu == img[h:h + 32]:
        return "déjà celle de l'image à écrire"
    if lu == b"\xFF" * 32:
        return "effacée (écriture précédente interrompue ?)"
    return "autre (une calibration modifiée écrite auparavant ?)"


def ecrire(dme: Dme, cal: bytes, note) -> None:
    note("effacement de la calibration (31 01)…")
    try:
        dme.effacer_calibration()
    except RefusDme as err:
        if err.code != 0x22:
            raise
        # après un téléchargement interrompu, la DME refuse un nouvel effacement (7F 31 22) tant
        # qu'elle n'a pas redémarré (essai du 07/12/2026)
        note(f"{err} : téléchargement précédent resté ouvert, redémarrage de la DME (11 01)")
        dme.reset()
        for _ in range(10):
            time.sleep(2)
            try:
                dme.l.ident()
                break
            except ErreurDs2:
                continue
        dme.session_programmation()
        dme.acces(7)
        note("DME redémarrée, session de programmation et accès de sécurité rouverts")
        dme.effacer_calibration()
    note("calibration effacée ; à partir d'ici, ne pas couper le contact")
    # Règles de la vraie DME (07/12/2026) : une demande de téléchargement (34) touchant
    # 0x07F000-0x07FFFF est refusée (7F 34 40) : cette zone est à la DME, qui y écrit elle-même la
    # clé de la calibration (0x07F7F0) au contrôle 31 02. On écrit 0x070000-0x07EFFF par morceaux
    # de 4 Ko, chacun 34 / 36… / 37 ; les morceaux tout à FF (déjà effacés) sont sautés.
    morceaux = [off for off in range(0, ZONE_ECRITE, MORCEAU) if cal[off:off + MORCEAU] != b"\xFF" * MORCEAU]
    total = len(morceaux) * (MORCEAU // BLOC_ECRITURE)
    t0 = time.monotonic()
    n = 0
    for off in morceaux:
        dme.demande_telechargement(CAL_ADRESSE_DME + off, MORCEAU)
        for k in range(off, off + MORCEAU, BLOC_ECRITURE):
            dme.transfert(cal[k:k + BLOC_ECRITURE])
            n += 1
            if n % 64 == 0 or n == total:
                reste = (total - n) * (time.monotonic() - t0) / n
                note(f"bloc {n}/{total}, encore environ {reste:.0f} s")
        dme.fin_transfert()
    note(f"transfert terminé : {len(morceaux)} morceaux de 4 Ko, {ZONE_ECRITE // MORCEAU - len(morceaux)} vides sautés")


def verifier_ecriture(dme: Dme, cal: bytes, note) -> None:
    for off in range(0, CAL_TAILLE, BLOC_LECTURE):
        n = min(BLOC_LECTURE, CAL_TAILLE - off)
        if dme.lire(CAL_ADRESSE_DME + off, n) != cal[off:off + n]:
            raise ErreurDs2(f"la calibration relue diffère à {CAL_ADRESSE_DME + off:#07x}")
    note("calibration relue : identique à l'image, octet pour octet")


def main(argv: list[str] | None = None, entree=input) -> int:
    ap = argparse.ArgumentParser(description="Écriture de la calibration EMS2000 (DS2, jobs de EMS2K.prg)")
    ap.add_argument("--port", required=True, help="port série du câble K+DCAN (COM5, /dev/ttyUSB0…)")
    ap.add_argument("--lecture", required=True, help="lecture complète d'origine de cette DME (_full.bin de lire_flash.py)")
    quoi = ap.add_mutually_exclusive_group(required=True)
    quoi.add_argument("--origine", action="store_true", help="réécrire la calibration d'origine à l'identique")
    quoi.add_argument("--image", help="image de 512 Ko dont on écrit la calibration (E85_v1…)")
    ap.add_argument("--a-blanc", action="store_true", help="tout sauf l'effacement et l'écriture")
    ap.add_argument("--corriger-somme", action="store_true", help="recalculer la somme de calibration de l'image")
    ap.add_argument("--sortie", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lectures"))
    args = ap.parse_args(argv)

    os.makedirs(args.sortie, exist_ok=True)
    mode = "a-blanc" if args.a_blanc else "ecriture"
    base = os.path.join(args.sortie, f"{dt.datetime.now():%Y-%m-%d_%H%M%S}_EMS2K_{mode}")
    with open(base + ".log", "a", encoding="utf-8") as journal:
        return _deroule(args, base, journal, entree)


def _deroule(args, base: str, journal, entree) -> int:

    def note(texte: str) -> None:
        ligne = f"{dt.datetime.now():%H:%M:%S} {texte}"
        print(ligne, flush=True)
        journal.write(ligne + "\n")
        journal.flush()

    # 1. fichiers
    try:
        lecture = lire_fichier(args.lecture)
        verifier_image(lecture, "lecture d'origine")
        if args.origine:
            img, nom = lecture, "calibration d'origine"
        else:
            img, nom = lire_fichier(args.image), os.path.basename(args.image)
            if len(img) == TAILLE_FICHIER and args.corriger_somme:
                img = corriger_somme(img, lecture)
                note("somme de calibration recalculée")
            verifier_image(img, nom)
        plages = comparer(lecture, img)
    except (Refus, OSError) as err:
        note(f"REFUS : {err}")
        return 3
    cal = img[CAL_DEBUT:CAL_FIN + 1]
    note(f"lecture {args.lecture} : logiciel {', '.join(logiciels(lecture))}, sha1 {hashlib.sha1(lecture).hexdigest()[:12]}")
    note(f"à écrire : {nom}, calibration sha1 {hashlib.sha1(cal).hexdigest()[:12]}, "
         f"{sum(b - a + 1 for a, b in plages)} octets modifiés en {len(plages)} zones")
    for a, b in plages[:30]:
        note(f"  modifié {a:#07x}-{b:#07x}")
    if len(plages) > 30:
        note(f"  … et {len(plages) - 30} autres zones")
    with open(base + "_image.bin", "wb") as f:
        f.write(img)

    # 2. DME
    ligne = Ds2(args.port, journal)
    ligne.trace = True
    dme = Dme(ligne, note)
    efface = False
    try:
        note(f"IDENT : {hexa(ligne.ident())}")
        v = dme.tension()
        if v is None:
            note("tension de batterie illisible : vérifier le chargeur à la main")
        else:
            note(f"tension de batterie : {v:.1f} V")
            if v < TENSION_MIN:
                raise Refus(f"tension {v:.1f} V sous {TENSION_MIN} V : brancher le chargeur")
        try:
            relire_et_comparer(dme, lecture, note)
            note(f"calibration actuelle de la DME : {etat_calibration(dme, lecture, img)}")
            controle_fait = True
        except RefusDme as err:
            note(f"lecture refusée hors programmation ({err}) : contrôle refait après l'accès de sécurité")
            controle_fait = False

        if not args.a_blanc:
            print()
            print(f"La calibration de la DME va être EFFACÉE puis remplacée par : {nom}.")
            print("Chargeur branché, contact mis, moteur arrêté, ne pas toucher au câble pendant l'écriture.")
            reponse = entree("Pour continuer, taper ECRIRE (autre chose annule) : ").strip()
            note(f"confirmation tapée : {reponse!r}")
            if reponse != "ECRIRE":
                note("annulé, rien n'a été écrit")
                return 4

        dme.session_programmation()
        note("session de programmation ouverte (10 85 01)")
        dme.acces(7)
        note("accès de sécurité accordé (27 07 / 27 08)")
        if not controle_fait:
            relire_et_comparer(dme, lecture, note)
            note(f"calibration actuelle de la DME : {etat_calibration(dme, lecture, img)}")
        note(f"état de programmation : {decrire_etat(dme.etat())}")

        if args.a_blanc:
            note("à blanc : ni effacement ni écriture ; tout le reste a répondu")
            dme.reset()
            note("DME redémarrée (11 01)")
            return 0

        efface = True
        ecrire(dme, cal, note)
        rep = dme.controle()
        note(f"contrôle de la DME (31 02) : {hexa(rep)}")
        note(f"état de programmation : {decrire_etat(dme.etat())}")
        try:
            verifier_ecriture(dme, cal, note)
            relu = True
        except RefusDme as err:
            note(f"relecture refusée en programmation ({err}) : relecture après redémarrage")
            relu = False
        dme.reset()
        note("DME redémarrée (11 01)")
        if not relu:
            time.sleep(2.0)
            verifier_ecriture(dme, cal, note)
        note("ÉCRITURE RÉUSSIE")
        return 0
    except Refus as err:
        note(f"REFUS : {err}")
        return 3
    except (ErreurDs2, OSError) as err:
        note(f"ERREUR : {err}")
        if efface:
            note("!!! La calibration est effacée ou incomplète : le moteur ne démarrera pas.")
            note("!!! La DME répond encore en diagnostic. Ne pas couper le contact, laisser le chargeur,")
            note(f"!!! et relancer : python ecrire_calibration.py --port {args.port} --lecture {args.lecture} --origine")
        return 1
    finally:
        ligne.fermer()


if __name__ == "__main__":
    sys.exit(main())
