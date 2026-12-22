# TODO

Tailles (charge estimée, temps de travail effectif) :
**XS** < 1 h · **S** ≈ une demi-journée · **M** ≈ une journée · **L** 2 à 3 jours · **XL** plus de 3 jours (à découper).

Une ligne par tâche : `- [ ] [S] Verbe + objet — précision (origine : REVIEW 2026-12-11, raccourci, idée…)`.
Cocher quand c'est fait **et** en ligne. Dans chaque rubrique, du plus urgent au moins urgent.

## Bugs

- [ ] [XS] Reporter `check_same_thread=False` (`app/db.py`) dans le boilerplate et les autres projets : erreurs 500 dès que deux requêtes se croisent

## Prototype en cours (jusqu'au critère « Fini quand » de PITCH.md)

Étape 1, « rentrer une cave » : construite et testée, à cocher une fois en ligne.

- [ ] [M] Accès par code, une cave par code
- [ ] [M] Page Cave : recherche, filtres, fiches, tableau, ajout, modification, ± 1 bouteille avec annulation
- [ ] [M] Import .xlsx et .csv avec aperçu
- [ ] [XS] Importer la vraie cave et comparer les totaux à ceux du tableur

Étapes suivantes, validées une par une :

- [ ] [S] Export .xlsx et .csv, date du dernier export et rappel après 30 jours
- [ ] [M] Page Journal : récapitulatif sur 12 mois, saisie d'un mouvement, historique filtrable
- [ ] [M] Page Synthèse : chiffres clés, à ouvrir en priorité, statuts, décennies, top 10, appellations, régions
- [ ] [S] Tout effacer (cave et journal)

## Améliorations

- [ ] [XS] Mesurer le temps d'ouverture sur un vrai téléphone

## Pistes long terme

- [ ] [S] Créer une cave ou changer un code depuis l'interface plutôt qu'en SSH
