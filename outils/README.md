# Outils

## `lire_flash.py` : lecture de la flash par la prise de diagnostic

Lit les 512 Ko de flash de l'EMS2000 avec le service `READ_MEMORY` du fichier BMW `EMS2K.prg`,
rejoué directement en DS2 sur le câble K+DCAN. Le format des télégrammes est décrit en tête du
script et dans `data/docs/memoire-et-checksums.md`.

Sur Monstera (Windows), avec Python 3 :

```
py -m pip install pyserial
py lire_flash.py --port COM5 --essai     REM IDENT + un bloc : la DME accepte-t-elle ?
py lire_flash.py --port COM5             REM lecture complète
```

- **Avant** : chargeur de batterie branché, contact mis, moteur arrêté. Fermer Tool32, INPA,
  NCS Expert et tout ce qui utilise le port COM du câble. Le numéro du port est dans le
  Gestionnaire de périphériques, rubrique « Ports (COM et LPT) », « USB Serial Port ».
- **Durée** : environ 2 065 demandes de 254 octets à 9600 bauds, lues deux fois chacune, soit
  environ 30 min. `--simple` lit une seule fois, environ 15 min, sans vérification croisée.
- **Reprise** : une coupure ou un abandon laisse un fichier `.etat`. Relancer la même commande,
  le même jour ou avec le même `--prefixe`, reprend où on s'était arrêté.
- **Résultat** dans `lectures/` (hors git) : `<date>_EMS2K_brut.bin`, `<date>_EMS2K_full.bin` et
  le journal `<date>_EMS2K.log`. En fin de lecture, le journal dit quel fichier a la table
  CRC-16/ARC à 0x11232, donc le bon ordre, et si les trois sommes de contrôle sont justes : c'est
  la preuve que la lecture est complète.
- Le script **ne fait que lire** : `IDENT`, une session si on la demande, `READ_MEMORY`. Il
  n'envoie ni effacement ni écriture.

Testé sans voiture le 06/12/2026, contre une fausse DME sur pseudo-terminal : écho, réponses,
reprise d'un bloc mal lu, arrêt propre sur refus 0x33. Il reste à le valider sur la vraie DME.

### Si la DME refuse (code 33, « accès de sécurité refusé »)

1. Réessayer avec une session : `--session 0x86` (développement), puis `--session 0x81`.
2. Sinon, il faut l'accès de sécurité (`SEED_KEY` de `EMS2K.prg`, `27 03` ou `27 07`). La clé est
   calculée **dans le job** de l'SGBD, et le script ne sait pas la calculer. Il faut alors passer
   par EDIABAS, qui exécute les jobs : `SEED_KEY` puis les `READ_MEMORY` dans la même session.

## Pourquoi pas une variante PowerShell / EDIABAS d'emblée

- Python rejoue en direct les quelques télégrammes nécessaires. Il ne dépend ni de la
  configuration d'EDIABAS (`EDIABAS.INI`, interface `STD:OBD`), ni d'une DLL 32 bits.
- La variante EDIABAS (PowerShell 32 bits, `api32.dll` : `__apiInit`, `__apiJob`,
  `__apiResultBinary`…) n'apporte qu'une chose : le calcul de clé de `SEED_KEY`, fait par le job.
  On ne l'écrira que si l'essai montre que l'accès est nécessaire. Les signatures de `api32.dll`
  se vérifient alors sur Monstera, qui est éteinte aujourd'hui : écrire ce code sans pouvoir
  l'essayer serait le deviner.
- BimmerData n'est pas une option pour cette lecture. Chaque job lancé par son API demande une
  confirmation sur le téléphone, et sa garde de sécurité bloque `SEED_KEY`.

## `trouver_tables.py` : retrouver les tables connues dans une autre lecture

```
python3 -I outils/trouver_tables.py REFERENCE.bin LECTURE.bin [--tout]
```

Construit le catalogue des tables des deux images à partir du code (`ems2k_tables.py`), aligne
les deux suites d'appels et donne, pour chaque table nommée de la référence, son adresse dans la
lecture, sa forme et ses axes. La référence nommée est le logiciel 740904003NST2 (fichier
« 07547301 » de nefariousmotorsports, hors dépôt). `--tout` liste toutes les tables alignées.
Ne lit que les fichiers, n'écrit rien. Méthode : `data/docs/structure-des-tables.md`.

## `remettre_en_ordre_29f400.py` : lecture faite directement sur la puce

```
python3 -I outils/remettre_en_ordre_29f400.py LECTURE_PUCE.bin SORTIE.bin
```

Une lecture faite au programmateur sur la puce 29F400 a les bits de ses mots permutés ; le
script les remet dans l'ordre du processeur et contrôle les trois sommes. Inutile pour une
lecture faite par la prise de diagnostic avec `lire_flash.py`.
