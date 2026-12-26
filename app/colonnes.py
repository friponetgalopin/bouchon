"""Les onglets du fichier .xlsx et leurs en-têtes : écrits par export.py, relus par lecture.py."""

COLONNES = {
    "cave": {
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "appellation": "Appellation",
        "region": "Région",
        "millesime": "Millésime",
        "quantite": "Quantité",
        "prix_achat": "Prix d'achat",
        "valeur": "Valeur actuelle",
        "date_achat": "Date d'achat",
        "garde_debut": "Garde (début)",
        "garde_fin": "Garde (fin)",
        "notes": "Notes",
        "etoile": "Exceptionnel",
        "couleur": "Couleur",
    },
    "journal": {
        "date": "Date",
        "mouvement": "Mouvement",
        "vin": "Vin",
        "millesime": "Millésime",
        "nombre": "Nombre de bouteilles",
        "commentaire": "Commentaire",
    },
    "carnet": {
        "date": "Date",
        "note": "Note",
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "millesime": "Millésime",
        "appellation": "Appellation",
        "region": "Région",
        "couleur": "Couleur",
        "garde_debut": "Garde (début)",
        "garde_fin": "Garde (fin)",
        "reproches": "Reproches",
        "plat": "Plat",
        "commentaire": "Commentaire",
    },
    # D'abord une ligne par casier, sans place ; puis une ligne par bouteille rangée, dans l'ordre du rangement.
    "casiers": {
        "nom": "Casier",
        "rangees": "Rangées",
        "colonnes": "Colonnes",
        "par_place": "Bouteilles par place",
        "place": "Place",
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "millesime": "Millésime",
    },
    # La première ligne porte les réglages (« Décrire le goût » rempli) ; les suivantes, les vins choisis à la main.
    # Le lien des invités est un secret : il n'est pas dans le fichier.
    "carte": {
        "titre": "Titre",
        "sous_titre": "Sous le titre",
        "decrire": "Décrire le goût",
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "millesime": "Millésime",
        "choix": "Sur la carte",
        "mot": "Mot pour les invités",
    },
    # Seul « Détail » est relu ; les autres colonnes sont là pour être lues dans le tableur.
    "parties": {
        "date": "Date",
        "mode": "Partie",
        "joueurs": "Joueurs",
        "bouteilles": "Bouteilles",
        "score": "Score",
        "detail": "Détail",
    },
    "autres": {"nom": "Nom", "genre": "Ce que c'est", "quantite": "Quantité", "notes": "Notes"},
}
AUTRES = "Autres bouteilles"  # le seul onglet dont le nom n'est pas la clé : « Autres » seul est trop courant
# La colonne sans laquelle ce n'est pas le bon onglet.
REPERES = {
    "cave": "domaine",
    "journal": "vin",
    "carnet": "note",
    "casiers": "nom",
    "carte": "decrire",
    "parties": "detail",
    "autres": "nom",
}
VARIANTES = {
    "cave": {
        "annee": "millesime",
        "qte": "quantite",
        "prix achat": "prix_achat",
        "valeur": "valeur",
        "date achat": "date_achat",
        "garde debut": "garde_debut",
        "type": "couleur",
        "garde fin": "garde_fin",
    },
    "journal": {"mouvement (entree/sortie)": "mouvement", "bouteilles": "nombre", "annee": "millesime"},
    "carnet": {},
    "casiers": {},
    "carte": {},
    "parties": {},
    "autres": {"type": "genre", "bouteilles": "quantite"},
}
