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

