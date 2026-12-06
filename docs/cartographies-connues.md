# EMS2000 : cartographies publiées

Adresses de tables trouvées dans les sources publiques. **Une adresse ne vaut que pour la
version de logiciel indiquée.** Les Mini R50 et R53 ont plusieurs versions, et les tables
changent de place d'une version à l'autre ([ECU] : « No » à la question « même adresse pour
toutes les EMS2000 ? » ; [RMF] : One et Cooper n'ont pas leurs tables au même endroit). Aucune
adresse ci-dessous n'est vérifiée sur notre DME : on s'en sert pour **retrouver** les mêmes
tables dans notre lecture (motif des octets, forme des axes), pas pour écrire à l'aveugle.

Sources : voir `memoire-et-checksums.md` ([NEF], [ECU], [MHH], [RMF], [AT]).

## Versions de logiciel citées

| Logiciel | Voiture | Source |
|---|---|---|
| 740904003ELM4 | Mini One R50 (90 ch) | [RMF] |
| 740902003EHC2 | Mini Cooper R50 (115 ch) | [RMF] |
| 111441901203EHC3 | EMS2000 (modèle non précisé), XDF de 466 tables et 105 constantes, non publié | [AT] |
| 740904003EHM2 | liste de cartographies WinOLS d'adriancl (pièce jointe réservée aux membres) | [NEF] |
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
3. Sinon, retrouver les mêmes tables en cherchant leur motif d'octets dans notre lecture, ou en
   suivant le code (C167, pages `dpp0` 0x70000 et `dpp2` 0x74000).
4. Ne passer une table dans `xdf/EMS2K_R50.xdf` qu'une fois vérifiée sur notre lecture.
