# EMS2K — MINI R50 (W10, Siemens EMS2000)

Lecture, cartographie et calibration E85 du calculateur Siemens EMS2000 de la MINI R50, pour
remplacer le boîtier flexfuel. Même démarche que le dépôt
[MSV70-9PPL921S](https://github.com/jonathan-gtd/MSV70-9PPL921S) de la BMW E90, avec des
outils gratuits uniquement.

---

## Contenu

| Dossier | Description |
|---|---|
| [docs/](docs/) | Ce qu'on sait de l'EMS2000 : mémoire, accès DS2, sommes de contrôle, cartographies publiées par version de logiciel, sources |
| [outils/](outils/README.md) | Lecture de la flash par DS2 (`READ_MEMORY` du fichier `EMS2K.prg`), contrôle des sommes, recherche des tables d'une version à l'autre |
| [xdf/](xdf/) | Définition TunerPro de l'EMS2000 (en construction, chaque table avec sa version de logiciel et sa source) |

Les lectures de calculateur et les fichiers récupérés sur les forums ne sont **pas** dans ce
dépôt (`lectures/`, `sources/` sont exclus).

---

## Véhicule cible

| | |
|---|---|
| Modèle | MINI R50 (2001-2006) |
| Moteur | W10B16 (1598 cm³, atmosphérique) |
| Calculateur | Siemens EMS2000 (EMS2K), Infineon C167, flash 512 Ko |
| Diagnostic | DS2, 9600 bauds 8E1, prise OBD broche 7 (DME) ; le combiné `KOMBIR50` est sur la broche 8 |
| Logiciel | à lire sur la voiture |

---

## Chaîne de reprogrammation (gratuite)

1. **Lecture** : `outils/lire_flash.py` lit 0x70000-0xEFFFF par blocs de 254 octets avec un
   câble K+DCAN (FTDI), deux lectures par bloc, puis contrôle les trois sommes CRC-16/ARC.
2. **Cartographie** : XDF construit sur la lecture, en retrouvant les tables connues d'autres
   versions (`outils/trouver_tables.py`).
3. **Modification** : TunerPro, somme de la calibration recalculée.
4. **Écriture** : WinKFP (script `A_EMS2K.ipo`), calibration seule.
5. **Contrôle** : BimmerData (corrections lambda court et long terme, démarrage à froid).

Pistes E85 : mise à l'échelle de l'injection (« Global Fuel Scale Multiplier », « Injectors
scaling »), enrichissement au lancement et à froid, avance.

---

## Sources

- Fil « Maps study for Mini Cooper R50 and R53 Siemens EMS2000 », nefariousmotorsports.com (topic 9441).
- [ArtifactTuner](https://github.com/valdis-RS/ArtifactTuner) : sommes de contrôle de l'EMS2000.
- Fichiers EDIABAS `EMS2K.prg` / `KOMBIR50.prg` (non fournis).
