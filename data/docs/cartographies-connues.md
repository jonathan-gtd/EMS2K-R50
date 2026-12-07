# EMS2000 : cartographies publiées

Adresses de tables trouvées dans les sources publiques. **Une adresse ne vaut que pour la
version de logiciel indiquée.** Les Mini R50 et R53 ont plusieurs versions, et les tables
changent de place d'une version à l'autre ([ECU] : « No » à la question « même adresse pour
toutes les EMS2000 ? » ; [RMF] : One et Cooper n'ont pas leurs tables au même endroit). Aucune
adresse ci-dessous n'est vérifiée sur notre DME : on s'en sert pour **retrouver** les mêmes
tables dans notre lecture (motif des octets, forme des axes), pas pour écrire à l'aveugle.

Sources : voir `memoire-et-checksums.md` ([NEF], [ECU], [MHH], [RMF], [AT]).

## Tables identifiées par le code (07/12/2026)

Trouvées en suivant les appels de tables dans le code C167 de cinq logiciels dont les trois
sommes de contrôle sont justes, puis recoupées avec les sources publiques. Méthode :
`structure-des-tables.md` ; outil : `outils/trouver_tables.py`. **Rien n'est encore vérifié sur
la lecture de notre Mini.**

| Table | Forme | Échelle | NST2 | EST5, EWS5, EHA5 | EST6 | Confiance |
|---|---|---|---|---|---|---|
| Constante d'injecteur | mot | × 0,000030503175 ms/(mg/coup) | 0x70D50 | 0x70D02 | 0x70CD8 | forte : valeurs d'origine conformes à Tb205gti |
| Temps mort des injecteurs | courbe 8 mots, axe tension 8 bits | × 0,004 ms ; axe × 0,1129 V | 0x7C972, axe 0x745FC | 0x7C484, axe 0x745C8 | 0x7C68A, axe 0x745C7 | forte |
| Courbe voisine des temps morts | courbe 8 mots, axe 8 bits | inconnue | 0x7C962, axe 0x745F3 | 0x7C474, axe 0x745BF | 0x7C67A, axe 0x745BE | rôle inconnu |
| Carte principale de carburant (remplissage) | carte 20 × 12 mots ; axes régime (mots, tr/min) et charge (mots) | 32768 = 1,0 | 0x7C982, axes 0x74DAE / 0x751D2 | 0x7C494, axes 0x74D4E / 0x75172 | 0x7C69A, axes 0x74D82 / 0x751D0 | forte (07/12) : masse de base = charge × carte / 32768, puis × constante d'injecteur ; « Main Injection Fuel Map » / « VE Fueling » probables d'adriancl |
| Avance primaire (« Primary Spark Advance ») | carte 16 × 12 octets ; axes régime (octet × 32) et charge (octets) | × 0,375 − 23,625 ° | 0x75EE2 | 0x75E4A | 0x75EF2 | forte : identique à la capture d'adriancl dans EHA5 |
| Avance secondaire (« Secondary Spark Advance ») | idem | idem | 0x762E4 | 0x7624C | 0x762F4 | forte : idem |
| Avance « Ignition timing 2 » ou « 3 » | idem | idem | 0x76124 | 0x7608C | 0x76134 | moyenne (laquelle des deux : non établi) |
| Avance « Ignition timing 2 » ou « 3 » | idem | idem | 0x76214 | 0x7617C | 0x76224 | moyenne (idem) |
| Axes des cartes d'avance | 16 régimes, 12 charges | - | 0x74382 / 0x74393 | 0x74357 / 0x74368 | 0x74355 / 0x74366 | forte |

EST5, EWS5 et EHA5 ont la même disposition. EHA5 est une Cooper W10 2003 à boîte automatique,
la plus proche de notre voiture : c'est la disposition du XDF (`data/XDF/EMS2K_R50.xdf`).

## Carburant au démarrage et à froid (07/12/2026)

Trouvé en suivant le calcul du temps d'injection dans 740904003EHA5 (`structure-des-tables.md`,
« Calcul du temps d'injection »), puis retrouvé dans les autres logiciels par
`outils/tables_demarrage.py`. EST5 et EWS5 ont exactement les mêmes adresses qu'EHA5. « courte »
= trouvé seulement avec la petite fenêtre de signature : confiance plus faible. **Rien n'est
vérifié sur notre Mini.**

| Table | Forme, échelle | EHA5, EST5, EWS5 | NST2 | EST6 | Confiance |
|---|---|---|---|---|---|
| Carburant de lancement (temps ajouté) | 5 courbes de 8 mots × 0,004 ms, par paliers, sur l'axe d'eau 0x74142 ; principale, puis variantes selon les bits 3B.3 et 09.1 | 0x7DF8C (principale), 0x7DF9C, 0x7DFCC, 0x7DFBC, 0x7DFAC | courbe D 0x7E3B2 (courte), autres non trouvées | courbe D 0x7E202 (courte) | forte pour EHA5 : ajout direct au ti, décroît quand l'eau chauffe, nul à chaud |
| Après-démarrage, amplitude | cartes 8 × 12 octets : air d'admission × eau ; auto (bit 0A.7) / manuelle | 0x774B8 / 0x77518 ; axes 0x745D1, 0x745DA | 0x77598 / 0x775F8 ; axes 0x74605, 0x7460E | 0x77586 / 0x775E6 ; axes 0x745D0, 0x745D9 | forte |
| Après-démarrage, décroissance | cartes 6 × 12 octets : compteur depuis le démarrage × eau ; auto (bit 37.9 levé, baissé), manuelle (idem) | 0x776B8, 0x77628, 0x77700, 0x77670 ; axe compteur 0x7518C | 0x77798, 0x77708, 0x777E0, 0x77750 ; axe 0x751EC (courte) | 0x77786, 0x776F6, 0x777CE, 0x7773E ; axe 0x751EA (courte) | forte |
| Mise en température 1 (`E532`) | carte 6 × 6 mots par descripteur, eau × compteur ; 16384 = +100 % de ti ; seuil d'eau 0x705E5 | 0x7C42C ; axes 0x745A4, 0x745AB | 0x7CDE2 ; axes 0x74646, 0x7464D | non trouvée | forte : décroît avec le temps et avec la température |
| Mise en température 2 (`E530`) | idem ; seuil d'eau 0x705EF | 0x7C8F4 ; axes 0x74612, 0x74619 | non trouvée | non trouvée | moyenne : nulle à chaud, déclencheur (bit 0A.8) non identifié |
| Enrichissement pleine charge (`E534`) | carte 20 × 12 mots par descripteur, régime × charge ; 65536 = +100 % ; pas 0x70D06, plafond 0x70D08 | 0x7C93C | pas 0x70D54 (courte) | pas 0x70CDC (courte) | moyenne |
| Temps d'injection minimal | mot × 0,004 ms | 0x70D32 | 0x70D80 | 0x70D08 | forte |
| Adaptation lambda, bornes | deux couples de mots signés, par zone ; échelle non établie | 0x70760 / 0x70762, 0x70764 / 0x7076A | 0x7079C / 0x7079E, 0x707A0 / 0x707A6 | 0x7074A / 0x7074C, 0x7074E / 0x70754 | moyenne pour le rôle, faible pour l'échelle |
| Film mural au démarrage | courbes de 8 valeurs sur l'axe d'eau 0x745F9 : part (octets) et constante (mots), auto / manuelle | parts 0x778AC / 0x778A4, constantes 0x7C6E4 / 0x7C6D4 | - | - | moyenne : rôle établi par la structure, échelles inconnues |
| Film mural en marche | cartes d'octets (parts) et de mots (constantes), accélération / décélération | octets 0x77A84, 0x77AD4, 0x779E4, 0x77A44, 0x77954, 0x779A4, 0x778B4, 0x77914 ; mots 0x7C874, 0x7C7F4, 0x7C774, 0x7C6F4 | - | - | faible : dimensions et échelles à établir |

Les courbes 0x75A4C, 0x785E0, 0x7A20C, 0x7A234, 0x79EBC, 0x790E6, 0x77618 et 0x781A1, données
comme candidates avant cette analyse, ne font pas partie du calcul d'injection suivi ici.

## Versions de logiciel citées

| Logiciel | Voiture | Source |
|---|---|---|
| 740904003ELM4 | Mini One R50 (90 ch) | [RMF] |
| 740902003EHC2 | Mini Cooper R50 (115 ch) | [RMF] |
| 111441901203EHC3 | EMS2000 (modèle non précisé), XDF de 466 tables et 105 constantes, non publié | [AT] |
| 740904003EHM2 | Cooper W10 : liste de 36 cartographies WinOLS d'adriancl (noms seulement) et trois captures d'avance | [NEF] |
| **740A08003EHM2** | **la Mini de ce dépôt** (Cooper W10), lecture du 07/12/2026 ; trois sommes justes ; adresses ci-dessous | lecture |
| 740904003EHA5 | Cooper W10 2003 automatique, lecture puce d'adriancl remise en ordre ; trois sommes justes | [NEF] |
| 740904003NST2 | fichier « 07547301 » (USA, manuelle) ; trois sommes justes | [NEF] NolanD |
| 740904003EST5 | Cooper S manuelle, « 07542750 » ; trois sommes justes | [NEF] OKCZ |
| 740904003EWS5 | JCW manuelle, « 07547869 » ; trois sommes justes | [NEF] OKCZ |
| 740A08003EWS2, NWS2, EWA2 | JCW sur MS5150 : autre calculateur, notre somme de calibration ne s'y applique pas | [NEF] |
| 740904003EST3 | Cooper S R53 (moteur W11), adresses de Tb205gti | [NEF] |
| 740903003EST6 | Cooper S R53, fichier de biskup | [NEF] |
| 740A08003ESM2 | R53 de Davidwise | [NEF] |
| fichier « S118098207F0 / ca740G00.DAT » | Cooper S R53, adresses d'adriancl | [ECU] |

Les « EHC » (R50 Cooper) sont les plus proches de notre voiture si c'est une Cooper. Le modèle,
One ou Cooper, n'est pas encore connu : la lecture du numéro de logiciel le dira.

## Injection (le plus utile pour l'E85)

| Table | Adresse | Forme et unité | Logiciel | Source | Statut |
|---|---|---|---|---|---|
| **Constante d'injecteur** (« injector scalar ») | 0x70D50 | 1 valeur, 16 bits petit-boutiste, facteur 0,000030503175, en ms/(mg/coup) | 740904003EST3 | [NEF] Tb205gti, 2024 | un seul auteur, testé par lui avec des injecteurs de 380 et 550 cm³ |
| Temps mort des injecteurs | 0x7C972 | 8 valeurs, 16 bits petit-boutiste, facteur 0,004, en ms ; axe tension de 5,98 à 16,03 V, 8 bits à 0x745FD (facteur de l'axe non publié) | 740904003EST3 | [NEF] Tb205gti | un seul auteur |
| Temps mort des injecteurs | 0x7C428, axe à 0x75616 (6 à 16 V) | 8 valeurs | 740A08003ESM2 | [NEF] Davidwise | un seul auteur |
| « Injectors scale » | 0x7C628 | non publiée | S118098207F0 (R53) | [ECU] adriancl, 2013 | un seul auteur, sans format |
| « Injection base » | 0x75FCE | non publiée ; un autre membre la décrit en tr/min × % et lui trouve des valeurs de couple, adriancl répond que le nom donné par ECM Titanium est faux | S118098207F0 (R53) | [ECU] | douteux |
| « Volumetric efficiency / fuel » | 0x7B910 | non publiée | S118098207F0 (R53) | [ECU] adriancl | un seul auteur, sans format |
| Carte d'enrichissement, « map start » | 0x7CB42 | non publiée ; son auteur doute que ce soit la bonne table, l'AFR ne bougeait pas | 740903003EST6 | [NEF] biskup | douteux |

Valeurs d'origine de la constante d'injecteur ([NEF] Tb205gti) : Cooper S 0,015748 ms/(mg/coup),
JCW 0,014911. La constante est un temps d'injection par masse de carburant demandée par la DME.
La DME calcule cette masse comme pour l'essence, donc pour l'E85 on **multiplie** la constante.
On ne la baisse pas, comme on le ferait pour de plus gros injecteurs. Sur la MSV70, le facteur
retenu est ×1,47, sous le théorique ×1,54 (`MSV70-9PPL921S/tutos-reprog/E85/04_ENRICHISSEMENT.md`).
Le chiffre de la Mini viendra des logs.

Le démarrage, l'après-démarrage, la mise en température et les bornes d'adaptation lambda sont
maintenant localisés par le code (section « Carburant au démarrage et à froid ») ; aucune source
publique ne les donnait. Restent à décrire : l'enrichissement à l'accélération (`C472`,
descripteurs 0x7316, 0x730A, 0x7322), les échelles du film mural.

## Avance

| Table | Adresse | Logiciel | Source |
|---|---|---|---|
| « Volumetric efficiency / spark » | 0x7BA90 | S118098207F0 (R53) | [ECU] adriancl |
| Avance de base | 0x7869A | S118098207F0 (R53) | [ECU] adriancl |
| Correction d'avance selon la température moteur | 0x7854E | S118098207F0 (R53) | [ECU] adriancl |
| Correction d'avance selon la température d'huile | 0x78950 | S118098207F0 (R53) | [ECU] adriancl |

Selon [RMF], une deuxième table fixe le **retard maximal** permis. Baisser la carte d'avance
principale en dessous de ce plancher ne change rien. Les tables d'avance sont identiques entre
One et Cooper, à des adresses différentes ([RMF]).

## Charge, papillon, limites

| Table | Adresse | Logiciel | Source |
|---|---|---|---|
| « Throttle map » (sortie en N·m d'après adriancl : couple demandé) | 0x79694 | S118098207F0 (R53) | [ECU] |
| Linéarisation du capteur MAP (« most probably ») | 0x7BF18 | fichier Cooper S de ddillenger (740904003NST7 ?) | [NEF] Cloudforce ; dans EHA5, 0x7BF18 est la linéarisation de la sonde de **température d'eau** (07/12/2026) |
| Coupure d'injection au lever de pied : deux tables, climatisation coupée ou en marche | non publiée | One R50 | [RMF] |
| Limite de remplissage selon le régime (bride du One) ; limiteur vers 7000 tr/min | non publiée | One / Cooper R50 | [RMF] |

## Ce qu'on fera de ces adresses

1. Lire notre DME et noter son numéro de logiciel.
2. Si c'est l'un de ceux du tableau, contrôler chaque adresse sur la lecture : dimensions, axes
   plausibles (régime, pression, température), valeurs d'origine connues, par exemple la
   constante d'injecteur proche de 0,0157 ms/(mg/coup) sur une Cooper S.
3. Sinon, retrouver les mêmes tables avec `outils/trouver_tables.py`, à partir d'un fichier de
   référence (alignement des appels de tables du code, voir `structure-des-tables.md`).
4. Ne passer une table dans `data/XDF/EMS2K_R50.xdf` qu'une fois vérifiée sur notre lecture.

## Adresses de la Mini (740A08003EHM2), lecture du 07/12/2026

Retrouvées par `outils/tables_demarrage.py` à partir de 740904003EHA5. Les valeurs sont celles
de l'EHA5, sauf la mise en température 2, de 8 × 7 au lieu de 6 × 6.

| Table | EHA5 | Mini EHM2 |
|---|---|---|
| constante d'injecteur | 0x70D02 | 0x7117A |
| temps d'injection minimal | 0x70D32 | 0x711E0 |
| carburant principal (remplissage) | 0x7C494 | 0x7C590 |
| temps morts | 0x7C484 | 0x7C428 |
| lancement, axe température d'eau | 0x74142 | 0x7546B |
| lancement, courbes principale, A, D, C, B | 0x7DF8C, 0x7DF9C, 0x7DFAC, 0x7DFBC, 0x7DFCC | 0x75E5A, 0x75E6A, 0x75E7A, 0x75E8A, 0x75E9A |
| après-démarrage, amplitude auto / manuelle | 0x774B8 / 0x77518 | 0x7C438 / 0x7C4B0 |
| après-démarrage, axes air / eau | 0x745D1 / 0x745DA | 0x7552E / 0x754B1 |
| mise en température 1 (E532) | 0x7C42C | 0x7C392 |
| mise en température 2 (E530) | 0x7C8F4 | 0x7CCE0 |
| pleine charge, plafond / pas de montée | 0x70D08 / 0x70D06 | 0x71180 / 0x7117E |
| somme de la calibration | 0x77FE0 | 0x7EFD8 |

Non retrouvées sur la Mini : pleine charge (carte), seuil d'eau de la mise en température 1. Les
cartes d'avance du XDF sont encore aux adresses EHA5 : à reprendre pour la Mini.
