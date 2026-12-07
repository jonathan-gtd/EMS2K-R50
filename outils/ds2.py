"""Liaison DS2 avec la DME Siemens EMS2000, telle que la parle le fichier BMW EMS2K.prg.

Module commun de lire_flash.py et ecrire_calibration.py.

Câble K+DCAN à puce FTDI vu comme port série, 9600 bauds, 8 bits, parité paire, 1 stop. Le câble
renvoie l'écho de chaque octet envoyé (une seule ligne K) : il est relu et comparé avant
d'attendre la réponse.

    requête : B8 13 F7 <n> <n octets> <xor>
    réponse : B8 F7 13 <n> <n octets> <xor>      longueur totale = n + 5
    <xor>   : OU exclusif de tous les octets qui précèdent
    refus   : 7F <service> <code> ; le code 78 (réponse en attente) annonce la vraie réponse.

Temps de INITIALISIERUNG : attente de la réponse 2000 ms, régénération 100 ms entre la fin d'une
réponse et la requête suivante, fin de télégramme 20 ms.
"""

from __future__ import annotations

import time

TESTEUR = 0xF7
DME = 0x13
FORMAT = 0xB8

ATTENTE_REPONSE = 2.0  # s, INITIALISIERUNG
REGENERATION = 0.100  # s
OCTET = 11 / 9600  # s par octet (8 bits + parité + départ + arrêt)

CODES_NEGATIFS = {
    0x10: "refus général",
    0x11: "service non supporté",
    0x12: "sous-fonction non supportée",
    0x13: "longueur ou format incorrect",
    0x22: "conditions non remplies",
    0x31: "adresse hors plage",
    0x33: "accès de sécurité refusé",
    0x35: "clé invalide",
    0x36: "trop d'essais de clé",
    0x37: "délai avant nouvel essai de clé",
    0x70: "téléchargement refusé",
    0x71: "transfert suspendu",
    0x72: "erreur de programmation",
    0x73: "numéro de bloc incorrect",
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


def telegramme(donnees: bytes) -> bytes:
    tel = bytes([FORMAT, DME, TESTEUR, len(donnees)]) + donnees
    return tel + bytes([xor(tel)])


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
        self.trace = False  # chaque télégramme dans le journal

    def fermer(self) -> None:
        self.ser.close()

    def _lire(self, n: int, delai: float) -> bytes:
        fin = time.monotonic() + delai
        buf = bytearray()
        while len(buf) < n and time.monotonic() < fin:
            buf += self.ser.read(n - len(buf))
        return bytes(buf)

    def echange(self, donnees: bytes, attente: float = ATTENTE_REPONSE, attente_max: float = 60.0) -> bytes:
        """Envoie un télégramme, renvoie les données de la réponse (sans en-tête ni xor).

        [attente] : délai de chaque réponse ; [attente_max] : durée totale acceptée tant que la
        DME répond « réponse en attente » (78), pour un effacement par exemple.
        """
        pause = self.derniere_reponse + REGENERATION - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        tel = telegramme(donnees)
        self.ser.reset_input_buffer()
        self.ser.write(tel)
        self.ser.flush()
        if self.trace:
            self.journal.write(f"  > {hexa(tel[:16])}{' …' if len(tel) > 16 else ''} ({len(tel)} octets)\n")
        echo = self._lire(len(tel), len(tel) * OCTET + 0.5)
        if echo != tel:
            raise ErreurDs2(f"écho incorrect : envoyé {hexa(tel[:12])}…, relu {hexa(echo[:12])}…")
        debut = time.monotonic()
        while True:
            tete = self._lire(4, attente)
            if len(tete) < 4:
                raise ErreurDs2(f"pas de réponse à {hexa(tel[:12])} (reçu {hexa(tete)})")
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
            if self.trace:
                self.journal.write(f"  < {hexa(rep[:16])}{' …' if len(rep) > 16 else ''} ({len(rep)} octets)\n")
            corps = rep[4:-1]
            if len(corps) >= 3 and corps[0] == 0x7F:
                if corps[2] == 0x78:  # réponse en attente : la vraie réponse suit
                    if time.monotonic() - debut > attente_max:
                        raise ErreurDs2(f"toujours « réponse en attente » après {attente_max:.0f} s")
                    continue
                raise RefusDme(corps[1], corps[2])
            if not corps or corps[0] != donnees[0] + 0x40:
                raise ErreurDs2(f"réponse inattendue à {hexa(donnees[:8])} : {hexa(corps[:12])}")
            return corps

    # --- services lus dans les jobs de EMS2K.prg -----------------------------------------------

    def ident(self) -> bytes:
        """IDENT : 1A 80."""
        return self.echange(bytes([0x1A, 0x80]))[2:]

    def session(self, mode: int) -> None:
        """START_DIAGNOSTIC_SESSION : 10 <mode> (81 standard, 86 développement) ; programmation : voir ecrire_calibration."""
        self.echange(bytes([0x10, mode]))

    def lire_memoire(self, adresse: int, longueur: int) -> bytes:
        """READ_MEMORY : 23 <adresse 24 bits> <longueur 1-254> -> 63 <données>."""
        corps = self.echange(bytes([0x23, (adresse >> 16) & 0xFF, (adresse >> 8) & 0xFF, adresse & 0xFF, longueur]))
        donnees = corps[1:]
        # au cas où la DME répète l'adresse avant les données
        if len(donnees) == longueur + 3 and donnees[:3] == bytes([(adresse >> 16) & 0xFF, (adresse >> 8) & 0xFF, adresse & 0xFF]):
            donnees = donnees[3:]
        if len(donnees) != longueur:
            raise ErreurDs2(f"{len(donnees)} octets reçus au lieu de {longueur} à {adresse:#07x}")
        return donnees
