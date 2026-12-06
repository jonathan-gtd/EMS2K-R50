# EMS2K — DME de la Mini R50 (W10, Siemens EMS2000)

But : une calibration E85 dans la DME, pour retirer le boîtier flexfuel.

| Dossier | Contenu |
|---|---|
| `docs/` | ce qu'on sait de l'EMS2000 : mémoire, sommes de contrôle, cartographies connues, sources |
| `lectures/` | lectures de la DME (**hors git**, fichiers BMW) |
| `xdf/` | définitions TunerPro de la lecture de cette voiture |
| `outils/` | lecture par DS2 (`READ_MEMORY` de `EMS2K.prg`), contrôles |

Chaîne prévue, sans logiciel payant :

1. Lecture de la flash par `READ_MEMORY` (0x70000-0xEFFFF, 254 octets par demande), câble K+DCAN.
2. XDF construit sur la lecture (sources publiques + demande à l'auteur d'ArtifactTuner,
   https://github.com/valdis-RS/ArtifactTuner/issues/6).
3. Modification dans TunerPro ou ArtifactTuner, somme de contrôle de la calibration recalculée.
4. Écriture de la calibration avec WinKFP (script `A_EMS2K.ipo`, données EMS2K sur Monstera).
