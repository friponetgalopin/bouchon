# Vins connus : sources et licences

Un fichier par source, jamais mélangés : chacun garde sa licence. Colonnes : domaine, cuvée, appellation, région
(en France, seulement si l'appellation n'est pas sûre ; ailleurs, le pays), type. Rien n'est ajouté à la main : ce que
la source ne dit pas est vide.

| Fichier | Source | Licence | Refaire |
|---|---|---|---|
| `xwines.csv` | [X-Wines](https://github.com/rogerioxavier/X-Wines), version complète (100 646 vins, collectés en 2022), vins de France | CC0 1.0 | `vins_connus.py xwines XWines_Full_100K_wines.csv` |
| `openfoodfacts.csv` | [Open Food Facts](https://world.openfoodfacts.org/data), export du 24 décembre 2026, vins de France | ODbL 1.0 : citer la source, garder la même licence pour ce fichier | `vins_connus.py openfoodfacts en.openfoodfacts.org.products.csv.gz` |
| `sirene.csv` | Sirene (Insee), par l'[API Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/), relevée les 24 et 26 décembre 2026 : établissements ouverts de toute la France, codes 01.21Z, 11.02A et 11.02B | Licence Ouverte 2.0 | `vins_connus.py sirene sirene.jsonl` (le télécharge s'il manque) |
| `xwines_etranger.csv` | X-Wines, vins des 61 autres pays | CC0 1.0 | `vins_etranger.py xwines_etranger XWines_Full_100K_wines.csv` |
| `bodegas.csv` | [Bodegas de España](https://github.com/pedri77/bodegas-espana), dossier `data/`, d'après les Conseils des appellations espagnoles ; contient des données © les contributeurs d'OpenStreetMap | ODbL 1.0 : citer la source, garder la même licence pour ce fichier | `vins_etranger.py bodegas bodegas-espana/data` |
| `ttb.csv` | [Producteurs de vin autorisés aux États-Unis](https://www.ttb.gov/public-information/foia/list-of-permittees) (TTB, administration fédérale), relevés le 26 décembre 2026 | domaine public | `vins_etranger.py ttb wine-producers.csv` |

Refaire avec `uv run python scripts/…`, dans cet ordre : chaque fichier laisse de côté ce que les précédents disent déjà.

Limites :

- Les cuvées ne sont pas exhaustives : aucun registre public ne les recense, en France comme ailleurs.
- X-Wines : son auteur a relevé 97,75 % de concordance sur 100 vins contrôlés, il reste donc des erreurs. Cépages,
  accords et degrés sont laissés de côté : relevés faux sur des vins courants (cabernet en Corbières).
- Sirene, `ttb.csv` et une partie de `bodegas.csv` : seulement des noms de domaine, sans cuvée ni appellation.
- Sirene : un nom y est écrit en capitales, souvent sans accent ; ils sont rétablis d'après X-Wines. Les noms de
  personnes des entrepreneurs individuels ne sont pas gardés : un domaine qui n'a déclaré ni société ni enseigne à son
  nom est donc absent. La région est celle de l'adresse, vide quand le département en a plusieurs (Gard, Rhône,
  Saône-et-Loire, Loire, Isère).
- `ttb.csv` : l'enseigne seulement, et seulement si elle parle de vin ; le titulaire du permis peut être une personne.

Appellations :

- `app/appellations_ajouts.txt` : « Aires et produits AOC/AOP et IGP » de l'INAO (Licence Ouverte, data.gouv.fr,
  9 octobre 2025).
- `app/appellations_europe.txt` : [eAmbrosia](https://ec.europa.eu/agriculture/eambrosia/), registre européen des
  indications géographiques (CC BY 4.0, Commission européenne), relevé le 26 décembre 2026. Les 522 dénominations
  italiennes de la [liste de WikiVino](https://github.com/lmenegon/denominazioni-vino-italiano) y sont toutes.

Référence demandée par X-Wines : de Azambuja, R.X. ; Morais, A.J. ; Filipe, V. *X-Wines: A Wine Dataset for Recommender
Systems and Machine Learning*, Big Data Cogn. Comput. 2023, 7, 20. https://doi.org/10.3390/bdcc7010020
