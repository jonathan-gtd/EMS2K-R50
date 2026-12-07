# Guide Flash ECU — Siemens EMS2000 (MINI R50)

> Lecture, modification et reprogrammation de l'EMS2000, avec des outils gratuits.
> Statut : lecture (07/12/2026, 31 min) et réécriture de l'origine (07/12/2026, relue identique) faites sur la Mini.

---

## Vue d'ensemble

```
Lecture DS2 (outils/lire_flash.py, READ_MEMORY)
        │
        ▼
  TunerPro + data/XDF/EMS2K_R50_740A08003EHM2.xdf (la Mini)  ──► Édition
        │
        ▼
  BIN modifié, somme de calibration recalculée par outils/corriger_somme.py
        │
        ▼
  outils/ecrire_calibration.py (ou WinKFP)  ──► EMS2000 reprogrammée (calibration seule)
```

---

## 1. Matériel

| | |
|---|---|
| Câble | K+DCAN USB (FTDI FT232R) ; la DME répond sur la broche 7 |
| Alimentation | chargeur de batterie branché pendant toute l'opération |
| Logiciels | Python 3 + pyserial, TunerPro ; WinKFP (données EMS2K) seulement pour le chemin A |

## 2. Lecture

1. Contact mis, moteur arrêté, chargeur branché.
2. `python outils/lire_flash.py --port COMx --essai` : identification et un bloc. Vérifie
   que la DME accepte `READ_MEMORY` sans accès de sécurité.
3. `python outils/lire_flash.py --port COMx` : 0x70000-0xEFFFF, environ 2 000 demandes
   (10 à 15 min), deux lectures identiques par bloc, reprise possible.
4. Le script contrôle la table CRC à 0x11232 et les trois sommes : une lecture n'est bonne
   que si les trois sont justes. Garder la lecture d'origine à part, jamais modifiée.

## 3. Cartographie

`python outils/trouver_tables.py <référence> <lecture>` retrouve les tables connues dans la
lecture de la voiture ; reporter les adresses dans le XDF si elles diffèrent.

## 4. Modification

TunerPro avec le XDF ; une seule chose à la fois, versionnée (`E85_v1`, `E85_v2`…), comme
pour la MSV70. Recalculer la somme de la calibration (outil du dépôt ou ArtifactTuner).

## 5. Écriture

Détails et preuves : [data/docs/ecriture.md](../data/docs/ecriture.md).

**Ce qui est établi** (jobs BMW exécutés contre une DME simulée, rien d'écrit sur une voiture) :

- la calibration est à l'adresse ECU **0x070000, 64 Ko** (un secteur de la flash) ; le job de
  téléchargement accepte 0x070000-0x0EFFFF ;
- `SEED_KEY` 7 calcule lui-même la clé : aucun outil payant ;
- `DATA_LOESCHEN` efface la calibration seule, le démarrage et le programme restent ;
- pas de signature attendue, seulement la somme de calibration (0x77FE0) contrôlée par
  `CHECK_REPROG_DEPENDING` — à confirmer au premier essai.

**Chemin A — WinKFP (comme la MSV70)** : script de programmation `05EMS2K.IPO`, SGBD
`02EMS2K.prg`, `.0DA` d'origine du logiciel de la Mini modifié avec
`outils/bin_vers_0da.py --modele ORIGINE.0da --origine lecture.bin --modifie E85_v1.bin --sortie E85_v1.0da`.
Dépend des données EMS2K de Monstera.

**Chemin B — `outils/ecrire_calibration.py` (recommandé)** : les services des jobs de
`EMS2K.prg` rejoués en Python sur le câble K+DCAN, comme la lecture. Ni WinKFP, ni `.0DA`, ni
EDIABAS : la clé de `SEED_KEY` est recalculée par le script (algorithme retrouvé dans le job,
vérifié sur les 65 536 graines possibles).

```
START_DIAGNOSTIC_SESSION 0x85     10 85 01
SEED_KEY 7                        27 07 / 27 08 <clé>
DATA_LOESCHEN                     31 01            calibration seule
FLASH_SCHREIBEN_ADRESSE           34 07 00 00 00 01 00 00
FLASH_SCHREIBEN × 263             36 <250 octets>  (dernier : 36 octets)
FLASH_SCHREIBEN_ENDE              37
CHECK_REPROG_DEPENDING            31 02            doit répondre positivement
REPORT_REPROG_STATUS              31 03
relecture 0x070000-0x07FFFF       23 …             comparée octet par octet
SG_RESET                          11 01
```

**Ordre conseillé, une étape à la fois** (chargeur branché, contact mis, moteur arrêté) :

1. **Lecture** (section 2), gardée telle quelle : `lectures/<date>_EMS2K_full.bin`.
2. **À blanc** : session, clé, contrôles, sans effacer ni écrire. Prouve la clé et la liaison.
   ```
   python outils/ecrire_calibration.py --port COMx --lecture lectures/<date>_EMS2K_full.bin --origine --a-blanc
   ```
3. **Réécriture de l'origine à l'identique** : premier vrai effacement, sans rien changer au
   moteur. Si ça échoue, on sait que la voiture n'y est pour rien.
   ```
   python outils/ecrire_calibration.py --port COMx --lecture lectures/<date>_EMS2K_full.bin --origine
   ```
4. **E85_v1**, boîtier flexfuel retiré :
   ```
   python outils/ecrire_calibration.py --port COMx --lecture lectures/<date>_EMS2K_full.bin --image E85_v1.bin
   ```
   `--corriger-somme` recalcule la somme de calibration d'une image modifiée dans TunerPro
   (refusé si l'en-tête de la somme a été touché).

**Garde-fous du script** (tous bloquants) : image EMS2000 de 512 Ko valide (table CRC, trois
sommes) ; même logiciel que la lecture ; démarrage et programme identiques à la lecture à
l'octet près, seule la calibration diffère ; huit blocs du programme relus dans la DME et
comparés à la lecture (sinon ce n'est pas cette DME) ; tension batterie au moins 12,5 V ;
confirmation tapée `ECRIRE` ; relecture de la calibration écrite. Journal complet de chaque
télégramme et copie de l'image écrite dans `lectures/`.

Durée estimée à 9600 bauds : 2 à 3 min de transfert et autant de relecture (non mesurée sur la
voiture). Essayé seulement contre une DME simulée (`outils/test_ecriture.py`), jamais sur une voiture.

**Retour arrière** : une écriture interrompue laisse la calibration effacée ou incomplète (le
moteur ne démarre pas) mais la DME répond encore en diagnostic ; le script l'affiche et donne la
commande : relancer avec `--origine` sans couper le contact. Dernier recours :
mode boot du C167 en ouvrant le boîtier (non vérifié).

**Avant le premier essai, sur Monstera** : copier `02EMS2K.prg`, lister `NFS\DATA\EMS2K` et
`NFS\SGDAT` (PABD), récupérer le `.0DA` d'origine du logiciel de la Mini (liste complète dans
[data/docs/ecriture.md](../data/docs/ecriture.md), section « À vérifier sur Monstera »).

Filets de sécurité : chargeur de batterie, lecture d'origine complète vérifiée, et le boîtier
flexfuel, à remettre en cas de problème.

## 6. Contrôle

BimmerData, profil Moteur : corrections court et long terme proches de 0 sans le boîtier,
sondes lambda, démarrage à froid, cliquetis.
