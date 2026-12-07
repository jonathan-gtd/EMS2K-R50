# EMS2000 : mémoire, accès par diagnostic, sommes de contrôle

Ce que l'on sait de la DME Siemens EMS2000 (« EMS2K ») des Mini R50/R52/R53 d'avant 07/2004,
avant d'avoir lu celle de la voiture. **Rien ici n'est encore vérifié sur notre DME** : chaque
point se contrôle sur la première lecture (voir la fin).

Abréviations des sources, en bas de page : **[NEF]** fil « Maps study for Mini Cooper R50 and R53
Siemens EMS2000 » de nefariousmotorsports, **[ECU]** fil « Need damos for siemens ems 2000 »
d'ecuedit, **[MHH]** fil « need Siemens EMS 2000 damos » de MHH Auto (copie archive.org de 2017),
**[RMF]** guide Remapify, **[AT]** dépôt ArtifactTuner, **[PRG]** commentaires du fichier BMW
`EMS2K.prg` (diagnostic, 9600 bauds) relus localement, **[SIM]** essai de l'interpréteur EDIABAS
de BimmerData sur `EMS2K.prg` (télégrammes produits par le job, sans voiture).

## Matériel

| Fait | Source | Statut |
|---|---|---|
| Processeur Infineon C167 (C167CR), petit-boutiste | [RMF], [NEF] (désassemblage IDA « C167CR ») | deux sources |
| Flash 512 Ko (29F400), une lecture complète fait 512 Ko | [NEF], [RMF] | deux sources |
| Pas de RAM externe sur la carte | [NEF] (AG) | à vérifier |
| Calculateur à capteur de pression (MAP) + température d'air, pas de débitmètre | [NEF] (AG) | à vérifier |
| Pression d'essence 3,5 bar (pas 3 bar) | [NEF] (Tb205gti, 2024) | à vérifier |
| Mode boot (broche à souder) pour lire et écrire hors OBD ; obligatoire seulement pour la zone protégée (antidémarrage) | [NEF] | deux auteurs du même fil |

## Organisation de la mémoire

- **Fichier de 512 Ko, base 0.** Les cartographies citées sont toutes entre 0x70000 et 0x7FFFF
  ([NEF], [ECU]) : c'est la **calibration**. [AT] corrige uniquement une somme sur
  0x70000–0x7FFFF, qu'il appelle « cal ».
- **Pointeurs de données (DPP)** relevés au désassemblage [NEF], fichier EMS2K :
  `dpp0 = 0x1C` (page 0x70000), `dpp1 = 0x24` (page 0x90000), `dpp2 = 0x1D` (page 0x74000),
  `dpp3 = 3` (RAM interne), d'après dream3R. Une première liste avec `dpp1 = 0x3B` venait de
  réglages MS43, ce que le fil reconnaît ensuite. **À vérifier**.
- **Adressage paginé** : le programme n'adresse jamais directement ses tables, il passe par
  des pages. Les outils qui listent les références depuis le code ne trouvent donc presque rien
  ([RMF]). Les axes sont des « réserves » partagées entre plusieurs tables ([AT], notes de conception).
- **Pointeurs longs** (mot d'offset puis mot de segment) : une adresse ≥ 0x80000 correspond à
  l'offset de fichier − 0x80000 ([AT]). Le programme voit donc la flash à 0x80000–0xFFFFF.
- Autres repères publiés, à confirmer sur notre fichier :

| Adresse (fichier) | Contenu | Source |
|---|---|---|
| 0x3EE7 | octet de l'antidémarrage (EWS), zone protégée, écriture en mode boot seulement | [NEF] (AG) |
| 0x8000 | numéro de châssis (VIN) codé | [NEF] (adriancl) |
| 0x77EE0, 0x77FA0 | marques « NOREAD » | [NEF] (adriancl) |
| 0x77FE0 | somme de contrôle de la calibration | [NEF] (Cloudforce) et [AT] : deux sources |
| 0x70127 / 0x7015C | compteurs anti-rebond des défauts (incrément / maximum), fichier de ddillenger (Cooper S) | [NEF] (Cloudforce) |
| 0x7BF18 | linéarisation du capteur MAP, « most probably », même fichier | [NEF] (Cloudforce) |

## Accès par la prise de diagnostic (fichier BMW `EMS2K.prg`)

Le fichier de diagnostic BMW suffit pour **lire** toute la flash, sans outil payant :

- Protocole **DS2** (concept 0x0006), 9600 bauds, 8 bits, parité paire, 1 stop. Paramètres de
  `INITIALISIERUNG` : attente standard 2000 ms, régénération 100 ms, fin de télégramme 20 ms
  ([PRG], vu le 06/12/2026 sur la voiture : la DME répond en DS2 par BimmerData 0.5.0).
- Télégrammes au format KWP2000 encapsulé, somme XOR sur tout le télégramme ([SIM]) :
  - requête : `B8 13 F7 <n> <n octets> <xor>` ;
  - réponse : `B8 F7 13 <n> <n octets> <xor>` ; longueur totale = n + 5.
- `READ_MEMORY` ([PRG]) lit une plage par adresse sur 24 bits, de 1 à 254 octets par demande.
  Plages données par le fichier : IRAM 0xF600–0xFDFF, XRAM 0xE000–0xE7FF, « EEPROM »
  0x4000–0x7FFF, EXRAM 0xC000–0xDFFF, **FLASH 0x70000–0xEFFFF** (512 Ko).
  - Requête ([SIM]) : service `23`, adresse sur 3 octets (poids fort d'abord), longueur.
    Exemple pour 254 octets à 0x70000 : `B8 13 F7 05 23 07 00 00 FE 83`.
  - Réponse attendue : `B8 F7 13 <1+L> 63 <L octets> <xor>`. Le job prend les données juste après
    `63` ([SIM]). Il reste à vérifier sur la vraie DME que l'adresse n'est pas répétée.
  - Correspondance entre l'adresse demandée et l'offset du fichier : **inconnue**. Hypothèse
    retenue : offset = adresse modulo 0x80000. 0x70000–0x7FFFF donne alors la calibration, et
    0x80000–0xEFFFF le reste, cohérent avec les pointeurs longs de [AT]. Le script de lecture
    écrit les deux ordres et cherche la table CRC (voir plus bas) pour trancher.
- Accès de sécurité : `SEED_KEY` (`27 07` programmation, `27 03` atelier… [PRG], [SIM]).
  On ne sait pas encore si `READ_MEMORY` sur la flash l'exige. Des forums affirment que des
  outils du commerce lisent toute la flash par OBD ([NEF] : Galletto, MPPS ; [MHH]).
- Sessions : `START_DIAGNOSTIC_SESSION` envoie `10 <mode>`, avec 0x81 standard, 0x83 fin de
  chaîne, 0x86 développement, 0x85 programmation à 9600 bauds et 0xFF programmation à 62,5 kbauds
  ([PRG], [SIM]).
- Écriture : `FLASH_SCHREIBEN_ADRESSE` vise 0x108000–0x13FFFF ([PRG]). On ne s'en sert pas : on
  écrira avec WinKFP et son script `A_EMS2K.ipo` (Monstera).

## Sommes de contrôle

Description tirée du code et de la doc publics de [AT] (`src/checksums/ems2k.js`,
`docs/2026-10-24-xdf-map-editor-design.md`). Son auteur dit les avoir validées sur ses fichiers.
**Le dépôt n'a pas de licence : son code n'est pas recopié ici.**

- Trois sommes **CRC-16/ARC** : polynôme réfléchi 0xA001, valeur de départ propre à chaque somme,
  octets traités un par un, résultat rangé en mot petit-boutiste.
- Une table de 256 mots du CRC se trouve dans le fichier, à l'emplacement désigné par le pointeur
  long à **0x10BA4** : 0x11232 en EHA5, EST5, EWS5 ; 0x11242 en NST2 ; **0x11382 sur la Mini
  (740A08003EHM2)**. Elle permet de reconnaître une image EMS2000 et de vérifier l'ordre d'une
  lecture.
- Chaque somme a un en-tête : où la somme est rangée, où lire sa valeur de départ, et une liste de
  plages (début et fin inclus, en pointeurs longs de 8 octets par plage) :

| Somme | Rangée à | Valeur de départ | Plages |
|---|---|---|---|
| démarrage | 0x3ED4 | mot à 0x3FE6 | une plage, pointeurs à 0x3ED8 et 0x3EDC |
| programme | 0x10010 | mot pointé par le pointeur long à 0x10B9C | nombre = mot à 0x10012, plages à partir de 0x10014 |
| calibration | **pointée par le pointeur long à 0x10BB8** : 0x77FE0 (EHA5), 0x7EFD8 (Mini EHM2) | mot pointé par le pointeur long à 0x10BBC | nombre = octet à en-tête + 2, plages à partir de en-tête + 4 |

Les pointeurs de 0x10B9C à 0x10BBC sont à la même place dans tous les logiciels vus ; ce qu'ils
désignent change. Les outils les suivent au lieu de supposer 0x11232 et 0x77FE0
(`lire_flash.table_crc`, `lire_flash.entete_calibration`).

- Après une modification de cartographie, seule la somme **de la calibration** est à recalculer.
  [AT] refuse volontairement de toucher aux deux autres. Une modification hors calibration est
  hors de notre projet.
- [NEF] confirme qu'une somme de calibration existe et qu'elle est contrôlée en permanence, et
  [RMF] précise : « vérifiée en tâche de fond ».

## À contrôler sur la première lecture

1. Taille 512 Ko, et table CRC-16/ARC présente à l'emplacement pointé par 0x10BA4 dans l'ordre
   retenu (adresse modulo 0x80000). Sinon, essayer l'ordre brut. **Fait sur la Mini le
   07/12/2026 : ordre « full » (adresse modulo 0x80000), table à 0x11382, trois sommes justes.**
2. Les trois sommes recalculées égales aux sommes rangées : la lecture est alors complète et juste.
3. Numéro de logiciel de la DME : réponse à `IDENT`, et chaîne de type `7409…` / `1114…` dans la
   calibration. C'est lui qui dit quelles adresses publiées s'appliquent.
4. Les repères ci-dessus (somme de calibration, NOREAD, VIN à 0x8000…) à leur place.

## Lecture de la Mini (07/12/2026)

- `READ_MEMORY` accepté sans session ni accès de sécurité, de 0x70000 à 0xEFFFF, blocs de 254
  octets lus deux fois : 2 065 blocs en 31 minutes (câble K+DCAN, Monstera).
- Logiciel **740A08003EHM2**, programme 111442A0. Calibration : chaîne « EHM2 740P10… » en tête.
- Sommes : démarrage 0x4C8D, programme 0x3916, calibration 0x0E19 (rangée à 0x7EFD8), toutes
  justes. Plages de la calibration : 0x70094-0x77FF9 et 0x78000-0x7EF65.

## Sources

- [NEF] https://nefariousmotorsports.com/forum/index.php?topic=9441.0 (pages 0 à 120 lues le
  06/12/2026 ; pièces jointes réservées aux membres, non lues)
- [ECU] https://www.ecuedit.com/need-damos-for-siemens-ems-2000-t1129 (5 pages lues)
- [MHH] http://web.archive.org/web/20170806134257/http://mhhauto.com:80/Thread-need-Siemens-EMS-2000-damos-please
- [RMF] https://remapify.net/guides/mini-one-r50-siemens-ems2000
- [AT] https://github.com/valdis-RS/ArtifactTuner (pas de licence)
- [PRG] `EMS2K.prg` de l'installation EDIABAS (fichier BMW, gardé hors dépôt)
- [SIM] interpréteur EDIABAS de BimmerData 0.5.0 (`~/dev/BimmerData`, module `ediabas`)
