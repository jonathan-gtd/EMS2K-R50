# Reprog ECU — EMS2000 E85

Conversion éthanol sur **Siemens EMS2000** (MINI R50, W10B16), pour retirer le boîtier flexfuel.
Même méthode que pour la MSV70 :
[MSV70-9PPL921S/tutos-reprog](https://github.com/jonathan-gtd/MSV70-9PPL921S/tree/main/tutos-reprog),
dont les principes E85 (enrichissement, démarrage à froid, film mural, lambda) s'appliquent ici.

---

## Tableau de référence — Paramètres E85

Adresses dans la disposition **740904003EHA5 / EST5 / EWS5** (celle du XDF). Les autres
versions sont dans [data/docs/cartographies-connues.md](../data/docs/cartographies-connues.md) ;
`outils/trouver_tables.py` retrouve les tables dans une autre lecture.

| Statut | Paramètre | Adresse | Type · Échelle | Rôle E85 | Conf. |
|---|---|---|---|---|---|
| 🔶 | Constante d'injecteur | 0x70D02 | Mot · × 0,000030503175 ms/(mg/coup) | levier principal : +30 % environ | forte |
| 🔶 | Temps morts des injecteurs | 0x7C484 (axe 0x745C8) | 8 mots · × 0,004 ms selon la tension | inchangés (mêmes injecteurs) | forte |
| 🔶 | Carte principale de carburant | 0x7C494 | Carte 20×12 mots · 32768 = 1,0 · régime × charge | retouches locales après logs | forte |
| 🔶 | Avance primaire | 0x75E4A | Carte 16×12 octets · × 0,375 − 23,625 ° | + d'avance possible à l'E85, au cliquetis | forte |
| 🔶 | Avance secondaire | 0x7624C | idem | idem | forte |
| 🔶 | Carburant de lancement (temps ajouté) | 0x7DF8C (+ 4 variantes) | 5 courbes de 8 mots · × 0,004 ms · selon l'eau | ×1,47 × facteur à froid (×3,0 à −30 °C) | forte |
| 🔶 | Après-démarrage, amplitude | 0x774B8 (auto), 0x77518 (manuelle) | Cartes 8×12 octets · air × eau | ×1,30 à froid → ×1,00 à 60 °C | forte |
| 🔶 | Mise en température 1 et 2 | 0x7C42C, 0x7C8F4 | Cartes 6×6 mots · eau × temps · 16384 = +100 % | ×1,25 à froid → ×1,00 à 60 °C | forte / moyenne |
| ✅ | Somme de la calibration | 0x77FE0 | CRC-16/ARC | recalculée après modification | prouvée sur 5 lectures |

🔶 identifié sur les lectures de référence, **non vérifié sur la lecture de la Mini** ·
autres tables (pleine charge, film mural, adaptation lambda) : [data/docs/cartographies-connues.md](../data/docs/cartographies-connues.md)

---

## Guides

| Guide | Contenu |
|---|---|
| [E85_v2.md](E85_v2.md) | **Retenue** : la E85_v7 de la MSV70 transposée (injecteurs ×1,38, lancement à froid) |
| [E85_v1.md](E85_v1.md) | Première proposition, plus riche à froid (remplacée par la v2) |
| [FLASH_ECU.md](FLASH_ECU.md) | Lecture DS2 gratuite, modification, écriture WinKFP |
