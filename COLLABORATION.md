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

