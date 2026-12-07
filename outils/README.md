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

## c167.py

Désassembleur C166/C167 minimal (transferts, arithmétique, sauts, appels, EXTP), avec les DPP du
programme (DPP0 = 0x1C, DPP1 = 0x24, DPP2 = 0x1D, DPP3 = 0x03). Sert à suivre le calcul
d'injection : `python -I outils/c167.py <lecture> <début> <fin>`.

## tables_demarrage.py

Retrouve dans une lecture les tables du carburant au démarrage et à froid (lancement,
après-démarrage, mise en température, pleine charge), la carte principale, la constante
d'injecteur, le temps d'injection minimal, les temps morts et les bornes d'adaptation lambda.
Chaque table est repérée dans le code de la référence 740904003EHA5 ; on cherche la même suite
d'instructions (codes et registres, adresses masquées) dans l'autre lecture. Une table n'est
donnée que si la correspondance est unique.

    python -I outils/tables_demarrage.py <référence EHA5> <lecture> [<lecture>…]

Résultat sur les lectures de référence : tout est retrouvé dans EST5 et EWS5 (même disposition
qu'EHA5) ; dans NST2 et EST6 (Cooper S), après-démarrage, carte principale, constante
d'injecteur, temps minimal, temps morts et bornes d'adaptation sont retrouvés, pas les courbes
de lancement ni la mise en température 2.

## appliquer_e85.py

Applique la proposition E85 v1 (`tutos-reprog/E85_v1.md`) à une **copie** d'une lecture :
constante d'injecteur ×1,47, carburant de lancement, amplitude d'après-démarrage, mise en
température. Refuse si une table manque ou si la lecture d'origine n'a pas ses trois sommes
justes ; recalcule la somme de calibration, revérifie les trois sommes et contrôle qu'aucun
octet n'a changé hors des tables visées.

    python -I outils/appliquer_e85.py <référence EHA5> <lecture d'origine> <sortie>

Essayé sur EHA5 et EST5 (sorties hors git) ; rien n'a été écrit dans une DME.

## `ecrire_calibration.py` : écriture de la calibration

Efface et réécrit la calibration seule (64 Ko à l'adresse 0x070000 de la DME) avec les services
de programmation du fichier BMW `EMS2K.prg`, rejoués en DS2 sur le câble comme la lecture
(transport commun : `ds2.py`). La clé de `SEED_KEY` est calculée par le script : algorithme
retrouvé dans le job et vérifié sur les 65 536 graines (`data/docs/ecriture.md`).

```
py ecrire_calibration.py --port COM5 --lecture ..\lectures\<date>_EMS2K_full.bin --origine --a-blanc
py ecrire_calibration.py --port COM5 --lecture ..\lectures\<date>_EMS2K_full.bin --origine
py ecrire_calibration.py --port COM5 --lecture ..\lectures\<date>_EMS2K_full.bin --image E85_v1.bin
```

- `--lecture` : la lecture complète d'origine de **cette** DME, jamais modifiée.
- `--origine` : réécrit la calibration de la lecture à l'identique (premier essai conseillé) ;
  `--image` : écrit la calibration d'une image modifiée ; `--corriger-somme` recalcule sa somme.
- `--a-blanc` : session de programmation, clé et contrôles, sans effacer ni écrire.
- Refuse : image invalide (taille, table CRC, sommes), autre logiciel, un octet changé hors de
  la calibration, blocs du programme relus dans la DME différents de la lecture, tension sous
  12,5 V, confirmation autre que `ECRIRE`.
- Après écriture : contrôle par la DME (`31 02`), état (`31 03`), relecture de la calibration
  comparée octet par octet, redémarrage (`11 01`).
- Journal de chaque télégramme et copie de l'image écrite dans `lectures/` (hors git).
- En cas d'échec après l'effacement, le script affiche la commande pour réécrire l'origine.

Essayé seulement contre la DME simulée, jamais sur la voiture.

## `dme_simulee.py`, `test_ecriture.py` : essais sans voiture

`dme_simulee.py` : fausse DME sur pseudo-terminal (écho du câble, services de lecture et de
programmation, clé, refus, coupure au milieu d'un transfert) et image EMS2000 de synthèse aux
sommes justes, sans aucune donnée BMW.

```
python3 -m unittest outils/test_ecriture.py -v
```
