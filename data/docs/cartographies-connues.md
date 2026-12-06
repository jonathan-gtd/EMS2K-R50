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
| Facteur de correction de l'injection | carte 20 × 12 mots ; axes régime (mots, tr/min) et charge (mots) | 32768 = 1,0 | 0x7C982, axes 0x74DAE / 0x751D2 | 0x7C494, axes 0x74D4E / 0x75172 | 0x7C69A, axes 0x74D82 / 0x751D0 | moyenne : lue juste avant la constante d'injecteur ; nom d'adriancl non établi |
| Avance primaire (« Primary Spark Advance ») | carte 16 × 12 octets ; axes régime (octet × 32) et charge (octets) | × 0,375 − 23,625 ° | 0x75EE2 | 0x75E4A | 0x75EF2 | forte : identique à la capture d'adriancl dans EHA5 |
| Avance secondaire (« Secondary Spark Advance ») | idem | idem | 0x762E4 | 0x7624C | 0x762F4 | forte : idem |
| Avance « Ignition timing 2 » ou « 3 » | idem | idem | 0x76124 | 0x7608C | 0x76134 | moyenne (laquelle des deux : non établi) |
| Avance « Ignition timing 2 » ou « 3 » | idem | idem | 0x76214 | 0x7617C | 0x76224 | moyenne (idem) |
| Axes des cartes d'avance | 16 régimes, 12 charges | - | 0x74382 / 0x74393 | 0x74357 / 0x74368 | 0x74355 / 0x74366 | forte |

EST5, EWS5 et EHA5 ont la même disposition. EHA5 est une Cooper W10 2003 à boîte automatique,
la plus proche de notre voiture : c'est la disposition du XDF (`data/XDF/EMS2K_R50.xdf`).

**Pistes pour le démarrage à froid** (EHA5, non nommées) : courbes qui décroissent quand la
température d'eau monte. La plus nette est une série de six courbes lues à la suite sur le même
axe de dix températures, de −40 à 94 °C (axe 0x74178 ; courbes 0x75A4C, 0x785E0, 0x7A20C,
0x7A234, 0x79EBC, 0x790E6). Il y en a d'autres près du calcul d'injection, sur l'axe de
température 0x745F9 (−30 à 88 °C ; courbes 0x77618, 0x781A1, 0x7C6E4, 0x7C6D4). Ce sont
seulement des candidates : il faut suivre le code pour savoir laquelle enrichit le démarrage.

## Versions de logiciel citées

| Logiciel | Voiture | Source |
|---|---|---|
| 740904003ELM4 | Mini One R50 (90 ch) | [RMF] |
| 740902003EHC2 | Mini Cooper R50 (115 ch) | [RMF] |
| 111441901203EHC3 | EMS2000 (modèle non précisé), XDF de 466 tables et 105 constantes, non publié | [AT] |
| 740904003EHM2 | Cooper W10 : liste de 36 cartographies WinOLS d'adriancl (noms seulement) et trois captures d'avance | [NEF] |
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

Ce qui manque encore pour l'E85, et qu'aucune source publique ne localise : enrichissement au
démarrage et après démarrage, enrichissement de mise en température, enrichissement à
l'accélération (Davidwise le cherche aussi dans [NEF]), plages d'adaptation lambda.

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
| Linéarisation du capteur MAP (« most probably ») | 0x7BF18 | fichier Cooper S de ddillenger (740904003NST7 ?) | [NEF] Cloudforce |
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
