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
| 🔶 | Correction de l'injection | 0x7C494 | Carte 20×12 mots · 32768 = 1,0 · régime × charge | retouches locales après logs | moyenne |
| 🔶 | Avance primaire | 0x75E4A | Carte 16×12 octets · × 0,375 − 23,625 ° | + d'avance possible à l'E85, au cliquetis | forte |
| 🔶 | Avance secondaire | 0x7624C | idem | idem | forte |
| ❓ | Enrichissement au lancement | à trouver | — | +40 à 50 % à froid (MSV70 : +45 %) | — |
| ❓ | Après-démarrage, mise en température | à trouver | — | enrichissement selon la température d'eau | — |
| ✅ | Somme de la calibration | 0x77FE0 | CRC-16/ARC | recalculée après modification | prouvée sur 5 lectures |

🔶 identifié sur les lectures de référence, **non vérifié sur la lecture de la Mini** ·
❓ pistes dans [data/docs/cartographies-connues.md](../data/docs/cartographies-connues.md)

---

## Guides

| Guide | Contenu |
|---|---|
| [FLASH_ECU.md](FLASH_ECU.md) | Lecture DS2 gratuite, modification, écriture WinKFP |
