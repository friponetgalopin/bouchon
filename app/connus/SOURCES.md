# Vins connus : sources et licences

Un fichier par source, jamais mélangés : chacun garde sa licence. Colonnes : domaine, cuvée, appellation, région
(seulement si l'appellation n'est pas sûre), type. Rien n'est ajouté à la main : ce que la source ne dit pas est vide.

| Fichier | Source | Licence | Refaire |
|---|---|---|---|
| `xwines.csv` | [X-Wines](https://github.com/rogerioxavier/X-Wines), version complète (100 646 vins, collectés en 2022), vins de France | CC0 1.0 | `uv run python scripts/vins_connus.py xwines XWines_Full_100K_wines.csv` |

Référence demandée par X-Wines : de Azambuja, R.X. ; Morais, A.J. ; Filipe, V. *X-Wines: A Wine Dataset for Recommender
Systems and Machine Learning*, Big Data Cogn. Comput. 2023, 7, 20. https://doi.org/10.3390/bdcc7010020

Cépages, accords et degrés de X-Wines laissés de côté : relevés faux sur des vins courants (cabernet en Corbières).
