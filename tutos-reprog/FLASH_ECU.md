# Guide Flash ECU — Siemens EMS2000 (MINI R50)

> Lecture, modification et reprogrammation de l'EMS2000, avec des outils gratuits.
> Statut : lecture prête (testée sur une DME simulée), écriture à valider.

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

WinKFP, script `A_EMS2K.ipo`, données de programmation EMS2K de BMW comme modèle.
**À valider avant le premier essai** : format du fichier de données à produire à partir du
BIN modifié, et absence de contrôle de signature sur ce calculateur de 2001.

Filets de sécurité : la lecture d'origine, les fichiers BMW d'origine de l'EMS2K, et le
boîtier flexfuel, à remettre en cas de problème.

## 6. Contrôle

BimmerData, profil Moteur : corrections court et long terme proches de 0 sans le boîtier,
sondes lambda, démarrage à froid, cliquetis.
