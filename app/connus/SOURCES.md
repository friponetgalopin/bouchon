# Vins connus : sources et licences

Un fichier par source, jamais mélangés : chacun garde sa licence. Colonnes : domaine, cuvée, appellation, région
(seulement si l'appellation n'est pas sûre), type. Rien n'est ajouté à la main : ce que la source ne dit pas est vide.

| Fichier | Source | Licence | Refaire |
|---|---|---|---|
| `xwines.csv` | [X-Wines](https://github.com/rogerioxavier/X-Wines), version complète (100 646 vins, collectés en 2022), vins de France | CC0 1.0 | `… xwines XWines_Full_100K_wines.csv` |
| `openfoodfacts.csv` | [Open Food Facts](https://world.openfoodfacts.org/data), export du 24 décembre 2026, vins de Bordeaux, du Languedoc et du Roussillon | ODbL 1.0 : citer la source, garder la même licence pour ce fichier | `… openfoodfacts en.openfoodfacts.org.products.csv.gz` |
| `sirene.csv` | Sirene (Insee), par l'[API Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/), relevée le 24 décembre 2026 : établissements ouverts, codes 01.21Z et 11.02B, départements 11, 30, 33, 34 et 66 | Licence Ouverte 2.0 | `… sirene sirene.jsonl` (le télécharge s'il manque) |

« … » : `uv run python scripts/vins_connus.py`. Refaire dans cet ordre : chaque fichier laisse de côté ce que les
précédents disent déjà.

Limites :

- X-Wines : son auteur a relevé 97,75 % de concordance sur 100 vins contrôlés, il reste donc des erreurs. Cépages,
  accords et degrés sont laissés de côté : relevés faux sur des vins courants (cabernet en Corbières).
- Sirene : seulement des noms de domaine, sans cuvée ni appellation. Un nom y est écrit en capitales, souvent sans
  accent ; ils sont rétablis d'après X-Wines. Les noms de personnes des entrepreneurs individuels ne sont pas gardés :
  un domaine qui n'a déclaré ni société ni enseigne à son nom est donc absent.
- Dans le Gard, la région reste vide : le registre ne dit pas si la vigne est en Languedoc ou dans le Rhône.

Appellations : `app/appellations_ajouts.txt`, d'après la liste « Aires et produits AOC/AOP et IGP » de l'INAO
(Licence Ouverte, data.gouv.fr, 9 octobre 2025).

Référence demandée par X-Wines : de Azambuja, R.X. ; Morais, A.J. ; Filipe, V. *X-Wines: A Wine Dataset for Recommender
Systems and Machine Learning*, Big Data Cogn. Comput. 2023, 7, 20. https://doi.org/10.3390/bdcc7010020
