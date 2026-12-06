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
et dit lequel contient la table du CRC-16/ARC à 0x11232, puis contrôle les trois sommes de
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

TESTEUR = 0xF7
DME = 0x13
FORMAT = 0xB8

ATTENTE_REPONSE = 2.0  # s, INITIALISIERUNG
REGENERATION = 0.100  # s
OCTET = 11 / 9600  # s par octet (8 bits + parité + départ + arrêt)

DEBUT_FLASH = 0x70000
FIN_FLASH = 0xEFFFF  # incluse
TAILLE_FICHIER = 0x80000
TABLE_CRC = 0x11232

CODES_NEGATIFS = {
    0x10: "refus général",
    0x11: "service non supporté",
    0x12: "sous-fonction non supportée",
    0x13: "longueur ou format incorrect",
    0x22: "conditions non remplies",
    0x31: "adresse hors plage",
    0x33: "accès de sécurité refusé",
    0x35: "clé invalide",
    0x78: "réponse en attente",
}


class ErreurDs2(Exception):
    pass


class RefusDme(ErreurDs2):
    def __init__(self, service: int, code: int):
        self.service = service
        self.code = code
        super().__init__(f"refus du service {service:02X} : code {code:02X} ({CODES_NEGATIFS.get(code, 'inconnu')})")


def xor(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x


def hexa(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


class Ds2:
    """Une ligne K en DS2 au format de l'EMS2K, avec écho du câble."""

    def __init__(self, port: str, journal):
        import serial  # pyserial

        self.ser = serial.Serial(port, 9600, bytesize=8, parity=serial.PARITY_EVEN, stopbits=1, timeout=0.01)
        # comme EdiabasLib pour un câble K+DCAN FTDI en DS2 : DTR et RTS au repos
        try:
            self.ser.dtr = False
            self.ser.rts = False
        except OSError as err:  # port sans lignes de contrôle (adaptateur, essai)
            journal.write(f"DTR/RTS non réglables : {err}\n")
        self.journal = journal
        self.derniere_reponse = 0.0

    def fermer(self) -> None:
        self.ser.close()

    def _lire(self, n: int, delai: float) -> bytes:
        fin = time.monotonic() + delai
        buf = bytearray()
        while len(buf) < n and time.monotonic() < fin:
            buf += self.ser.read(n - len(buf))
        return bytes(buf)

    def echange(self, donnees: bytes) -> bytes:
        """Envoie un télégramme, renvoie les données de la réponse (sans en-tête ni xor)."""
        attente = self.derniere_reponse + REGENERATION - time.monotonic()
        if attente > 0:
            time.sleep(attente)
        tel = bytes([FORMAT, DME, TESTEUR, len(donnees)]) + donnees
        tel += bytes([xor(tel)])
        self.ser.reset_input_buffer()
        self.ser.write(tel)
        self.ser.flush()
        echo = self._lire(len(tel), len(tel) * OCTET + 0.5)
        if echo != tel:
            raise ErreurDs2(f"écho incorrect : envoyé {hexa(tel)}, relu {hexa(echo)}")
        while True:
            tete = self._lire(4, ATTENTE_REPONSE)
            if len(tete) < 4:
                raise ErreurDs2(f"pas de réponse à {hexa(tel)} (reçu {hexa(tete)})")
            if tete[:3] != bytes([FORMAT, TESTEUR, DME]):
                self._lire(300, 0.2)
                raise ErreurDs2(f"en-tête inattendu {hexa(tete)}")
            n = tete[3]
            reste = self._lire(n + 1, (n + 1) * OCTET + 0.3)
            rep = tete + reste
            if len(reste) < n + 1:
                raise ErreurDs2(f"réponse incomplète : {hexa(rep[:12])}… ({len(rep)} / {n + 5} octets)")
            if xor(rep[:-1]) != rep[-1]:
                raise ErreurDs2(f"somme XOR fausse : {hexa(rep[:12])}…")
            self.derniere_reponse = time.monotonic()
            corps = rep[4:-1]
            if len(corps) >= 3 and corps[0] == 0x7F:
                if corps[2] == 0x78:  # réponse en attente : la vraie réponse suit
                    continue
                raise RefusDme(corps[1], corps[2])
            if not corps or corps[0] != donnees[0] + 0x40:
                raise ErreurDs2(f"réponse inattendue à {hexa(donnees)} : {hexa(corps[:12])}")
            return corps

    def ident(self) -> bytes:
        return self.echange(bytes([0x1A, 0x80]))[2:]

    def session(self, mode: int) -> None:
        self.echange(bytes([0x10, mode]))

    def lire_memoire(self, adresse: int, longueur: int) -> bytes:
        corps = self.echange(bytes([0x23, (adresse >> 16) & 0xFF, (adresse >> 8) & 0xFF, adresse & 0xFF, longueur]))
        donnees = corps[1:]
        # au cas où la DME répète l'adresse avant les données
        if len(donnees) == longueur + 3 and donnees[:3] == bytes([(adresse >> 16) & 0xFF, (adresse >> 8) & 0xFF, adresse & 0xFF]):
            donnees = donnees[3:]
        if len(donnees) != longueur:
            raise ErreurDs2(f"{len(donnees)} octets reçus au lieu de {longueur} à {adresse:#07x}")
        return donnees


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


def a_la_table_crc(img: bytes) -> bool:
    return len(img) == TAILLE_FICHIER and all(mot(img, TABLE_CRC + 2 * i) == ARC[i] for i in range(256))


def sommes(img: bytes) -> dict[str, tuple[int, int]]:
    """{nom: (calculée, rangée)} pour démarrage, programme, calibration."""

    def plages(base: int, nombre: int) -> list[tuple[int, int]]:
        if nombre > 64:
            raise IndexError("trop de plages")
        return [(pointeur_long(img, base + 8 * k), pointeur_long(img, base + 4 + 8 * k)) for k in range(nombre)]

    entetes = {
        "démarrage": (0x3ED4, lambda: mot(img, 0x3FE6), lambda: [(pointeur_long(img, 0x3ED8), pointeur_long(img, 0x3EDC))]),
        "programme": (0x10010, lambda: mot(img, pointeur_long(img, 0x10B9C)), lambda: plages(0x10014, mot(img, 0x10012))),
        "calibration": (0x77FE0, lambda: mot(img, pointeur_long(img, 0x10BBC)), lambda: plages(0x77FE4, img[0x77FE2])),
    }
    out = {}
    for nom, (rangee_a, depart, pl) in entetes.items():
        try:
            d, p = depart(), pl()
            if not p or any(not (0 <= a <= b < len(img)) for a, b in p):
                raise IndexError("plage hors du fichier")
            out[nom] = (crc_arc(img, d, p), mot(img, rangee_a))
        except IndexError:  # en-tête non reconnu : pas une image EMS2000 complète
            out[nom] = (-1, mot(img, rangee_a))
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
                note(f"table CRC-16/ARC trouvée à 0x11232 dans {nom} : c'est le bon ordre")
                for somme, (calc, rangee) in sommes(img).items():
                    etat_somme = "juste" if calc == rangee else "FAUSSE (ou en-tête non reconnu)"
                    note(f"  somme {somme} : calculée {calc:#06x}, rangée {rangee:#06x} -> {etat_somme}")
            else:
                note(f"pas de table CRC-16/ARC à 0x11232 dans {nom}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
