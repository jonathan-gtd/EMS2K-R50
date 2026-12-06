# EMS2000 : comment le code lit ses tables

Relevé le 07/12/2026 sur cinq logiciels EMS2000 dont les trois sommes de contrôle sont justes :
740904003NST2, 740904003EST5, 740904003EWS5, 740903003EST6 (fichiers publiés sur
nefariousmotorsports, sujet 9441) et 740904003EHA5 (lecture puce d'une Cooper 2003
automatique, remise en ordre, voir plus bas). Les fichiers eux-mêmes restent hors du dépôt.
Le code de cette méthode est dans `outils/ems2k_tables.py`.

## Pages de données

Le C167 adresse ses données par pages de 16 Ko. Le programme fixe `DPP0 = 0x1C` (0x70000) et
`DPP2 = 0x1D` (0x74000), et atteint 0x78000 et 0x7C000 par `EXTP #0x1E` et `EXTP #0x1F`.
Une constante de la page 0x70000 se lit donc avec une adresse 16 bits de 0x0000 à 0x3FFF
(`MOV Rw,mem`, octets `F2 Fn`), par exemple la constante d'injecteur.

## Appel d'une table

Pour une table, le code charge deux registres puis appelle une routine du segment 0x0A :

    MOV R12,#décalage     E6 FC lo hi
    MOV R13,#page         E6 FD 1C..1F 00
    CALLS 0x0A,routine    DA 0A lo hi

Adresse de la table = page × 0x4000 + (décalage & 0x3FFF). On retrouve ainsi environ 630 appels
et 510 tables distinctes dans chaque logiciel.

## Routines

| Routine (segment 0x0A) | Rôle | Format des données |
|---|---|---|
| 0x2170 | axe A, octets | 1 octet de compte n, puis n octets croissants |
| 0x2224 | axe A, mots | 1 octet de compte n, 1 octet de bourrage, puis n mots alignés |
| 0x2112 | axe B, octets | comme 0x2170 |
| 0x21C6 | axe B, mots | comme 0x2224 |
| 0x2380 | courbe d'octets sur l'axe A | n octets |
| 0x2342 | courbe de mots sur l'axe A | n mots |
| 0x23BE | carte d'octets A × B | nA lignes de nB octets (B varie le plus vite) |
| 0x2278 | carte de mots A × B | nA lignes de nB mots |
| 0x256C, 0x24E6, 0x2526, 0x2558, 0x2538, 0x25A4, 0x248C, 0x24C4 | non décrites | - |

Une routine d'axe lit une valeur d'entrée en RAM (registre R14 chargé juste avant) et mémorise
la position trouvée ; la routine de table suivante utilise la ou les dernières positions. Le
type de chaque routine de table se déduit de la place qu'occupent ses tables : les tables sont
rangées bout à bout, et l'écart jusqu'à la table suivante vaut nA × nB × (1 ou 2) octets.

Exemple, temps mort des injecteurs (740904003NST2) : `MOV R12,#0x05FC ; MOV R13,#0x1D ;
CALLS 0x0A,0x2170` (axe de tension à 0x745FC, valeurs à partir de 0x745FD, l'adresse publiée
par Tb205gti), puis `MOV R12,#0x0972 ; MOV R13,#0x1F ; CALLS 0x0A,0x2342` (courbe de 8 mots à
0x7C972).

## Échelles relevées

| Grandeur | Codage | Source |
|---|---|---|
| Régime, axe 8 bits | octet × 32 tr/min | concordance exacte avec l'axe des captures d'adriancl (800 à 6496 tr/min) |
| Régime, axe 16 bits | mot = tr/min | valeurs rondes (600 à 7000, 700 à 6500) |
| Température d'eau, axe 8 bits | octet × 0,75 − 48 °C | échelle Siemens usuelle, donne des axes de −30 à 88 °C ou de −40 à 94 °C : probable, à confirmer |
| Tension batterie, axe 8 bits | octet × 0,1129 V | déduit des bornes publiées 5,98 et 16,03 V (Tb205gti) |
| Avance | octet × 0,375 − 23,625 ° avant PMH | doc d'adriancl |
| Facteur sans dimension, mot | 32768 = 1,0 | valeurs centrées sur 32768 |

## D'un logiciel à l'autre

`outils/trouver_tables.py` aligne les suites d'appels de deux logiciels (même routine, mêmes
dimensions, mêmes dimensions d'axes) : 490 à 496 tables sur 513 se correspondent entre les
cinq logiciels étudiés. La constante d'injecteur, lue sans routine, se retrouve par son accès
direct juste après l'appel de la carte de correction de l'injection.

Contrôles faits :
- la constante d'injecteur retrouvée concorde avec les valeurs d'origine publiées par Tb205gti
  (Cooper S et JCW) ;
- les temps morts retrouvés décroissent avec la tension dans les cinq logiciels ;
- dans 740904003EHA5, les cartes d'avance primaire et secondaire retrouvées ont leur première
  ligne identique, case pour case, aux captures WinOLS d'adriancl (logiciel EHM2, autre Cooper
  W10) ; leur axe de régime est identique.

## Lecture puce 29F400

Une lecture faite au programmateur directement sur la puce donne des mots aux bits permutés :
les lignes de données ne sont pas câblées dans l'ordre sur le circuit. La permutation est dans
`outils/remettre_en_ordre_29f400.py`. Elle a été trouvée en faisant apparaître la table
CRC-16/ARC à 0x11232, puis en levant les ambiguïtés sur le secteur de démarrage, identique à
quelques mots près d'un logiciel à l'autre. Après remise en ordre, les trois sommes de la lecture
de la Cooper 2003 sont justes. La lecture par la prise OBD (`outils/lire_flash.py`) n'a pas ce
problème.

## Limites

- Les noms viennent de recoupements (adresses publiées, captures, rôle dans le code). Seules
  les tables du tableau « Tables identifiées » de `cartographies-connues.md` sont nommées.
- Les routines « non décrites » cachent d'autres tables, dont probablement la carte d'avance
  selon régime et débit d'air des captures d'adriancl, introuvable par cette méthode.
- Les enrichissements de démarrage, d'après-démarrage et de mise en température ne sont pas
  encore identifiés : il faut suivre le code du calcul d'injection.
