# Écriture de l'EMS2000

Ce qui est établi pour reprogrammer la calibration de l'EMS2000, et ce qui reste à vérifier.
Rien n'a encore été écrit sur une voiture.

## Deux fichiers BMW, deux chemins

| Fichier | Rôle | Concept | Où |
|---|---|---|---|
| `05EMS2K.IPO` | script de programmation WinKFP (PABD), Softing, version 0.4 « Testversion » | — | Titan `C:\EC-APPS\INPA\SGDAT` ; à chercher dans `NFS\SGDAT` sur Monstera |
| `02EMS2K.prg` | SGBD de flash utilisé par ce PABD (« Kennfeldprogrammierung KWP2000*/Flash EMS2000 ») | KWP2000* d'après son commentaire | **absent de Titan**, à prendre sur Monstera |
| `EMS2K.prg` | SGBD de diagnostic, a aussi tous les jobs de flash | DS2 (0x0006), 9600 bauds | Titan `C:\EDIABAS\Ecu`, BimmerData |
| `A_EMS2K.ipo` | script de **codage** NCS (CABI), pas de flash | — | `NFS\SGDAT`, `NCSEXPER\SGDAT` |

## Séquence du PABD `05EMS2K.IPO` (job `SG_PROGRAMMIEREN`)

Relevée dans le script (chaînes et appels, dans l'ordre) :

1. `START_DIAGNOSTIC_SESSION_HIGHBAUD` si `SCHNELLE_BAUDRATE`, sinon `START_DIAGNOSTIC_SESSION` 0x85 ;
2. `SEED_KEY` 0x07 (accès programmation) ;
3. `FLASH_LOESCHEN` ;
4. `BLOCKLAENGE_MAX` (taille de bloc) ;
5. `FLASH_SCHREIBEN_ADRESSE`, puis `FLASH_SCHREIBEN` en boucle, puis `FLASH_SCHREIBEN_ENDE` ;
6. `START_DIAGNOSTIC_SESSION_LOWBAUD` ;
7. `CHECK_REPROG_DEPENDING` ;
8. `STATUS_CODIER_CHECKSUMME` (`STATUS_CHECKSUMME_WERT`) si `TEST_CHECKSUMME` ;
9. `STOP_DIAGNOSTIC_SESSION`.

L'inscription de l'AIF (`SG_AIF_SCHREIBEN`) est un job à part : session 0x85, `SEED_KEY` 0x07,
`AIF_SCHREIBEN`, `TUNE_NR_SCHREIBEN`.

## Les mêmes étapes dans `EMS2K.prg` (DS2)

Télégrammes produits par les vrais jobs, exécutés par l'interpréteur EDIABAS de BimmerData
contre une DME simulée (requête `B8 13 F7 <n> <données> <xor>`) :

| Étape | Job | Service |
|---|---|---|
| Session programmation 9600 bauds | `START_DIAGNOSTIC_SESSION` 0x85 | `10 85 01` |
| Session programmation 62 500 bauds | `START_DIAGNOSTIC_SESSION` 0xFF | `10 85 06 00 F4 24` |
| Temps de programmation | `CHANGE_TIMING_PARAMETERS` 1 | `83 03 …` |
| Accès sécurité | `SEED_KEY` 7 | `27 07`, puis `27 08` + clé de 2 octets |
| Passage en boot | `SWITCH_TO_BOOT` | `31 FB` |
| Effacement calibration seule | `DATA_LOESCHEN` | `31 01` |
| Effacement programme + calibration | `CODE_LOESCHEN` | `31 00` |
| Demande de téléchargement | `FLASH_SCHREIBEN_ADRESSE` adresse;taille | `34 <adresse 3 octets> 00 <taille 3 octets>` |
| Transfert | `FLASH_SCHREIBEN` (250 octets) | `36 <250 octets>` |
| Fin du transfert | `FLASH_SCHREIBEN_ENDE` | `37` |
| Contrôle somme et cohérence | `CHECK_REPROG_DEPENDING` | `31 02` |
| État après une erreur | `REPORT_REPROG_STATUS` | `31 03` |
| Redémarrage | `SG_RESET` | `11 01` |

Points prouvés par cet essai :

- **La clé de `SEED_KEY` est calculée dans le job** à partir de la graine de 2 octets renvoyée
  par la DME : aucun outil extérieur n'est nécessaire.
- **Adresses de téléchargement** : le job accepte 0x070000 à 0x0EFFFF (balayage par pas de
  0x4000) et refuse tout le reste, y compris la plage 0x108000-0x13FFFF de son commentaire,
  périmé. C'est la même plage que `READ_MEMORY`.
- La calibration du fichier (0x70000-0x7FFFF, somme à 0x77FE0) est donc à l'adresse ECU
  **0x070000, 64 Ko** : un seul secteur de 64 Ko de la flash 29F400, ce que `DATA_LOESCHEN`
  efface sans toucher au démarrage ni au programme.

## Signature

Aucun signe de signature : la DME ne recalcule qu'une somme (`CHECK_REPROG_DEPENDING`,
« calculate the checksum and check the coherence system »), et les outils du forum
nefariousmotorsports écrivent des calibrations modifiées dès que la somme de calibration est
juste. Contrairement à la MSV70, pas de « RSA Delete » attendu. **À confirmer** au premier
essai par `REPORT_REPROG_STATUS` et `CHECK_REPROG_DEPENDING` = OKAY.

## Fichier de données WinKFP (.0DA)

Sur la MSV70, le `.0DA` est un en-tête de commentaires `;;clé:` suivi d'Intel HEX (types 00,
01, 02, 04 et un type 0x10 propre à BMW). `outils/bin_vers_0da.py` part du `.0DA` d'origine
du même logiciel, garde tout sauf les octets de données, y recopie ceux du BIN modifié et
recalcule la somme de chaque ligne. Il refuse un modèle d'un autre logiciel et toute
modification qui tomberait hors des données du `.0DA`. Essai aller-retour fait sur une
lecture de référence ; jamais essayé sur un vrai `.0DA` d'EMS2000.

## Chemins possibles

1. **WinKFP + PABD `05EMS2K` + `02EMS2K.prg` + `.0DA` modifié** : le chemin BMW, comme pour la
   MSV70. Il faut que les données de programmation EMS2K de Monstera contiennent le `.0DA`
   (et le `.0PA`) du logiciel de la Mini ; sinon WinKFP n'a rien à programmer.
2. **Jobs de `EMS2K.prg` enchaînés** (EDIABAS ou EdiabasLib, gratuits) : session 0x85,
   `SEED_KEY` 7, `DATA_LOESCHEN`, `FLASH_SCHREIBEN_ADRESSE` 0x070000;0x10000,
   `FLASH_SCHREIBEN` × 263 (250 octets, dernier bloc partiel selon `BLOCKLAENGE_MAX`),
   `FLASH_SCHREIBEN_ENDE`, `CHECK_REPROG_DEPENDING`, `SG_RESET`. Ne dépend d'aucun `.0DA`,
   seulement de la lecture. Le SGBD calcule la clé et gère les temps.
3. **Script Python direct** (comme `outils/lire_flash.py`) : possible, mais il faudrait
   recopier l'algorithme de clé du SGBD ; le chemin 2 l'évite.

## Retour arrière

- Seule la calibration est effacée (`DATA_LOESCHEN`) : le démarrage et le programme restent.
  Une écriture interrompue laisse une DME qui ne démarre pas le moteur mais répond encore en
  diagnostic (`REPORT_REPROG_STATUS` existe pour ce cas) : on relance l'écriture avec la
  lecture d'origine.
- Dernier recours : mode boot du C167 en ouvrant le boîtier (soudure), décrit sur
  nefariousmotorsports pour l'antidémarrage. **Non vérifié.**
- Toujours : chargeur de batterie, lecture d'origine complète et vérifiée avant toute écriture.

## À vérifier sur Monstera (192.168.2.173)

1. `C:\EC-APPS\NFS\DATA\EMS2K\` : liste complète, `.0PA`/`.0DA` (numéros, logiciels couverts),
   fichiers de description (`.PAF`, `.DAF`, `.DA2`, `.PA2`…), le nom du PABD indiqué dans leur
   en-tête.
2. `C:\EC-APPS\NFS\SGDAT\` : présence de `05EMS2K.ipo` (ou du PABD nommé dans les données).
3. `C:\EDIABAS\Ecu\` et `C:\EC-APPS\…\Ecu\` : `02EMS2K.prg` (et ses variantes), à copier pour
   relever ses jobs (`FLASH_LOESCHEN` : arguments ; `BLOCKLAENGE_MAX` ; concept et débit).
4. Le `.0DA` d'origine du logiciel de la Mini (après lecture de la voiture) : en-tête, types
   d'enregistrements, adresses couvertes (doit être 0x070000-0x07FFFF).
5. WinKFP : version, mode Expert, et si une programmation « données seules » de l'EMS2K est
   proposée.
