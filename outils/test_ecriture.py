"""Essais de ecrire_calibration.py (et du transport commun) contre la DME simulée, sans voiture.

    python3 -m unittest outils/test_ecriture.py -v

Images de synthèse (dme_simulee.image_synthese) : aucune donnée BMW.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ds2  # noqa: E402
import ecrire_calibration as ec  # noqa: E402
from dme_simulee import DmeSimulee, image_synthese  # noqa: E402
from lire_flash import sommes  # noqa: E402

ds2.REGENERATION = 0.0  # pas de pause de 100 ms entre télégrammes sur la fausse ligne


def modifiee(img: bytes, decalage: int = 0x70D02, valeur: bytes = b"\x34\x12") -> bytes:
    """Copie de img avec quelques octets de calibration changés et la somme recalculée."""
    out = bytearray(img)
    out[decalage:decalage + len(valeur)] = valeur
    return ec.corriger_somme(bytes(out), img)


class Essais(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="ems2k_")
        self.origine = image_synthese(1)
        self.lecture = self.fichier("lecture.bin", self.origine)
        self.dmes: list[DmeSimulee] = []

    def tearDown(self):
        for d in self.dmes:
            d.fermer()
        shutil.rmtree(self.dossier, ignore_errors=True)

    def fichier(self, nom: str, contenu: bytes) -> str:
        chemin = os.path.join(self.dossier, nom)
        with open(chemin, "wb") as f:
            f.write(contenu)
        return chemin

    def dme(self, image: bytes | None = None, **kw) -> DmeSimulee:
        d = DmeSimulee(image or self.origine, **kw)
        self.dmes.append(d)
        return d

    def lancer(self, dme: DmeSimulee, *args: str, reponse: str = "ECRIRE") -> tuple[int, str]:
        tampon = io.StringIO()
        with redirect_stdout(tampon):
            code = ec.main(["--port", dme.port, "--lecture", self.lecture, "--sortie", self.dossier, *args],
                           entree=lambda _: reponse)
        return code, tampon.getvalue()

    def services(self, dme: DmeSimulee) -> list[int]:
        return [t[4] for t in dme.journal]

    # --- transport commun ------------------------------------------------------------------------

    def test_lecture_essai(self):
        d = self.dme()
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lire_flash.py"),
                            "--port", d.port, "--essai", "--sortie", self.dossier], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("essai réussi", r.stdout)

    # --- clé ------------------------------------------------------------------------------------

    def test_cle_exemples_du_job(self):
        # couples relevés en exécutant le job SEED_KEY de EMS2K.prg (mode 7)
        for graine, cle in ((0x1234, 0xA645), (0x3039, 0x7251), (0xCE70, 0x7F2E), (0x0ADE, 0xB068)):
            self.assertEqual(ec.cle(graine), cle, f"graine {graine:04X}")

    # --- image ------------------------------------------------------------------------------------

    def test_image_de_synthese_valide(self):
        self.assertTrue(all(c == r for c, r in sommes(self.origine).values()))

    def test_refus_hors_calibration(self):
        img = bytearray(modifiee(self.origine))
        img[0x20000] ^= 0xFF
        chemin = self.fichier("mauvaise.bin", img)
        code, sortie = self.lancer(self.dme(), "--image", chemin)
        self.assertEqual(code, 3)
        self.assertIn("REFUS", sortie)

    def test_refus_somme_fausse_puis_correction(self):
        img = bytearray(self.origine)
        img[0x70D02] ^= 0x55
        chemin = self.fichier("somme_fausse.bin", img)
        code, sortie = self.lancer(self.dme(), "--image", chemin, "--a-blanc")
        self.assertEqual(code, 3)
        self.assertIn("somme calibration fausse", sortie)
        code, sortie = self.lancer(self.dme(), "--image", chemin, "--a-blanc", "--corriger-somme")
        self.assertEqual(code, 0, sortie)

    def test_refus_autre_logiciel(self):
        autre = image_synthese(1, b"740904003EST5")
        chemin = self.fichier("autre.bin", autre)
        code, sortie = self.lancer(self.dme(), "--image", chemin)
        self.assertEqual(code, 3)

    def test_refus_autre_dme(self):
        d = self.dme(image_synthese(2))  # la DME n'est pas celle de la lecture
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 3)
        self.assertIn("pas la lecture de cette DME", sortie)
        self.assertNotIn(0x31, self.services(d))

    def test_refus_tension_basse(self):
        d = self.dme(tension=11.9)
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 3)
        self.assertIn("chargeur", sortie)
        self.assertNotIn(0x10, self.services(d))

    def test_annulation_sans_confirmation(self):
        d = self.dme()
        code, sortie = self.lancer(d, "--origine", reponse="oui")
        self.assertEqual(code, 4)
        self.assertNotIn(0x10, self.services(d))

    # --- déroulés -----------------------------------------------------------------------------

    def test_a_blanc_n_efface_rien(self):
        d = self.dme()
        code, sortie = self.lancer(d, "--origine", "--a-blanc")
        self.assertEqual(code, 0, sortie)
        s = self.services(d)
        self.assertIn(0x27, s)
        self.assertFalse({0x34, 0x36, 0x37} & set(s))
        self.assertNotIn(bytes([0x31, 0x01]), [t[4:6] for t in d.journal])
        self.assertEqual(bytes(d.flash), self.origine)

    def test_ecriture_origine(self):
        d = self.dme()
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 0, sortie)
        self.assertIn("ÉCRITURE RÉUSSIE", sortie)
        self.assertEqual(bytes(d.flash), self.origine)
        # un téléchargement par morceau de 4 Ko non vide de 0x70000-0x7EFFF, 32 blocs de 128 octets
        pleins = sum(self.origine[a:a + 0x1000] != b"\xFF" * 0x1000 for a in range(0x70000, 0x7F000, 0x1000))
        self.assertEqual(self.services(d).count(0x34), pleins)
        self.assertEqual(self.services(d).count(0x37), pleins)
        self.assertEqual(self.services(d).count(0x36), 32 * pleins)

    def test_ecriture_image_modifiee(self):
        img = modifiee(self.origine)
        chemin = self.fichier("e85.bin", img)
        d = self.dme()
        code, sortie = self.lancer(d, "--image", chemin)
        self.assertEqual(code, 0, sortie)
        self.assertEqual(bytes(d.flash), img)
        self.assertEqual(bytes(d.flash[:0x70000]), self.origine[:0x70000])  # programme intact

    def test_lecture_protegee_avant_acces(self):
        d = self.dme(lecture_protegee=True)
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 0, sortie)
        self.assertIn("contrôle refait après l'accès de sécurité", sortie)

    def test_refus_cle(self):
        d = self.dme()
        d.refus[0x27] = 0x35  # première demande d'accès refusée
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 1)
        self.assertNotIn("calibration est effacée", sortie)
        self.assertEqual(bytes(d.flash), self.origine)

    def test_refus_telechargement_apres_effacement(self):
        d = self.dme()
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 0)
        d2 = self.dme()
        d2.refus[0x34] = 0x22
        code, sortie = self.lancer(d2, "--origine")
        self.assertEqual(code, 1)
        self.assertIn("relancer", sortie)

    def test_coupure_puis_reprise_par_origine(self):
        img = modifiee(self.origine)
        chemin = self.fichier("e85.bin", img)
        d = self.dme()
        d.couper_apres = 100  # le câble lâche au 101e bloc
        code, sortie = self.lancer(d, "--image", chemin)
        self.assertEqual(code, 1)
        self.assertIn("calibration est effacée ou incomplète", sortie)
        self.assertIn("--origine", sortie)
        self.assertNotEqual(bytes(d.flash[0x70000:0x80000]), self.origine[0x70000:0x80000])
        # la DME répond de nouveau (câble rebranché) avec sa flash à moitié écrite : on réécrit l'origine
        d2 = self.dme(bytes(d.flash), cle_cal=self.origine[0x7F000:0x80000])
        code, sortie = self.lancer(d2, "--origine")
        self.assertEqual(code, 0, sortie)
        self.assertIn("effacée", sortie)  # état constaté avant l'écriture
        self.assertEqual(bytes(d2.flash), self.origine)

    def test_effacement_refuse_apres_interruption(self):
        d = self.dme()
        d.ecrite_depuis_reset = True  # un téléchargement précédent a été coupé
        code, sortie = self.lancer(d, "--origine")
        self.assertEqual(code, 0, sortie)
        self.assertIn("redémarrage de la DME (11 01)", sortie)
        self.assertEqual(bytes(d.flash), self.origine)


# --- la vraie lecture de la Mini, si elle est là (lectures/ est hors git) ----------------------------

VRAIE_LECTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lectures", "2026-12-07_EMS2K_full.bin")


@unittest.skipUnless(os.path.exists(VRAIE_LECTURE), "pas de lecture de la Mini dans lectures/")
class VraieLecture(Essais):
    """Mêmes passages contre la lecture de la Mini (EHM2, en-tête de calibration à 0x7EFD8)."""

    def setUp(self):
        super().setUp()
        with open(VRAIE_LECTURE, "rb") as f:
            self.origine = f.read()
        self.lecture = self.fichier("lecture.bin", self.origine)

    def test_somme_ailleurs_qu_en_77fe0(self):
        img = modifiee(self.origine)
        self.assertTrue(all(c == r for c, r in sommes(img).values()))
        self.assertEqual(img[0x77FE0:0x78000], self.origine[0x77FE0:0x78000])


if __name__ == "__main__":
    unittest.main()
