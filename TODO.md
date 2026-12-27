# TODO

Tailles (charge estimée, temps de travail effectif) :
**XS** < 1 h · **S** ≈ une demi-journée · **M** ≈ une journée · **L** 2 à 3 jours · **XL** plus de 3 jours (à découper).

Une ligne par tâche : `- [ ] [S] Verbe + objet — précision (origine : REVIEW 2026-12-11, raccourci, idée…)`.
Cocher quand c'est fait **et** en ligne. Dans chaque rubrique, du plus urgent au moins urgent.

## Bugs

- [ ] [XS] Reporter `check_same_thread=False` (`app/db.py`) dans le boilerplate et les autres projets : erreurs 500 dès que deux requêtes se croisent
- [ ] [XS] Import : signaler une valeur illisible dans « Exceptionnel » au lieu de l'effacer — corrigé, à cocher une fois en ligne

## Prototype en cours (jusqu'au critère « Fini quand » de PITCH.md)

Étape 1, « rentrer une cave », en ligne depuis le 2026-12-22 :

- [x] [M] Accès par code, une cave par code
- [x] [M] Page Cave : recherche, filtres, fiches, tableau, ajout, modification, ± 1 bouteille avec annulation
- [x] [M] Import .xlsx et .csv avec aperçu
- [ ] [XS] Vérifier que la sauvegarde de nuit tourne (`restic snapshots --tag nightly`, STACK.md §14), avant de rentrer une vraie cave
- [ ] [XS] Importer la vraie cave et comparer les totaux à ceux du tableur

Étape 2, « se repérer et noter », en ligne depuis le 2026-12-23 :

- [x] [M] Quatre lieux reconnaissables : la porte, la cave rangée par urgence, une page par bouteille, le profil en lignes
- [x] [M] Le bouchon : une touche, puis « Boire » ou « Ajouter », avec annulation
- [x] [S] L'étoile « vin exceptionnel », jamais proposée d'elle-même
- [x] [S] Export .xlsx (cave et journal), relu à l'identique par l'import

Étapes suivantes, validées une par une :

- [x] [M] Appliquer la réécriture des textes, une fois validée (retour du 2026-12-26)
- [x] [XS] Redessiner le mot « Bouchon » du logo avec Jacques François
- [x] [M] Fichier des appellations : couleur, cépages, goût, garde et accords préremplis
- [ ] [M] Vérifier les 268 appellations absentes de `app/sources.csv` (surtout IGP et vins étrangers)
- [ ] [S] Recouper les 223 gardes à source unique et trancher les 24 divergentes (colonne `etat` de `app/sources.csv`), d'abord Monbazillac, Saussignac, Irouléguy
- [x] [M] Conseiller : une phrase, une bouteille de la cave et ses raisons (remplace l'écran « Ce soir »)
- [ ] [S] Faire relire les 21 plats sans `source`, la colonne `accords_a_relire` et les quatre notes de structure de `app/profils.csv`
- [x] [M] Repas complet : un menu, un vin de la cave par plat
- [ ] [XS] Faire relire les pénalités d'ordre de service et les temps au frigo (`app/repas.py`)
- [ ] [S] Prévenir quand un vin étoilé arrive en fin de garde
- [ ] [XS] Export .csv, date du dernier export et rappel après 30 jours
- [x] [M] Pages Année et Journal : l'année en bouteilles, historique filtrable (un mouvement se saisit depuis la bouteille)
- [x] [M] Page Inventaire : la pile de bouteilles, à boire, provenance (décennies et top 10 retirés avec l'étiquette)
- [ ] [S] Tout effacer (cave et journal)
- [ ] [S] Garder la valeur du jour dans chaque mouvement — le bilan compte la valeur bue au prix d'aujourd'hui (raccourci)
- [ ] [XS] Horizon : relire la liste `REPERES` d'`app/horizon.py` (vins proposés à l'achat), écrite de mémoire comme les gardes
- [x] [M] Carnet de dégustation : noter ce qu'on boit, en déduire ses goûts (`/carnet`)
- [ ] [XS] Carte des vins : l'imprimer pour de vrai et la faire scanner par un invité
- [ ] [XS] À l'aveugle : jouer une vraie soirée à table

## Améliorations

- [ ] [L] Deux listes, En cave et Bues, une seule barre de menu, « Filtrer et trier » — fait, à cocher une fois en ligne
- [ ] [S] Retirer du code les pages qui n'ont plus d'entrée, après accord : Garde (`/horizon`), Inventaire (`/bilan/cave`), Année (`/bilan`), Journal (`/bilan/journal`), et les calculs de goûts sans écran (`gouts.portrait`, `pour_la_cave`, `a_essayer`)
- [ ] [M] Refaire dans la nouvelle structure : carte des vins, jeu à l'aveugle, casiers, repas (écrans d'avant, seulement reliés autrement)
- [ ] [M] Cave neuve : un seul écran, puis les pages une à une (`app/paliers.py`) — fait, à cocher une fois en ligne
- [ ] [S] Seuils d'arrivée des pages : choisis au jugé, à revoir en regardant quelqu'un remplir sa cave sans l'aider
- [x] [S] Rayon « Autres bouteilles » (`/autres`)
- [ ] [S] Vins connus : ajouter la base LWIN de Liv-ex (CC BY), à télécharger à la main sur leur site
- [ ] [S] Vins connus : ajouter les domaines d'OpenStreetMap (ODbL), son serveur a refusé les connexions le 26 décembre
- [ ] [S] Appellations : faire relire le goût et la garde des IGP et de la Corrèze ajoutées de mémoire (lignes à profils d'`appellations_ajouts.txt`)
- [ ] [XS] Relire goût, accords et garde d'`app/appellations_ajouts.txt`, repris de l'appellation parente
- [x] [S] Export .xlsx : ajouter la carte (vins écartés, mots pour les invités) et les parties à l'aveugle
- [x] [S] Sans réseau : choisir la place de la bouteille bue quand un vin en occupe plusieurs
- [ ] [S] Horizon : proposer à l'achat d'après les goûts du carnet
- [ ] [S] Casiers : choisir l'ordre des casiers, et une orientation de rangement par colonne
- [ ] [S] Essayer la cave sans réseau sur un iPhone et un Android : installer, mode avion, boire, rentrer un vin, revenir
- [ ] [XS] Mesurer le temps d'ouverture sur un vrai téléphone

## Pistes long terme

- [ ] [S] Repas : élargir la recherche (`FAISCEAU`, `CANDIDATS`) si une grande cave donne un choix étrange (raccourci)
- [ ] [S] Repas : imprimer la carte du menu avec ses vins
- [ ] [S] Création de cave : supprimer les caves restées vides, ou inviter, si le plafond de 50 gêne
