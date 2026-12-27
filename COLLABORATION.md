# COLLABORATION

Journal de tout ce qui est fait sur le projet, en particulier les décisions techniques. Il sert à ne jamais se
poser deux fois la même question : le lire avant de commencer une session, ajouter une entrée à la fin.
La plus récente en haut. Une décision qui s'écarte d'un défaut de STACK.md (§5) est obligatoirement notée ici.

Format d'une entrée :

```
## AAAA-MM-JJ — sujet (qui)

- Fait : ce qui a changé, du point de vue de l'utilisateur puis des données (tables, routes, tâches).
- Décision : ce qui a été choisi — pourquoi — ce qui a été écarté.
- Question ouverte : ce qui reste à trancher, et par qui.
- À suivre : → TODO.md
```

<!-- entrées -->

## 2026-12-27 — Mise en ligne et clôture (Claude)

- Fait : la PR 20 est en ligne depuis 22h14, avec les PR 18 et 19 qu'elle contient. Demande du porteur du projet :
  « publie moi tout ça et on clôture le projet ».
- Le premier déploiement a échoué : le serveur n'a pas répondu en SSH, rien n'a été copié. Relancer le travail échoué
  a suffi, comme le 26 décembre.
- Vérifié en local, au format téléphone, avec une cave de 150 bouteilles : import égal au tableur, filtres, boire,
  noter, annuler, export relu à l'identique, ancien export avec carte et parties, base de la version précédente.
- Vérifié en ligne : la page du code et les fichiers servis. Pas l'intérieur d'une cave.
- Revenir en arrière : `git revert -m 1 59b82db` puis push sur `main`. L'ancien code s'ouvre sur la base actuelle.
- Pas vérifié : un vrai téléphone, Safari, Firefox, la vraie cave, la sauvegarde de nuit → TODO.md.

## 2026-12-27 — Critères de recherche ; carte des vins et jeu à l'aveugle retirés (Claude)

- Demande : des critères complets mais digestes, en repartant du tableur d'origine. Il se trie par domaine et se résume
  par garde, décennie et appellation : ce sont les critères repris, avec le casier et la région.
- Fait : « Filtrer et trier » montre un tri et cinq critères, une ligne chacun : garde, type, casier, région, millésime
  par décennie. « Plus de critères » ouvre appellation, domaine, vins exceptionnels, vins épuisés. Un critère à une seule
  valeur ne s'affiche pas, une valeur qui ne donnerait rien non plus. Le bouton dit combien de bouteilles restent.
- Fait : la garde se filtre avec les groupes de la liste (`vins.URGENCES`) au lieu des six stades. Une année précise
  s'écrit dans la recherche ; les champs de/à disparaissent. Six tris : à boire d'abord, domaine, millésime, région, casier, valeur.
- Décision : « sur téléphone, plus de filtres », noté plus bas, ne tient plus : le porteur du projet les a demandés.
- Fait : la carte des vins, sa page pour les invités (`/invite/…`, qui s'ouvrait sans code) et le jeu à l'aveugle sont
  retirés, avec la dépendance `segno`. Leurs liens ne répondent plus.
- Données : rien d'effacé. Les tables `partie`, `carte` et `carte_vin` restent, plus rien ne les lit. L'export n'a plus
  leurs onglets ; un ancien export qui les contient s'importe, sans eux.
- Corrigé : le journal n'avait plus d'entrée, alors que le pitch le prévoit. Il est dans Profil, « Entrées et sorties ».
- Textes : les phrases nouvelles repassées au ton de la contre-étiquette (ni je ni tu, des faits).

```
GET /partials/vins?garde=…&couleur=…&tri=… → wine + slot → vins.filtrer → vins.grouper → liste + compte du bouton
```

- Pas vérifié : un vrai téléphone, Safari, Firefox.

## 2026-12-27 — Deux listes : en cave, bues (Claude)

- Demande : les pages étaient trop chargées, et la structure d'ensemble brouillonne. Quatre variantes de menu ont été
  écartées ; coller deux pages en une aussi. Retenu : une bouteille est en cave, ou elle est bue.
- Fait : une seule barre, En cave, Conseil, Bouchon, Bues, Profil. Le menu du haut disparaît ; une page secondaire
  porte un retour vers celle qui l'ouvre (`RETOURS` dans `base_app.html`).
- Fait : En cave montre toute la liste, sans groupe replié. « Filtrer et trier », fermé au départ, a les tris et les
  filtres (voir l'entrée au-dessus). Chaque filtre en cours se
  retire d'un toucher. Les autres bouteilles sont au bout de la liste et dans la recherche. Un plat cherché là mène au
  Conseil.
- Fait : Bues réunit les sorties du journal et les notes. Une note rejoint la sortie du même vin si elle date du jour même ou des
  deux semaines qui suivent. Une bouteille sans note se note en la touchant.
- Déplacé : casiers dans Profil, le repas dans Conseil.
- Sans entrée, mais toujours à leur adresse : Garde, Inventaire, Année. La page des goûts est retirée ; l'avis
  d'après les goûts reste sur la bouteille et dans le conseil.
- Les paliers de l'entrée suivante sont réduits à : code (1 vin), bouchon (2), Conseil (3), Bues (1re bue), Casiers (12 bouteilles).
- Données : aucune table ni colonne ajoutée, rien d'effacé, rien d'envoyé à l'extérieur, aucune tâche de fond.

```
GET /        → wine + slot + autre → filtrer → grouper(tri) → cave.html (htmx : GET /partials/vins)
GET /carnet  → movement (sorties) + tasting → degustation.bues → bues.html
Toucher une bouteille bue → /carnet/noter?vin=…&bu_le=… → POST /carnet → tasting → retour à Bues
```

- Pas vérifié : un vrai téléphone, Safari, Firefox.

## 2026-12-27 — Une cave commence simple et s'étoffe (Claude)

- Fait : une cave neuve n'a qu'un écran, son nom, « Ajouter un vin » et « Importer un tableur ». Les autres pages
  arrivent une à une : code (1 vin), bouchon (2), Conseil (3), Carnet (1re bouteille bue), Garde (6), Casiers
  (12 bouteilles), Inventaire (10 vins), Un repas (12), Année (5 bues), Journal (8 bues), La carte (15), À l'aveugle (18), Autres (20).
- Fait : la page qui arrive est annoncée une fois, en tête de la cave, et porte un point dans la navigation. La
  suivante attend qu'on l'ait ouverte ou refermée, même après un gros import.
- Fait : rien n'est verrouillé. Profil, « Toutes les pages », liste celles qui manquent, avec un lien et leur seuil ;
  « Tout afficher » les met toutes. Une adresse directe marche toujours, et la page ouverte reste.
- Fait : sous 6 vins, ni recherche, ni filtres, ni totaux, et Profil est réduit.
- Fait, pour toutes les caves : la fiche d'ajout montre domaine, appellation, millésime et bouteilles, le reste est
  replié ; sur la page d'un vin, l'étoile et la suppression aussi ; dans Profil, le texte sur la confidentialité aussi.
- Fait : le nom de la cave se change dans Profil. Le code se copie ou s'envoie.
- Données : deux colonnes ajoutées à `cellar` au démarrage. `titre`, le nom affiché (vide : `name`). `pages`, les clés
  déjà vues, « * » pour toutes. Une cave qui contient déjà quelque chose passe à « * » : elle garde tout. Rien ne
  part vers l'extérieur, aucune tâche de fond.

```
page demandée → acces.gate → paliers.etat : cellar.pages + comptes (wine, movement) → request.state.pages
                           → la page ouverte s'ajoute à cellar.pages
              → base_app.html : onglets et vues déjà arrivés → cave.html : annonce de la dernière
Refermer l'annonce → POST /pages/<clé>     Tout afficher → POST /pages/tout → cellar.pages = « * »
```

- Décision : l'ordre et les seuils sont une seule liste, `PAGES` dans `app/paliers.py`. La place des pages dans la navigation
  reste dans `base_app.html` (VUES). Un test vérifie que les deux portent les mêmes adresses.
- Décision : pas de tutoriel. Un parcours guidé en 11 étapes dans une cave garnie a été codé puis retiré : le porteur
  du projet le trouvait trop chargé, et demandait que l'appli elle-même commence simple.
- Décision : les trois vins d'exemple disparaissent (`/exemple`) : ils se mêlaient aux vraies bouteilles.
- Limite : les seuils sont choisis au jugé, à revoir en regardant quelqu'un s'en servir.
- Limite : un code perdu reste perdu, sauf si l'administrateur le relit sur le serveur (`bouchon code`).
- Pas vérifié : un vrai téléphone, « Envoyer le code », Safari, Firefox.

## 2026-12-27 — Vérification avant livraison (Claude)

- Vérifié sur le code en ligne (a512149), lancé en local, Chromium au format téléphone, cave d'essai de 150
  bouteilles : les quatre points de la version minimale du pitch. Import : 49 vins, 150 bouteilles et 4 381,80 €, comme le tableur. Une autre cave
  reçoit une 404 sur un vin qui n'est pas à elle. Boire, ajouter et annuler s'écrivent au journal. L'export réimporté
  ressort identique.
- Corrigé : un texte autre que oui ou non dans la colonne « Exceptionnel » disparaissait à l'import sans rien dire.
  L'aperçu le signale maintenant comme les autres valeurs illisibles (`lecture.py`). Flux inchangé : fichier →
  `POST /donnees/apercu` → `lecture.analyser` → aperçu. Aucune table touchée.
- « Fini quand : une cave peut être rentrée » : atteint avec la cave d'essai. La vraie cave reste à importer et à
  comparer à son tableur.
- Fait : TODO.md coché d'après ce qui est en ligne ; README.md dit comment tenir le site.
- Pas vérifié : la sauvegarde de nuit (pas d'accès au serveur), un vrai iPhone, Safari et Firefox depuis l'étiquette.

## 2026-12-26 — L'appli devient une étiquette (Claude)

- Fait : toute l'interface est du papier blanc à filet doré collé sur du verre bouteille. Barre du bas en texte seul,
  bouchon couché dedans : il ne recouvre plus la page. La fiche d'un vin est une étiquette puis une contre-étiquette.
- Fait : l'Inventaire montre les bouteilles empilées sous la voûte (`bilan.pile`, un rond par bouteille jusqu'à 400),
  puis ce qui est à boire et la provenance. Retirés : rythme, moitié de la valeur, garde par stade, appellations,
  millésimes par décennie, dix plus chères. Lecture seule : `wine`, `movement` et le nom dans `cellar`.
- Fait : dans la liste des vins, le millésime a sa colonne à gauche et le titre du groupe reste en vue au défilement.
- Décision : direction choisie par le porteur du projet sur trois maquettes de l'Inventaire — écarté : le livre de cave
  et le tarif de caviste. La règle qui réserve le lie-de-vin plein écran à la porte tombe : la porte est en verre.
- Décision : Jacques François (titres, millésimes), Alegreya Sans (texte), Pinyon Script (le nom de la cave, rien
  d'autre) remplacent Fraunces et Inter dans `vendor.toml`. Jacques François n'a qu'une graisse : pas de gras simulé.
- Fait : tous les textes réécrits, écrans, messages d'erreur et mode sans réseau compris. Ton validé par le porteur du
  projet sur un document avant/après.
- Décision : l'appli parle comme une contre-étiquette. Ni « je » ni « tu » (sauf « ton code », « ton carnet », « tes
  goûts »), des infinitifs, aucun chiffre commenté, des intitulés littéraux. Un nouveau texte suit ces règles.
- Fait : la fiche d'un vin dit cépages, goût, service et accords en une phrase (`profils.csv`, inchangé).
- Fait : le mot « Bouchon » du logo est redessiné en Jacques François.
- Décision : une page ouverte avant une mise en ligne se recharge entière à sa prochaine lecture, au lieu de mêler deux
  habillages. `base.html` envoie l'empreinte des styles et scripts (`X-Interface`), `web.perimee` la compare, `main.py`
  répond `HX-Refresh`. Les envois passent toujours, et la recherche de vin connu ne recharge pas : la saisie resterait
  perdue. Essayé de l'ancienne version à la nouvelle, page sans réseau comprise.
- Pas vérifié : un vrai téléphone, Safari et Firefox.

## 2026-12-26 — Un rayon « Autres bouteilles » (Claude)

- Fait : page `/autres`, dernier onglet de Cave, pour ce qui n'est pas du vin. Quatre champs : nom (seul obligatoire),
  ce que c'est, bouteilles, notes. « − » et « + » sur chaque ligne ; toucher le nom ouvre la fiche.
- Fait : « Ce que c'est » propose 13 catégories à toucher (`autres.GENRES`) ; on peut toujours écrire autre chose. La
  liste est rangée par catégorie, « rhum » et « Rhum » ensemble, avec le nombre de bouteilles de chacune.
- Données : table `autre`, ajoutée au démarrage, aucune table existante ne change. Flux : formulaire → `POST /autres`
  → `autres.py` → `autre` → la page relit `GET /partials/autres`. Rien ne part vers l'extérieur, aucune tâche de fond.
- Fait : onglet « Autres bouteilles » dans l'export .xlsx, relu par l'import. Absent du fichier, le rayon ne bouge pas.
- Décision : une table à part plutôt qu'un type de plus dans `wine` — le conseil, la garde, le quiz, la carte et les
  bilans lisent tous `wine` et n'ont donc rien à filtrer.
- Décision : à part ces catégories, rien n'est proposé ni rempli, demande du porteur du projet. Degré, âge, place, prix ou
  bouteille entamée s'écrivent dans les notes — écarté : un champ pour chacun.
- Limite : ces bouteilles ne sont ni dans les casiers, ni dans le journal, ni dans la valeur de la cave, ni dans la
  recherche de l'onglet Vins, ni dans la copie sans réseau.
- Vérifié : une base de 49 vins créée par le code en ligne, ouverte par celui-ci : contenu identique, une table de plus.
  Pas vérifié : un vrai téléphone.

## 2026-12-26 — La base de vins couvre toute la France et l'étranger (Claude)

- Fait : 123 223 fiches dans `app/connus/` au lieu de 28 036 : 34 146 en France, le reste dans 61 autres pays. Même flux
  à la saisie, toujours rien d'écrit en base ni d'envoyé hors du serveur. Sources et limites : `app/connus/SOURCES.md`.
- Fait : les 1 477 noms officiels de vin de l'INAO sont tous reconnus (471 avant), dont les climats de Bourgogne et les
  51 grands crus d'Alsace ; 1 145 appellations d'autres pays viennent du registre européen (`appellations_europe.txt`).
- Décision : un climat, une commune ou une mention n'a pas de goût à elle ; elle prend celui et la garde de son
  appellation (`mere` dans `appellations.py`) et compte comme elle dans le conseil, l'horizon et le carnet — écarté :
  recopier le profil, qui perdait les gardes vérifiées sur sources. Un nom étranger sans appellation connue ne donne
  que son pays.
- Décision : ces noms ne sont pas dans la liste proposée sous « Appellation », qui pèserait sur le téléphone ; ils
  arrivent en choisissant un vin connu, ou en les écrivant.
- Décision : la recherche lit un seul grand texte au lieu d'un objet par vin (`connus.py`) : plus rapide qu'avant avec
  quatre fois plus de vins. La mémoire de chaque instance monte d'environ 40 Mo.
- Écarté : le catalogue de Colombie-Britannique (producteur et vin mêlés dans un seul libellé) ; OpenStreetMap, dont le
  serveur coupait les connexions.
- Limite : les cuvées ne sont pas exhaustives. 9 211 domaines français et 7 780 américains n'ont que leur nom.
- Mise en ligne avec les PR 13 et 14, demandée par Gaëtan. Aucune migration. Revenir en arrière :
  `git revert -m 1 <commit de fusion>` puis push sur `main`.
- Pas vérifié : un vrai téléphone ; la justesse fiche par fiche.

## 2026-12-26 — Des textes au ton de la cave (Claude)

- Fait : 23 retouches de mots choisies avec le porteur du projet, plus les phrases voisines. Les mots d'informatique
  (lignes, stock, critère, geste) laissent la place à ceux de la cave ; les onglets « Horizon » et « Chiffres »
  deviennent « Garde » et « Inventaire ». Aucune table, route ni donnée ne change ; `/horizon` et `/bilan/cave` restent.
- Décision : sans réseau, on dit « mouvement », pas « note », pour ne pas confondre avec les notes de dégustation.
- Décision : « Marquer comme exceptionnel », les boutons courants (Enregistrer, Annuler, Supprimer, Boire) et les
  statuts de garde ne bougent pas — clairs et déjà justes. Les onglets et colonnes du .xlsx non plus : l'import les lit.

## 2026-12-25 — Export complet, et la place choisie sans réseau (Claude)

- Fait : deux onglets de plus dans l'export .xlsx, relus par l'import. « Carte » : titre, réglage, vins écartés ou
  ajoutés, mots pour les invités. « Parties » : date, joueurs, bouteilles, score, et une colonne « Détail » (JSON) qui
  est la seule relue avec la date. Flux : `carte`, `carte_vin`, `partie` → `export.py` → .xlsx → `lecture.py` → aperçu
  → les mêmes tables. Un onglet présent remplace le contenu ; absent, il n'y touche pas.
- Fait : sans réseau, la page d'un vin demande quelle bouteille on prend quand il en occupe plusieurs. Flux : choix →
  file du téléphone (IndexedDB) → `POST /api/gestes` avec `place` (`slot.id`) → `vins.mouvement` → place libérée.
- Décision : le lien des invités n'est pas dans le fichier, il ouvre la carte sans code. À l'import, celui de la cave
  reste.
- Décision : une partie importée est vérifiée champ par champ (`parties.py`) ; illisible, elle est laissée de côté et
  l'aperçu le dit. Une partie en cours ne montre pas ses bouteilles, sauf dans « Détail ».
- Décision : si la place choisie s'est vidée avant le retour du réseau, la bouteille est comptée quand même et le
  message invite à vérifier les casiers — écarté : refuser le geste, la bouteille est déjà bue.
- Limite : une bouteille bue depuis Conseil au moment où le réseau tombe part sans place choisie. L'annuler et la
  reprendre depuis sa page.
- Limite : un vin renommé perd le lien avec ses parties passées à l'import suivant ; la partie reste lisible.
- Vérifié : Chromium, Firefox et WebKitGTK au format téléphone, réseau coupé. Pas vérifié : un vrai téléphone.

## 2026-12-24 — Mise en ligne de l'ensemble (Claude)

- Fait : PR 10 (les neuf pistes), 11 (vins connus) et 12 (gardes vérifiées) réunies et publiées, à la demande de Gaëtan.
  Sept tables et une colonne (`wine.couleur`) s'ajoutent au premier démarrage ; aucune table existante n'est vidée.
- Revenir en arrière : `git revert -m 1 <commit de fusion>` puis push sur `main`. L'ancien code tourne sur la base
  agrandie : essayé sur une base créée par l'ancien `main`. Notes et casiers restent en base, invisibles d'ici là.
- Attention : pas de sauvegarde faite avant publication, faute d'accès au serveur. Celle de la nuit (STACK.md §14)
  dépend de `RESTIC_REPOSITORY`, à vérifier.

## 2026-12-24 — Une base de vins connus (Claude)

- Fait : en tapant dans « Domaine » (ajout d'un vin, note du carnet), les vins connus s'affichent dessous ; un toucher
  remplit domaine, cuvée, appellation, région et type, « Annuler » remet ce qui était écrit. Les vins de la cave
  passent d'abord. Flux : frappe → `GET /partials/connus?domaine=` → `connus.chercher` (fichiers lus en mémoire au
  démarrage, et `wine` pour sa propre cave) → `_connus.html`. Rien n'est écrit en base, rien ne sort du serveur.
- Fait : 28 036 fiches dans `app/connus/`, un fichier par source et par licence (`SOURCES.md`) : X-Wines 24 261, Open Food
  Facts 341, Sirene 3 434 (le nom du domaine seul). Refaits par `scripts/vins_connus.py`.
- Fait : 53 appellations et mentions géographiques ajoutées dans `appellations_ajouts.txt`. Les 157 noms que l'INAO
  donne pour Bordeaux, le Languedoc et le Roussillon y sont tous ; il en manquait 53.
- Décision : priorité à ces trois régions (demande du porteur), le reste de la France gardé, l'étranger écarté.
- Décision : des fichiers en mémoire (environ 40 Mo pour l'application, une seconde au démarrage) — écarté : une table
  SQLite, qu'il faudrait remplir et migrer alors que ces données viennent du dépôt.
- Décision : rien de plus dans la page sans réseau ; les propositions demandent le réseau.
- Limite : les cuvées ne sont pas exhaustives, aucun registre public ouvert trouvé ne les recense. Une base existe
  chez Liv-ex (LWIN, plus de 200 000 vins, CC BY), mais son téléchargement passe par leur site.
- Pas vérifié : un vrai téléphone ; la justesse fiche par fiche.

## 2026-12-24 — Gardes, cépages et accords vérifiés sur sources (Claude)

- Fait : 252 appellations sur 520 lues sur une source, soit 417 couples appellation et couleur sur 919. Garde chiffrée
  par la source pour 347 : 72 gardées telles quelles, 275 changées par rapport à la mémoire. Pour les 70 autres, la source dit « à boire jeune » ou rien.
- Données : `app/sources.csv` (nouveau) garde pour chaque ligne la garde, les cépages et les accords lus, avec l'adresse
  de la page. `appellations.py` le lit et remplace la garde du profil. Une appellation absente n'est pas vérifiée. Rien
  en base, rien ne sort du serveur.
- Sources : fiches d'appellation du Guide Hachette ; L'Hôtellerie-Restauration, iDealwine et le BIVB pour les plats.
  Les pages ont été lues par un outil qui les résume. Les cépages y sont en vrac : leur tri par couleur est de Claude.
- Décision : la source dit jusqu'à quand garder, pas quand ouvrir. La fin vient d'elle ; le début reste celui du profil,
  sauf s'il dépasse le bas de sa fourchette. On retient la durée ordinaire, pas celle des grands millésimes — prudent.
- Décision : six profils recalés sur la médiane des appellations vérifiées (`bourgogne-grand`, `bourgogne-village`,
  `bourgogne-blanc-village`, `beaujolais-cru`, `chenin-sec`, `moelleux-bordeaux`). Déduit, pas sourcé ; ne joue que là où
  aucune garde n'a été lue.
- Corrigé : Côtes de Bordeaux n'existe qu'en rouge ; cinq rosés manquaient ; sept lignes de cépages.
- Corrigé dans le conseiller : rouge d'abord sur camembert, brie, munster et époisses ; rouge en second, après les doux,
  sur les bleus ; rosé avant blanc sur la charcuterie ; plus de bonus aux tanins sur le gibier à plumes ; un cabernet
  d'Anjou n'est plus « trop sec » pour des fraises (`conseil.py`).
- À relire : `plats.csv` a une colonne `source`, vide pour 21 plats sur 85. `profils.csv` a une colonne
  `accords_a_relire` : 62 accords sur 242. Force, tanin, acidité et sucre restent rédigés de mémoire.
- Deuxième source cherchée pour les gardes : sur 347, 100 recoupées, 24 divergentes, 223 à source unique (colonne `etat`).
  Elle vient surtout des deux tableaux d'iDealwine, par type de vin et non par appellation, qui se disent indicatifs ;
  sinon du comité des vins du Jura, d'un guide des AOP de Loire (éditeur non identifié) et de Vinatis.
- Décision : `fin_seconde` va de la fin de la « jeunesse » à la fin de la « maturité » d'iDealwine (jusqu'à celle des
  premiers crus pour les villages de Bourgogne). Recoupée si la première source y tombe, à un an près en bas.
- Décision : quand elles divergent, l'appli prend la borne de la deuxième source la plus proche de la première (Arbois
  blanc 8 ans et non 3, Corton-Charlemagne 20 et non 30) — écarté : la plus longue, qui ferait attendre trop tard.
- Attention : Monbazillac reste à 10 ans et « divergente » : Vinatis donne la même fourchette que Hachette, peut-être
  recopiée, et jusqu'à 20 ans sur certains millésimes ; l'INAO parle d'un « prodigieux vin de garde », sans chiffre.
- Chiffres : 520 appellations, et 591 noms reconnus avec les autres écritures (Moulis, Moulis-en-Médoc). Le 591 annoncé
  le 23/12 comptait ces noms.
- Attention : le Meursault de la cave de test passe de 2019 à 2014. Avec 2019, « un seul vin pour tout le repas »
  choisissait un Maury et laissait le plat principal sans verre ; corrigé depuis dans `repas.py`.

## 2026-12-24 — Export complet, Firefox et WebKit (Claude)

- Fait : l'export .xlsx a deux onglets de plus, relus par l'import. Carnet (`tasting`) et Casiers (`rack`, puis une ligne
  par bouteille de `slot`, dans l'ordre du rangement). Aller-retour dans une cave neuve testé : `tests/test_sauvegarde.py`.
- Flux : `/cave.xlsx` → `export.classeur` ; fichier → `lecture.analyser` (contrôle de chaque ligne) → aperçu →
  `donnees.enregistrer`, en une transaction → `wine`, `movement`, `rack`, `slot`, `tasting`. Rien ne part vers l'extérieur.
- Décision : un onglet présent remplace ce qui est en base, après la même case de confirmation que la cave ; un onglet
  absent ou mis sur « Ne pas importer » ne touche à rien. Fusionner deux carnets a été écarté : une note corrigée depuis
  l'export reviendrait en double.
- Corrigé : après un import de la cave, les notes perdaient leur vin et Carnet redemandait de noter une bouteille déjà
  notée. `degustation.relier` refait le lien par domaine, cuvée et millésime.
- Corrigé, vu dans Firefox et WebKit : un casier large faisait déborder toute la page Casiers ; un trait vertical
  apparaissait à côté de la vue active (Firefox) ; les points des goûts du Carnet s'étiraient en ovales (WebKit).
- Essayé dans Firefox 162 et WebKitGTK 2.52, au format téléphone : toutes les pages, boire, annuler, noter, ouvrir une place, repas,
  carte des invités, quiz, import, réseau coupé puis revenu.
- Corrigé dans Repas : réglé sur un seul vin, le plat principal restait sans verre pour 138 menus sur 216 (cave
  d'exemple), 0 maintenant. Il passe avant tous les autres accords (`repas._sans_vin`), et un poisson seul compte comme
  plat principal, plus le fromage ou le dessert (`menu.principal`). Contrepartie : moins de plats servis avec ce seul
  vin, 1,4 au lieu de 2,1 en moyenne. Sans vin qui convienne, la page le dit et propose quoi demander au caviste.
- Attention : « Annuler » une bouteille bue avant un import ne lui rend plus sa place, elle revient à ranger. La carte et
  les parties ne sont pas dans l'export (→ TODO.md).
- Pas vérifié : la vraie cave, et ce que seul un vrai téléphone montre. WebKitGTK partage le moteur de Safari, pas l'iPhone :
  installation sur l'écran d'accueil, copie gardée après plusieurs jours, clavier, encoche, mode avion.

## 2026-12-24 — Les neuf pistes assemblées (Claude)

- Fait : bilan, carnet, horizon, quiz, conseiller, casiers, carte des vins, cave sans réseau et repas complet réunis sur
  une branche. Les neuf branches d'origine restent intactes, pour choisir piste par piste.
- Décision : trois lieux et leurs vues, au lieu de six lignes ajoutées dans Profil. Cave (ce que j'ai) : Vins, Casiers,
  Horizon, Chiffres. Conseil (ce que j'ouvre) : Un vin, Un repas, La carte, À l'aveugle. Carnet (ce que j'ai bu) : Notes,
  Année, Journal. Profil ne garde que le code, l'import, l'export et l'appareil. Une nouvelle page s'ajoute dans `VUES`
  (`base_app.html`). Le bilan est donc coupé en deux : ses chiffres vont dans Cave, l'année et le journal dans Carnet.
- Liens ajoutés, tous en lecture : carnet (`tasting`) → `degustation.juger` → `conseil._gouts` → une raison de plus dans
  Conseil et Repas (16 points au plus : un accord classique avec le plat pèse davantage). Casiers (`slot`) →
  `casiers.situer` → la place dans Conseil, Repas et la copie sans réseau. Journal (`movement.commentaire`) → le plat déjà
  rempli quand on note un vin conseillé.
- Corrigé : `vins.mouvement` a gagné un paramètre dans deux pistes, `place` (casiers) et `cle` (sans réseau). Fusionnées
  telles quelles, la clé du téléphone tombait dans `place` et « Boire » échouait. `cle` se passe toujours par son nom.
- Corrigé : un repas renvoyé après une réponse perdue sortait ses bouteilles deux fois ; le bouton garde sa clé jusqu'à la
  réponse. Un geste parti de Conseil sans réseau perdait le nom du vin dans la file d'attente.
- Décision : la carte ouverte par un invité n'installe plus rien sur son téléphone (ni copie, ni service worker).
- Décision : annuler une bouteille bue remet le stock et la place, et retire la ligne du journal. Une note déjà écrite
  dans le carnet reste : elle se supprime à la main.
- Attention : une bouteille bue sans réseau libère la dernière place remplie ; on ne peut pas dire laquelle depuis là.
- Pas vérifié : la vraie cave, un vrai téléphone.

## 2026-12-24 — Le repas complet (Claude)

- Fait : page `/repas`, ouverte depuis Conseil. On écrit un menu (un plat par ligne, ou une phrase) et le nombre de
  convives ; elle donne un vin de la cave par plat, dans l'ordre du service, avec ses raisons, le nombre de bouteilles et
  quoi mettre au frigo ou en carafe. On peut changer un verre sans toucher aux autres, ou demander moins de vins.
- Flux : menu → `menu.lire` (vocabulaire de `phrase.py`) → `conseil.classer` pour chaque plat (lit `wine` et `movement`)
  → `repas.composer` → `repas.html`. Rien ne sort du serveur. Seul « Sortir ces bouteilles » écrit : `wine.quantite` et
  une ligne de `movement` par vin, ensemble ou pas du tout ; « Annuler » défait tout.
- Décision : les vins sont choisis ensemble, pas plat par plat. À la note du conseiller s'ajoutent des pénalités (sec
  après doux, blanc après rouge, plus léger après plus puissant, doublon, stock insuffisant). Quand le meilleur vin d'un
  plat est écarté pour ça, la page le dit — écarté : prendre le premier conseil de chaque plat.
- Décision : recherche par faisceau (`FAISCEAU`), donc sans garantie absolue. Comparée à toutes les combinaisons dans un
  test sur une petite cave, mêmes résultats ; environ une demi-seconde pour 400 vins et 8 plats.
- Décision : un verre par plat et par personne, deux sur le plat principal, 6 verres par bouteille (8 pour un vin doux).
- Fait : `db.transaction` se joint à une transaction déjà ouverte, pour sortir plusieurs vins d'un coup.
- Attention : pénalités et temps au frigo (cave supposée vers 14 °C) sont fixés de mémoire, comme les accords.
- Pas vérifié : la vraie cave, un vrai téléphone, Safari et Firefox.

## 2026-12-24 — Le conseiller (Claude)

- Fait : page `/conseil`, dans la barre et dans la feuille du bouchon (« Quoi ouvrir ? »). On écrit une phrase (« Un
  gigot pour 8, moins de 30 € »), elle donne une bouteille de la cave, ses raisons, le service, deux autres pistes, et
  pourquoi les autres sont écartées. Rien ne convient : elle dit quoi demander à un caviste. Depuis une bouteille,
  « Trouver un plat pour ce vin » fait l'inverse.
- Flux : phrase → `phrase.comprendre` (listes de mots de `plats.csv` et `appellations.txt`) → `Demande` →
  `conseil.classer` (lit `wine` et `movement`) → `conseil.html`. Rien n'est écrit, rien ne sort du serveur. « Boire »
  passe par la route existante et range le plat dans `movement.commentaire`, que le conseiller relit ensuite.
- Décision : des règles et des points, aucun modèle de langue ni service externe (demande du porteur). Chaque règle porte
  sa phrase : la raison affichée est toujours celle qui a compté.
- Décision : tout l'état est dans l'URL, sans JavaScript ni table — « retour » annule un choix — écarté : une
  conversation enregistrée.
- Décision : l'étoile reste « jamais proposée d'elle-même » ; il faut écrire « exceptionnel » ou toucher le bouton.
- Fait : `profils.csv` gagne force, tanin, acidité, sucre et une appellation d'exemple ; riesling, gewurztraminer et pinot
  gris d'Alsace ont chacun leur profil (la garde estimée du riesling et des deux autres change un peu).
- Attention : plats, accords et notes de structure sont rédigés de mémoire, sans source — à faire relire.

## 2026-12-24 — Bilan : l'année en bouteilles, la cave en chiffres, le journal (Claude)

- Fait : `/bilan`, ouvert par une ligne de Profil, en trois vues. Année : un bouchon par bouteille bue, mois par mois,
  taché à la couleur du vin ; valeur bue, bouteilles ouvertes avant, pendant ou après leur garde, doyenne, écart avec
  l'an d'avant. Cave (`/bilan/cave`) : rythme sur 12 mois, bouteilles pressées face à ce rythme, prix payé et valeur,
  répartitions qui ouvrent la cave filtrée. Journal (`/bilan/journal`) : recherche, sens, mois, année.
- Données : lecture seule de `movement` et `wine`, aucune colonne ajoutée. Calculs dans `app/bilan.py`.
- Décision : une ligne de journal sans date, sans nombre ou sans sens se lit dans le journal mais ne compte dans aucun
  total — la deviner fausserait l'année. Chaque chiffre partiel dit sur combien de bouteilles il porte.
- Décision : une garde estimée d'après l'appellation ne sert pas à dire qu'une bouteille a été ouverte trop tôt ou trop
  tard. L'écart avec l'an d'avant et le rythme ne s'affichent que si le journal couvre la période.
- Décision : le liège sert aussi aux bouteilles bues, parce que c'est le même bouchon, une fois sorti.
- Décision : une cave filtrée affiche « Enlever les filtres et voir toute la cave » — sur téléphone, rien ne disait
  qu'elle l'était.
- Limite : la valeur bue est la valeur actuelle du vin, le journal ne garde pas celle du jour. Un vin supprimé, ou un
  import dont le nom ne correspond pas, donne « type inconnu » et sort de la valeur.
- Pas vérifié : la vraie cave, un vrai téléphone, Safari et Firefox.

## 2026-12-24 — Horizon : la cave projetée sur 15 ans (Claude)

- Fait : page `/horizon`, ouverte depuis Profil. Une étagère par année, un rond par bouteille : à ouvrir, manquante, ou
  pas bue à temps. Le rythme se règle, et des vins à racheter comblent les creux ; les choisir redessine les étagères.
- Données : lit `wine` et `movement`, n'écrit rien en base, n'envoie rien. Rythme et achats envisagés sont dans
  l'adresse ; le dernier rythme choisi est aussi gardé un an dans un cookie `rythme`.
- Décision : chaque année on ouvre d'abord ce dont la garde finit le plus tôt — c'est l'ordre qui perd le moins de
  bouteilles, donc un « de trop » l'est vraiment — écarté : compter chaque année tous les vins prêts, une même
  bouteille y serait comptée dix fois.
- Décision : le rythme vient du journal seulement s'il remonte à un an, sinon 12 par an — un journal de deux semaines
  donnerait un chiffre faux. L'année en cours ne compte que les jours restants.
- Décision : vins étoilés, garde terminée et garde inconnue sont listés à part, jamais placés.
- Décision : les achats sont supposés faits aujourd'hui, au millésime en boutique (année − 2 en rouge et doux, − 1
  sinon) ; hors des appellations déjà en cave, ils viennent d'une courte liste (`REPERES`), sans prix.
- À savoir : gardes estimées de mémoire ; la projection ne vaut pas mieux qu'elles.

## 2026-12-24 — Carnet de dégustation (Claude)

- Fait : `/carnet`, ouvert depuis le Profil, depuis la page d'une bouteille et juste après « Boire ». On note un vin de
  la cave ou bu ailleurs : un avis (cinq verres), ce qui a gêné, le plat, quelques mots. Table ajoutée : `tasting`.
  Dès quatre vins différents, la page décrit les goûts, trie la cave (pour toi, à découvrir, pour tes invités) et
  propose des appellations jamais goûtées.
- Flux : formulaire → `POST /carnet` → `tasting` ; `GET /carnet` → `tasting` + `wine` + fichiers d'appellations →
  `gouts.calculer()` → page. Aucune tâche de fond, rien ne part vers l'extérieur.
- Décision : des moyennes, pas de modèle — l'effet d'un trait (type, cépage, goût, région, maturité) est l'écart entre
  les vins qui le portent et le niveau habituel de la personne, ramené vers zéro quand il y a peu de vins. Chaque
  phrase se vérifie dans « Toutes tes moyennes » — écarté : une note prédite avec décimale, trop précise pour ce qu'on
  sait. Les goûts ne sont jamais écrits en base.
- Décision : un vin bu dix fois compte une fois ; une bouteille abîmée ne compte pas ; un reproche (« trop boisé »)
  retire 1,5 point à ce trait seulement, pas au vin.
- Décision : le vin est recopié dans `tasting`, comme dans `movement` : une note survit à la suppression du vin et à
  un import. Tant que le vin est en cave, sa fiche à jour sert aux calculs.
- Pour les autres écrans : `degustation.gouts(conn, cave)` puis `gouts.affinite(g, vin, annee)`.
- Limite : les goûts sont ceux de l'appellation, pas de la bouteille ; ils valent ce que vaut `app/profils.csv`, qui
  reste à faire relire. Le carnet n'est pas dans l'export .xlsx (→ TODO.md).
- Pas vérifié : un vrai téléphone, Safari et Firefox.

## 2026-12-24 — Le plan des casiers (Claude)

- Fait : page Casiers (`/casiers`, depuis Profil). On dessine ses casiers, on touche une place pour y ranger, boire,
  déplacer ou sortir une bouteille ; « Où est… » et les statuts montrent les bouteilles sur le plan. La place
  s'affiche aussi sur la page du vin et dans « Boire ». Aucune tâche de fond, rien ne part vers l'extérieur.
- Données : tables `rack` (un casier) et `slot` (une ligne par bouteille rangée), ajoutées sans toucher aux autres.
  Boire, annuler ou modifier : route → `vins.py` → `casiers.ajuster()` ou `rendre()` → `slot`, dans la même
  transaction que `wine.quantite`.
- Décision : boire sans dire quelle bouteille libère d'abord celles qui ne sont pas rangées, puis la dernière place
  remplie ; l'écran dit laquelle et permet de corriger (« Elle était ailleurs ») — le plan ne montre jamais plus de
  bouteilles que le stock — écarté : poser la question avant chaque gorgée.
- Décision : une place quittée en buvant garde sa ligne, liée au mouvement, pour qu'« Annuler » la rende.
- Décision : un import remplace les vins mais garde le plan, par domaine, cuvée et millésime.
- Attention : baisser la quantité dans « Modifier » libère les dernières places sans le signaler. L'export .xlsx ne
  contient pas encore les places (→ TODO.md).
- Pas vérifié : un vrai téléphone devant de vrais casiers, Safari et Firefox.

## 2026-12-24 — La cave sans réseau (Claude)

- Fait : au fond de la cave sans réseau, la cave s'ouvre quand même (liste, recherche, fiche). Boire, Ajouter et rentrer
  un vin nouveau sont notés sur l'appareil, puis envoyés au retour du réseau. Profil : date de la copie, installation.
- Flux de lecture : page ouverte → `GET /api/hors-ligne` (lit `wine`, sans prix ni valeur) → IndexedDB. Réseau absent, ou
  muet pendant 5 s → le service worker sert `/hors-ligne`, page sans donnée → remplie avec la copie.
- Flux d'écriture : geste → IndexedDB → `POST /api/gestes`, un par un, dans l'ordre → `wine.quantite` + `movement` +
  `geste`, dans la même transaction → le geste quitte l'appareil. Le journal porte le jour du geste, pas celui de l'envoi.
- Décision : une clé tirée au hasard par geste, gardée dans la table `geste` (ajoutée) — une réponse perdue fait renvoyer
  le geste, il ne doit compter qu'une fois ; les Boire et Ajouter faits en ligne la portent aussi (en-tête `X-Geste`) —
  écarté : comparer les dates et les quantités.
- Décision : un geste refusé (bouteille déjà bue ailleurs, vin supprimé) reste affiché avec sa raison, jusqu'à ce qu'on le
  retire — écarté : l'oublier en silence.
- Décision : une seule page de secours, sans donnée — écarté : garder les pages déjà ouvertes, qui montreraient la cave
  d'un autre après un changement de code.
- Décision : la copie est effacée au verrouillage et sur l'écran du code. Un geste porte le numéro de sa cave : il n'est
  ni montré ni envoyé dans une autre, il attend qu'elle soit rouverte.
- À savoir : modifier, étoiler et supprimer demandent du réseau. Un geste d'une cave fermée avant l'envoi reste dans le
  stockage du navigateur, avec le nom du vin, sans être affiché.
- Pas vérifié : un vrai téléphone, Safari et Firefox. Sur iPhone, l'envoi attend qu'on rouvre l'application ; sur Android,
  Chrome peut le faire seul.
- À suivre : → TODO.md

## 2026-12-24 — La carte des vins pour les invités (Claude)

- Fait : page `/carte`, ouverte depuis le Profil. La carte se compose seule avec ce qui est en stock et bon à boire,
  puis on coche, on décoche, on écrit un mot aux invités. `/carte/apercu` la montre en grand et l'imprime en A4.
- Fait : un lien et un QR code (`/invite/<jeton>`) ouvrent la carte à jour sans code d'accès, en lecture. Tables
  ajoutées : `carte` (titre, réglages, jeton) et `carte_vin` (choix à la main, mot). `wine` n'est que lue.
- Flux : `GET /invite/<jeton>` → `carte` (jeton → cave) → `wine` + `carte_vin` → `carte.composer()` → gabarit.
  Rien ne part à l'extérieur : le QR code est dessiné par le serveur.
- Décision : `composer()` recopie des champs choisis au lieu de passer la ligne de la base au gabarit — un prix ou une
  note personnelle ne peut pas fuiter par une erreur de gabarit. Seule trace du stock : « dernière bouteille ».
- Décision : jamais d'office sur la carte, un vin exceptionnel, trop jeune ou à la garde terminée.
- Décision : un choix survit à un import, retrouvé par domaine, cuvée et millésime — sinon une bouteille gardée pour
  soi reviendrait sous les yeux des invités. Limite : renommée dans le tableur, elle n'est plus reconnue.
- Décision : exception au verrou de STACK.md §8 pour `/invite/`, protégé par un jeton aléatoire de 128 bits. Changer
  le code de la cave ne coupe pas ce lien ; « Arrêter le partage » le fait, et le suivant est différent.
- Décision : dépendance `segno` (QR code, Python pur, sans dépendance) — la bibliothèque standard ne sait pas le faire.
- Décision : chaque type de vin prend la couleur de sa robe, et l'année tient la place du prix. Sur papier, la robe
  devient un trait dans la marge.
- Attention : une bouteille ajoutée à la cave entre d'elle-même sur la carte partagée si elle est bonne à boire.
- Pas vérifié : une vraie imprimante, un QR code scanné par un vrai téléphone, Safari et Firefox.

## 2026-12-24 — À l'aveugle : deviner ses propres bouteilles (Claude)

- Fait : `/aveugle`, ouvert par une ligne du Profil. Seul, cinq bouteilles de sa cave et jusqu'à quatre questions
  chacune (cépage, région, bouteille, millésime) ; l'étiquette se remplit à chaque réponse. À table, on cache une vraie
  bouteille, le téléphone passe de main en main, et rien n'est dévoilé avant la dernière réponse.
- Données : lit `wine` et les fichiers d'appellations ; écrit la table `partie` (questions, réponses et prénoms en
  JSON), effaçable depuis la page. La cave n'est jamais modifiée. Aucune tâche de fond, rien ne part à l'extérieur.
- Décision : cépages et goût sont rédigés de mémoire et valent pour l'appellation. Un choix qui irait aussi avec le
  goût affiché n'est jamais proposé comme faux, et la question est sautée s'il n'en reste pas (la plupart des rosés
  n'ont pas de question de cépage). Accords et gardes ne sont pas demandés — écarté : un barème nuancé.
- Décision : les vins jamais vus ou ratés la dernière fois sortent plus souvent.
- Décision : une partie non finie est remplacée quand on en commence une autre du même mode.
- Corrigé : Tokaj était rangé en « Allemagne, Autriche et Suisse » dans `appellations.txt`, il passe en Hongrie.
- Pas vérifié : un vrai téléphone, Safari et Firefox. L'export .xlsx ne contient pas les parties.

## 2026-12-23 — Préremplir un vin d'après son appellation (Claude)

- Fait : 591 appellations (504 françaises, dont 70 IGP) dans `app/appellations.txt`, rattachées à 78 profils dans
  `app/profils.csv` (cépages, goût, accords, service, garde). Le formulaire montre ce que l'appellation donne, la page
  du vin l'affiche. Colonne ajoutée : `wine.couleur` (type de vin), lue et écrite aussi par l'import et l'export.
- Décision : ces informations sont calculées à l'affichage, jamais écrites en base — corriger un fichier corrige toutes
  les caves, et une estimation ne se confond pas avec une saisie — écarté : recopier les valeurs dans chaque vin.
- Décision : une garde estimée porte le mot « estimation » et ne donne jamais « Passé », seulement « À boire vite ».
- Décision : le contenu est rédigé de mémoire, sans source officielle recoupée — à faire relire (→ TODO.md).
- Décision : l'application s'appelle « Bouchon » (demande du porteur) ; « Cave » ne désigne plus que la liste des
  vins, et le titre en haut de cette page disparaît. L'onglet allumé dit où on est.
- `.gitignore` ignore tous les .csv pour protéger les vraies caves : `app/profils.csv` y a son exception.

## 2026-12-23 — Se repérer et noter : quatre lieux, le bouchon et l'étoile (Claude)

- Fait : quatre lieux qui se reconnaissent sans lire. La porte est le seul écran lie-de-vin plein ; la cave est rangée
  par urgence (`vins.par_urgence`) ; chaque bouteille a sa page (`/vins/{id}`) à la couleur de son statut, sans barre ;
  le profil est une suite de lignes avec les totaux.
- Fait : le bouchon de la barre s'ouvre en deux touches, « Boire » ou « Ajouter » (`/partials/bouchon`, puis
  `POST /vins/{id}/boire` ou `/ajouter`). Écrit dans `wine.quantite` et `movement`, annulable.
- Fait : l'étoile « vin exceptionnel », colonne `wine.etoile` ajoutée par migration, `POST /vins/{id}/etoile`. Un vin
  étoilé n'apparaît pas dans « À ouvrir en priorité » du bouchon ; la recherche le trouve toujours.
- Fait : export `/cave.xlsx` (onglets Cave et Journal), fabriqué en mémoire. Colonne « Exceptionnel » lue et écrite.
- Décision : bouchon de liège dans son goulot et étoile marquée au fer sur le liège, choisis par le porteur du projet
  sur trois directions — deux couleurs de plus dans la charte, liège et brun brûlé, réservées à ces deux signes —
  écarté : la voûte et la capsule. La voûte reste dans le logo et sur la porte.
- Décision : sur téléphone, plus de filtres, de tableau ni de totaux dans la cave ; ils restent sur ordinateur. Le
  verrouillage n'est plus que dans le profil. Écarts assumés au cahier des charges (§3.2 et liste alphabétique).
- Attention : importer un tableur sans colonne « Exceptionnel » remplace la cave et efface donc les étoiles.
- Pas vérifié : un vrai téléphone, Safari et Firefox.

## 2026-12-23 — Étape 2 : la barre du bas (Claude)

- Fait : barre Cave / Bouteille / Profil, proposition A choisie par le porteur du projet sur trois maquettes. Le bouton
  central, en forme de voûte, ouvre « Boire / Ranger » depuis toutes les pages (`GET /partials/bouteille`) ; « Boire »
  passe par la route existante `POST /vins/{id}/sortie`, avec « Annuler ».
- Fait : la page Données devient Profil (`/profil`) et permet de changer son code (`POST /profil/code`, colonne
  `cellar.code`) ; les autres appareils sont déconnectés, celui qui change le code reste ouvert.
- Décision : les onglets Synthèse et Journal, présents sur la maquette, arrivent avec leur page — écarté : des onglets
  qui mènent à un écran vide.
- Décision : sur téléphone, « Ajouter un vin » quitte l'en-tête et passe dans « Ranger » ; il reste sur ordinateur.

## 2026-12-22 — Créer sa cave sans SSH (Claude)

- Fait : bouton « Créer ma cave » sur l'écran d'accès (`POST /nouvelle-cave`, une ligne dans `cellar`). Le code
  s'affiche sur l'écran d'accueil tant que la cave est vide, et toujours dans Données.
- Décision : création ouverte à qui connaît l'adresse, comme le prévoit la phase 1 du cahier des charges — personne
  n'a à passer par le VPS — écarté : afficher le code dans les journaux GitHub, qui sont publics.
  Limites : 5 créations par IP en 15 min, 50 caves en tout.

## 2026-12-22 — Étape 1 : rentrer une cave (Claude)

- Fait : accès par code, page Cave (recherche, filtres, fiches et tableau, ajout, modification, suppression, ± 1
  bouteille, annulation), import .xlsx et .csv avec aperçu. Tables `cellar`, `attempt`, `wine`, `movement`. Aucune
  tâche de fond, rien n'est envoyé à l'extérieur ; le fichier importé est lu puis oublié, jamais rangé sur le serveur.
- Décision : données dans SQLite sur le serveur — choix du porteur du projet, la stack reste simple et la même cave
  s'ouvre sur tous les appareils — écarté : chiffrement dans le navigateur avec phrase de passe et synchronisation
  (§3 du cahier des charges). Conséquence : qui administre le serveur peut lire les caves ; la page Données le dit.
- Décision : un code par cave, au lieu du code unique de STACK.md §8 — un code partagé montrerait toutes les caves à
  tout le monde — écarté : comptes et mots de passe. Chaque requête SQL filtre sur `cellar_id`, tiré du cookie signé.
- Décision : le cookie dure un an (défaut de STACK.md) — sortir une bouteille en deux gestes — écarté : redemander le
  code à chaque ouverture. « Verrouiller » est sur toutes les pages.
- Décision : contre les formulaires postés depuis un autre site, contrôle de `Sec-Fetch-Site` et cookie `SameSite=Lax`
  — trois lignes dans le middleware — écarté : jeton CSRF dans chaque formulaire.
- Décision : calculs et import repris de l'ancienne application Streamlit, réécrits sans pandas — quelques boucles
  suffisent. Dépendance ajoutée : `openpyxl`, la bibliothèque standard ne lit pas le .xlsx.
- Décision : police Fraunces ajoutée à `vendor.toml` (charte). `public = false` : pas d'indexation.
- Corrigé : la connexion SQLite du boilerplate échouait quand deux requêtes se croisaient (168 erreurs sur 200 avec 10
  requêtes en parallèle, 0 après). À reporter dans le boilerplate.
- Codes, sur le VPS en root : `cd /home/bouchon/app && runuser -u bouchon -- env HOME=/home/bouchon
  BOUCHON_DATA_DIR=/home/bouchon/data uv run --frozen --no-dev bouchon code`. Remplacer `code` par `cave "Nom"` pour
  ajouter une cave, par `code --nouveau "Nom"` pour changer un code.
- Pas vérifié : la vraie cave (totaux comparés au tableur), un vrai téléphone, Safari et Firefox.
- À suivre : → TODO.md

## 2026-12-22 — Création

- Projet `bouchon` initialisé depuis friponetgalopin/boilerplate v1.6.2, domaine `bouchon.ebgn.fr`.

