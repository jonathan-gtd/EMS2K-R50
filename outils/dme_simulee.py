"""Fausse DME EMS2000 sur un pseudo-terminal, pour essayer lire_flash.py et ecrire_calibration.py
sans voiture.

Elle se comporte comme le câble K+DCAN branché sur la DME : écho de chaque octet envoyé, puis la
réponse DS2 au format de EMS2K.prg (B8 F7 13 <n> … <xor>). Les services sont ceux des jobs de
EMS2K.prg ; leurs réponses sont celles qu'attendent ces jobs (relevées avec l'interpréteur EDIABAS
de BimmerData), pas celles d'une vraie DME, qui restent à voir sur la voiture.

Mémoire : READ_MEMORY 0x070000-0x07FFFF = calibration (fichier 0x70000-0x7FFFF), 0x080000-0x0EFFFF =
fichier 0x00000-0x6FFFF. L'effacement remet la calibration à FF ; une écriture interrompue la
laisse incomplète.

Pannes simulables : refus d'un service (code au choix), coupure après N blocs transférés,
lecture de la flash protégée tant que l'accès de sécurité n'est pas accordé.
"""

from __future__ import annotations

import os
import random
import threading

import ecrire_calibration as ec
from ds2 import xor
from lire_flash import ARC, TAILLE_FICHIER, crc_arc, mot, sommes

CAL = (0x70000, 0x7FFFF)


def adresse_vers_fichier(adresse: int) -> int:
    return adresse if 0x70000 <= adresse <= 0x7FFFF else adresse - 0x80000


class DmeSimulee:
    def __init__(self, image: bytes, *, tension: float = 13.8, lecture_protegee: bool = False,
                 cle_cal: bytes | None = None):
        self.flash = bytearray(image)
        self.tension = tension
        self.lecture_protegee = lecture_protegee
        self.session = 0x81
        self.deverrouillee = False
        self.graine = 0
        self.telechargement: list[int] | None = None  # [adresse fichier, octets restants]
        self.ecrite_depuis_reset = False  # un 36 accepté depuis le dernier 11 01
        # zone 0x7F000-0x7FFFF que la DME réécrit elle-même au 31 02 (clé de calibration) ; par
        # défaut celle de l'image de départ
        self.cle_cal = cle_cal if cle_cal is not None else bytes(image[0x7F000:0x80000])
        self.effacee = False
        self.refus: dict[int, int] = {}  # service -> code négatif (une fois)
        self.couper_apres: int | None = None  # nombre de transferts 36 avant de ne plus répondre
        self.transferts = 0
        self.muette = False
        self.journal: list[bytes] = []
        self.maitre, esclave = os.openpty()
        self.port = os.ttyname(esclave)
        self._esclave = esclave
        self._fin = False
        self._fil = threading.Thread(target=self._boucle, daemon=True)
        self._fil.start()

    def fermer(self) -> None:
        self._fin = True
        for fd in (self.maitre, self._esclave):
            try:
                os.close(fd)
            except OSError:
                pass

    # --- ligne -----------------------------------------------------------------------------------

    def _boucle(self) -> None:
        buf = bytearray()
        while not self._fin:
            try:
                buf += os.read(self.maitre, 512)
            except OSError:
                return
            while len(buf) >= 4:
                if buf[0] != 0xB8:
                    del buf[0]
                    continue
                total = buf[3] + 5
                if len(buf) < total:
                    break
                tel = bytes(buf[:total])
                del buf[:total]
                os.write(self.maitre, tel)  # écho du câble (ligne K unique)
                if self.muette or xor(tel[:-1]) != tel[-1]:
                    continue
                self.journal.append(tel)
                corps = self.repondre(tel[4:-1])
                if corps is None:
                    continue
                for c in corps:
                    rep = bytes([0xB8, 0xF7, 0x13, len(c)]) + c
                    os.write(self.maitre, rep + bytes([xor(rep)]))

    # --- services ----------------------------------------------------------------------------------

    def _non(self, s: int, code: int) -> list[bytes]:
        return [bytes([0x7F, s, code])]

    def repondre(self, d: bytes) -> list[bytes] | None:
        s = d[0]
        if s in self.refus:
            return self._non(s, self.refus.pop(s))
        if s == 0x1A:
            return [bytes([0x5A, 0x80]) + b"7519308" + b"\x00" * 8]
        if s == 0x21 and d[1:2] == b"\x13":
            return [bytes([0x61, 0x13]) + self.enregistrement_13()]
        if s == 0x23:
            adresse = (d[1] << 16) | (d[2] << 8) | d[3]
            n = d[4]
            if not (0x70000 <= adresse and adresse + n - 1 <= 0xEFFFF):
                return self._non(s, 0x31)
            if self.lecture_protegee and not self.deverrouillee:
                return self._non(s, 0x33)
            o = adresse_vers_fichier(adresse)
            return [bytes([0x63]) + bytes(self.flash[o:o + n])]
        if s == 0x10:
            self.session = d[1]
            self.deverrouillee = False
            return [bytes([0x50, d[1]])]
        if s == 0x27:
            if d[1] % 2 == 1:
                if self.session != 0x85:
                    return self._non(s, 0x22)
                self.graine = random.randrange(1, 0x10000)
                return [bytes([0x67, d[1], self.graine >> 8, self.graine & 0xFF])]
            cle = (d[2] << 8) | d[3]
            if cle != ec.cle(self.graine):
                return self._non(s, 0x35)
            self.deverrouillee = True
            return [bytes([0x67, d[1], 0x34])]
        if s == 0x31:
            if not self.deverrouillee:
                return self._non(s, 0x33)
            if d[1] == 0x01:  # DATA_LOESCHEN
                if self.ecrite_depuis_reset:  # comme la vraie DME après un téléchargement interrompu
                    return self._non(s, 0x22)
                self.flash[CAL[0]:CAL[1] + 1] = b"\xFF" * (CAL[1] - CAL[0] + 1)
                self.effacee = True
                return [bytes([0x7F, 0x31, 0x78]), bytes([0x7F, 0x31, 0x78]), bytes([0x71, 0x01])]
            if d[1] == 0x02:  # CHECK_REPROG_DEPENDING : la DME réécrit sa clé (0x7F000-0x7FFFF)
                if not self.calibration_juste():
                    return self._non(s, 0x22)
                self.flash[CAL[0] + 0xF000:CAL[1] + 1] = self.cle_cal
                return [bytes([0x71, 0x02])]
            if d[1] == 0x03:  # REPORT_REPROG_STATUS
                v = (1 << 5) | (1 << 7) | (1 << 8) | (1 << 11)
                v |= (1 << 12) if self.calibration_juste() else (1 << 2)
                return [bytes([0x71, 0x03, v >> 8, v & 0xFF])]
            return self._non(s, 0x12)
        if s == 0x34:
            if not (self.deverrouillee and self.effacee):
                return self._non(s, 0x22)
            adresse = (d[1] << 16) | (d[2] << 8) | d[3]
            taille = (d[5] << 16) | (d[6] << 8) | d[7]
            # comme la vraie DME (07/12/2026) : 32 Ko au plus par demande, sinon 7F 34 40 ;
            # taille 0 = demande de la longueur de bloc (BLOCKLAENGE_MAX), réponse 74 FB
            if taille > 0x8000 or adresse + max(taille, 1) > 0x07F000:
                return self._non(s, 0x40)  # 0x07F000-0x07FFFF : zone de la DME
            if not 0x070000 <= adresse or adresse + taille > 0x080000:
                return self._non(s, 0x31)
            self.telechargement = [CAL[0] + adresse - 0x070000, taille]
            return [bytes([0x74, 0xFB])]
        if s == 0x36:
            if self.telechargement is None:
                return self._non(s, 0x22)
            self.transferts += 1
            if self.couper_apres is not None and self.transferts > self.couper_apres:
                self.muette = True
                return None
            data = d[1:]
            a, reste = self.telechargement
            if len(data) > reste:
                return self._non(s, 0x31)
            if any(b != 0xFF for b in self.flash[a:a + len(data)]):
                return self._non(s, 0x72)  # flash non effacée à cet endroit
            self.flash[a:a + len(data)] = data
            self.ecrite_depuis_reset = True
            self.telechargement = [a + len(data), reste - len(data)]
            return [bytes([0x76])]
        if s == 0x37:
            if self.telechargement is None:
                return self._non(s, 0x22)
            if self.telechargement[1] != 0:
                return self._non(s, 0x79)  # comme la vraie DME : octets annoncés non reçus
            self.telechargement = None
            return [bytes([0x77])]
        if s == 0x11:
            self.ecrite_depuis_reset = False
            self.session = 0x81
            self.deverrouillee = False
            self.telechargement = None
            return [bytes([0x51, 0x01])]
        return self._non(s, 0x11)

    def enregistrement_13(self) -> bytes:
        """Réponse à 21 13 (STATUS_UBATT) portant self.tension, au format lu par le job."""
        return ec.enregistrement_tension(self.tension)

    def calibration_juste(self) -> bool:
        calc, rangee = sommes(bytes(self.flash))["calibration"]
        return calc == rangee and calc >= 0


# --- image de synthèse : une EMS2000 valide sans aucune donnée BMW -------------------------------

def _poser_mot(img: bytearray, i: int, v: int) -> None:
    img[i] = v & 0xFF
    img[i + 1] = (v >> 8) & 0xFF


def _poser_pointeur(img: bytearray, i: int, adresse: int) -> None:
    _poser_mot(img, i, adresse & 0xFFFF)
    _poser_mot(img, i + 2, adresse >> 16)


def image_synthese(graine: int = 1, logiciel: bytes = b"740904003EHA5") -> bytes:
    """512 Ko aléatoires portant la table CRC-16/ARC à 0x11232 (disposition EHA5) et les trois en-têtes de sommes
    aux emplacements de l'EMS2000 (data/docs/memoire-et-checksums.md), sommes justes."""
    rnd = random.Random(graine)
    img = bytearray(rnd.getrandbits(8) for _ in range(TAILLE_FICHIER))
    for i, v in enumerate(ARC):
        _poser_mot(img, 0x11232 + 2 * i, v)
    img[0x10200:0x10200 + len(logiciel)] = logiciel
    img[0x70100:0x70100 + len(logiciel)] = logiciel
    # démarrage : 0x00000-0x3ECF, somme en 0x3ED4, départ en 0x3FE6
    _poser_pointeur(img, 0x3ED8, 0x00000)
    _poser_pointeur(img, 0x3EDC, 0x03ECF)
    # programme : 0x10100-0x6FFFF, somme en 0x10010, départ pointé par 0x10B9C
    _poser_mot(img, 0x10012, 1)
    _poser_pointeur(img, 0x10014, 0x10100)
    _poser_pointeur(img, 0x10018, 0x6FFFF)
    _poser_pointeur(img, 0x10B9C, 0x10B80)
    _poser_pointeur(img, 0x10BA4, 0x91232)  # table CRC, adresse DME
    _poser_pointeur(img, 0x10BB8, 0x77FE0)  # en-tête de la somme de calibration
    # calibration : 0x70000-0x77FDF et 0x78000-0x7FFFF, somme en 0x77FE0, départ pointé par 0x10BBC
    _poser_pointeur(img, 0x10BBC, 0x10B90)
    img[0x77FE2] = 2
    _poser_pointeur(img, 0x77FE4, 0x70000)
    _poser_pointeur(img, 0x77FE8, 0x77FDF)
    _poser_pointeur(img, 0x77FEC, 0x78000)
    _poser_pointeur(img, 0x77FF0, 0x7EFFF)  # comme la Mini : la somme s'arrête avant la zone de la DME
    _poser_mot(img, 0x3ED4, crc_arc(img, mot(img, 0x3FE6), [(0x00000, 0x03ECF)]))
    _poser_mot(img, 0x10010, crc_arc(img, mot(img, 0x10B80), [(0x10100, 0x6FFFF)]))
    _poser_mot(img, 0x77FE0, crc_arc(img, mot(img, 0x10B90), [(0x70000, 0x77FDF), (0x78000, 0x7EFFF)]))
    out = bytes(img)
    assert all(c == r for c, r in sommes(out).values()), "image de synthèse : sommes fausses"
    return out
