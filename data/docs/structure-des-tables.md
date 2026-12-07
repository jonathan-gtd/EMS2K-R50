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

Les adresses de routine ci-dessous sont celles des logiciels 740904003 (EHA5, EST5, NST2, EWS5).
Dans **740A08003EHM2** (la Mini), toute la bibliothèque est **0x2F0 plus loin** (0x2170 → 0x2460,
0x2380 → 0x2670…), sauf d'autres routines comme 0x3A9A (→ 0x3AD6). `ems2k_tables.decalage_routines`
trouve ce décalage seul, par le nombre d'appels des huit routines connues, et le catalogue ramène
chaque appel aux adresses de référence. `tables_demarrage.py` ajoute un dernier recours : signature
courte sans les routines appelées ni le numéro de bit des BCLR/BSET, gardée si elle tombe exactement
là où l'attend le repère voisin déjà trouvé.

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
| 0x256C | axe A, octets, **sans interpolation** (cherche la case, garde l'indice) | comme 0x2170 |
| 0x24E6 | axe B, octets, sans interpolation (garde aussi le nombre de colonnes) | comme 0x2112 |
| 0x248C | axe A, mots, sans interpolation | 1 mot de compte, puis n mots |
| 0x2526 | courbe d'octets par paliers (case de l'axe A, sans interpolation) | n octets |
| 0x2558, 0x25A4 | courbe de mots par paliers | n mots |
| 0x2538 | carte d'octets par paliers (A × B) | nA lignes de nB octets |
| 0x24C4 | carte de mots par paliers (A × B) | nA lignes de nB mots |

Les routines « par paliers » servent surtout au démarrage (carburant de lancement selon la
température d'eau).

Une routine d'axe lit une valeur d'entrée en RAM (registre R14 chargé juste avant) et mémorise
la position trouvée ; la routine de table suivante utilise la ou les dernières positions. Le
type de chaque routine de table se déduit de la place qu'occupent ses tables : les tables sont
rangées bout à bout, et l'écart jusqu'à la table suivante vaut nA × nB × (1 ou 2) octets.

Exemple, temps mort des injecteurs (740904003NST2) : `MOV R12,#0x05FC ; MOV R13,#0x1D ;
CALLS 0x0A,0x2170` (axe de tension à 0x745FC, valeurs à partir de 0x745FD, l'adresse publiée
par Tb205gti), puis `MOV R12,#0x0972 ; MOV R13,#0x1F ; CALLS 0x0A,0x2342` (courbe de 8 mots à
0x7C972).

## Tables lues par descripteur

Certaines tables ne sont pas désignées par R12/R13 mais par un **descripteur** de 12 octets
rangé dans le programme (page DPP1 = 0x24, soit 0x90000, à 0x10000 + décalage dans le
fichier) : trois couples (décalage, page) pour les données, l'axe X et l'axe Y. Le code charge
`MOV R12,#descripteur`, les deux entrées dans R13 et R14, puis appelle la routine :

| Routine (segment 0x0A) | Format |
|---|---|
| 0x2C9C | axes d'octets (X, Y) ; données en mots, lignes = X, nY mots par ligne ; interpolation |
| 0x25B8 | axes de mots (compte sur un mot) ; données en mots, lignes = X ; interpolation |
| 0x3020, 0x26D2, 0x2802, 0x289A | autres formats, non décrits (accélération, phase d'injection) |

Exemples (740904003EHA5) : mise en température 1, descripteur 0x93336 → données 0x7C42C, axe X
0x745A4 (température d'eau), axe Y 0x745AB (compteur) ; pleine charge, descripteur 0x932FE →
données 0x7C93C, axe X 0x74D4E (régime), axe Y 0x75172 (charge).

## Calcul du temps d'injection

Suivi dans 740904003EHA5 avec `outils/c167.py` (fonctions 0x57056, 0x5097E, 0x5686C). Les noms
de variables sont leurs adresses en RAM.

1. **Base** (fonction 0x57056) : masse = charge (`E450`) × carte principale (0x7C494, régime ×
   charge) / 32768 (routine 0x0A:0x3A9A) ; puis × constante d'injecteur (0x70D02) et mise à
   l'échelle → temps de base `E682`. C'est le seul endroit du code qui lit la constante
   d'injecteur.
2. **Film mural** (même fonction) : deux réservoirs (rapide et lent) avec leur part et leur
   constante de temps, selon l'état du moteur (octet `C4B3`), l'accélération ou la
   décélération (bit 42.12) et la température d'eau → correction transitoire `E680`.
3. **Assemblage** (fonction 0x5097E) :

       ti = E682 × E3CE / 32768            facteur lambda multiplicatif (boucle + adaptation)
          + E3D2                           adaptation additive (zones, voir plus bas)
          [× E1AA / 16384 si bit 0D.5]     intervention de diagnostic
          × (1 + E528 + E530 + E532 + …)   enrichissements, en fraction de ti
          + E540 − E1E4 + E680             lancement, purge du canister, film mural
       ti ≥ 0x70D32 (temps minimal), puis + temps mort (F856) → E51C

   Les enrichissements s'ajoutent chacun quand son bit est levé : après-démarrage `E528`
   (16384 = +100 %), mise en température `E530` et `E532` (idem), pleine charge `E534`
   (65536 = +100 %), accélération `C472`, constante 0x707C4.
4. **Temps mort** (fonction 0x5686C) : courbe 0x7C484 selon la tension, plus la courbe voisine
   0x7C474 selon l'octet RAM `C32B` (entrée non identifiée) → `F856`.

## Entrées en RAM

| Variable | Grandeur | Codage | Comment on le sait |
|---|---|---|---|
| `E47C` | régime | mot = tr/min | axe 0x74D4E ; comparé à 0x15E0 = 5600 tr/min |
| `C414` | régime | octet × 32 tr/min | axes 0x745E7, 0x74602 |
| `E450` / `E451` | charge | mot / son octet haut | axes 0x75172 et 0x745F0 |
| `C45D` | température d'eau | octet × 0,75 − 48 °C | sonde CAN `F9C8` linéarisée par 0x7BF18 (axe 0x750EE, 32 points) |
| `C45F` | température d'eau au démarrage | idem | copie de `C45D` au démarrage |
| `C460` | température d'air d'admission | octet, échelle à confirmer | sonde CAN `F9CA` linéarisée par 0x77B94 (axe 0x751D2), filtrée |
| `C4A7` | tension batterie | octet × 0,1129 V | axe des temps morts |
| `E52C` | compteur depuis le démarrage | mot, +1 par passage | axe 0x7518C |

La courbe 0x7BF18, donnée sur le forum comme linéarisation du capteur de pression (fichier
d'un autre logiciel), est dans EHA5 celle de la sonde de **température d'eau**.

## Adaptation lambda

Fonction 0x40162 (EHA5) : un tableau de zones (`E3CC`…, indexé), chaque zone bornée par l'un de
deux couples de constantes, 0x70760 / 0x70762 ou 0x70764 / 0x7076A, selon un bit de la zone ;
seuil de température d'eau 0x70607 au début de la fonction. L'échelle des bornes et le couple
qui s'applique à chaque zone ne sont pas établis.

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
- Les tables lues par descripteur avec les routines 0x3020, 0x26D2, 0x2802 et 0x289A ne sont pas
  décrites ; la carte d'avance selon régime et débit d'air des captures d'adriancl est peut-être
  parmi elles.
- L'unité de la charge (`E450`) et l'échelle de l'air d'admission (`C460`) ne sont pas établies.
- Les tables du film mural sont localisées (fonction 0x57056) mais leurs échelles ne sont pas
  établies.
