# Guide Flash ECU — Siemens EMS2000 (MINI R50)

> Lecture, modification et reprogrammation de l'EMS2000, avec des outils gratuits.
> Statut : lecture prête (testée sur une DME simulée) ; écriture : séquence et adresses établies, jamais essayée.

---

## Vue d'ensemble

```
Lecture DS2 (outils/lire_flash.py, READ_MEMORY)
        │
        ▼
  TunerPro + data/XDF/EMS2K_R50.xdf  ──► Édition
        │
        ▼
  BIN modifié (somme de calibration 0x77FE0 recalculée)
        │
        ▼
  WinKFP (A_EMS2K.ipo)  ──► EMS2000 reprogrammée (calibration seule)
```

---

## 1. Matériel

| | |
|---|---|
| Câble | K+DCAN USB (FTDI FT232R) ; la DME répond sur la broche 7 |
| Alimentation | chargeur de batterie branché pendant toute l'opération |
| Logiciels | Python 3 + pyserial, TunerPro, WinKFP (données EMS2K), EDIABAS (`EMS2K.prg`) |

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

**Chemin B — jobs de `EMS2K.prg` enchaînés** (EDIABAS ou EdiabasLib, gratuits), sans `.0DA` :

```
START_DIAGNOSTIC_SESSION 0x85
SEED_KEY 7
DATA_LOESCHEN
FLASH_SCHREIBEN_ADRESSE 0x070000;0x10000
FLASH_SCHREIBEN × 263 (250 octets, calibration du BIN modifié)
FLASH_SCHREIBEN_ENDE
CHECK_REPROG_DEPENDING        → doit être OKAY
SG_RESET
```

Le script de ce chemin reste à écrire et à essayer d'abord sur la lecture d'origine
(réécrire l'identique) avant toute calibration modifiée.

**Retour arrière** : une écriture interrompue laisse la DME en boot, toujours joignable en
diagnostic (`REPORT_REPROG_STATUS`) ; on réécrit la calibration d'origine. Dernier recours :
mode boot du C167 en ouvrant le boîtier (non vérifié).

**Avant le premier essai, sur Monstera** : copier `02EMS2K.prg`, lister `NFS\DATA\EMS2K` et
`NFS\SGDAT` (PABD), récupérer le `.0DA` d'origine du logiciel de la Mini (liste complète dans
[data/docs/ecriture.md](../data/docs/ecriture.md), section « À vérifier sur Monstera »).

Filets de sécurité : chargeur de batterie, lecture d'origine complète vérifiée, et le boîtier
flexfuel, à remettre en cas de problème.

## 6. Contrôle

BimmerData, profil Moteur : corrections court et long terme proches de 0 sans le boîtier,
sondes lambda, démarrage à froid, cliquetis.
