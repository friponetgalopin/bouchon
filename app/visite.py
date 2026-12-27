"""La cave garnie qu'on visite avant de créer la sienne : une cave à part, avec ses casiers, son carnet, son journal.

Domaines et prix inventés. Tout est compté à partir du jour de la visite : la cave ne vieillit pas.
"""

import sqlite3
from datetime import date, timedelta

from app import autres, casiers, db, degustation, vins

# (domaine, cuvée, appellation, type, âge, bouteilles rentrées, prix en €, casier)
VINS = (
    ("Château Haut-Marelle", "", "Pauillac", "rouge", 16, 3, 62, "Mur du fond"),
    ("Château Haut-Vernet", "", "Saint-Émilion Grand Cru", "rouge", 11, 6, 34, "Mur du fond"),
    ("Château Larroque-Basse", "", "Pessac-Léognan", "rouge", 8, 6, 29, "Mur du fond"),
    ("Mas des Ombrées", "Vieilles vignes", "Terrasses du Larzac", "rouge", 6, 6, 22, "Mur du fond"),
    ("Mas de la Serre Haute", "", "Pic Saint-Loup", "rouge", 4, 6, 17, "Mur du fond"),
    ("Domaine Pujol-Carrère", "", "Collioure", "rouge", 5, 4, 19, "Mur du fond"),
    ("Domaine Vautrin-Lacombe", "", "Gigondas", "rouge", 7, 5, 21, "Mur du fond"),
    ("Domaine Ferréol", "Les Terrasses", "Cornas", "rouge", 9, 3, 44, "Mur du fond"),
    ("Domaine Maraudin", "", "Volnay", "rouge", 7, 3, 52, "Mur du fond"),
    ("Domaine Thévenard", "Côte du Py", "Morgon", "rouge", 3, 6, 15, "Mur du fond"),
    ("Domaine des Quatre Lunes", "", "Chinon", "rouge", 5, 5, 13, "Mur du fond"),
    ("Domaine Etcheverria", "", "Madiran", "rouge", 1, 6, 16, "Caisse sous l'escalier"),
    ("Domaine Colombier-Rey", "", "Chablis", "blanc", 4, 6, 20, "Clayettes"),
    ("Domaine Maraudin", "", "Meursault", "blanc", 6, 2, 58, "Clayettes"),
    ("Domaine de la Grève", "", "Muscadet Sèvre et Maine", "blanc", 3, 6, 9, "Clayettes"),
    ("Domaine Aubrac-Tessier", "", "Sancerre", "blanc", 2, 6, 18, "Clayettes"),
    ("Domaine Kessler-Roth", "", "Alsace Riesling", "blanc", 5, 4, 16, "Clayettes"),
    ("Domaine Rocalba", "", "Bandol", "rosé", 1, 6, 19, "Clayettes"),
    ("Champagne Devaudry", "Brut", "Champagne", "bulles", 5, 6, 33, "Clayettes"),
    ("Château Montgrand-Laur", "", "Sauternes", "doux", 14, 2, 39, "Mur du fond"),
    ("Mas Cantarell", "", "Banyuls", "doux", 9, 3, 24, "Mur du fond"),
)
ETOILE = ("Pauillac",)
CASIERS = (
    {"nom": "Mur du fond", "rangees": 7, "colonnes": 9, "par_place": 1},
    {"nom": "Clayettes", "rangees": 3, "colonnes": 3, "par_place": 6},
    {"nom": "Caisse sous l'escalier", "rangees": 1, "colonnes": 1, "par_place": 6},
)
# (appellation bue, il y a combien de jours, plat, note ou None, commentaire)
BUES = (
    ("Muscadet Sèvre et Maine", 3, "les huîtres", None, ""),
    ("Champagne", 11, "l'apéritif", 4, "Bulle fine, vite finie."),
    ("Morgon", 26, "la charcuterie", 4, "Servi frais, très cerise."),
    ("Gigondas", 48, "le gigot", 5, "Carafé une heure. À racheter."),
    ("Sancerre", 75, "le crottin de Chavignol", 3, ""),
    ("Chinon", 102, "l'andouillette", 3, ""),
    ("Bandol", 160, "la ratatouille", 4, ""),
    ("Chablis", 214, "le poisson grillé", 2, "Trop froid à l'ouverture."),
    ("Saint-Émilion Grand Cru", 290, "le magret", 4, ""),
)
AUTRES = (("Vieux rhum agricole", "Rhum", 1), ("Bas-armagnac, 20 ans", "Armagnac", 1), ("Cidre fermier", "Cidre", 5))


def remplir(conn: sqlite3.Connection, cave: int, jour: date) -> None:
    vide = dict.fromkeys(vins.CHAMPS) | {"region": "", "notes": ""}
    with db.transaction(conn):
        ids = {}
        for domaine, cuvee, appellation, couleur, age, nombre, prix, _ in VINS:
            ligne = {"domaine": domaine, "cuvee": cuvee, "appellation": appellation, "couleur": couleur}
            ligne |= {"millesime": jour.year - age, "quantite": nombre, "valeur": prix * 100}
            ligne["etoile"] = appellation in ETOILE
            ids[appellation] = vins.ajouter(conn, cave, vide | ligne)
        for appellation, jours, plat, note, commentaire in BUES:
            bue = jour - timedelta(days=jours)
            vins.mouvement(conn, cave, ids[appellation], vins.SORTIE, 1, bue, f"Avec {plat}")
            if note:
                ligne = {"date": bue.isoformat(), "note": note, "reproches": "", "plat": plat}
                w = vins.un(conn, cave, ids[appellation])
                degustation.ajouter(conn, cave, w["id"], w, ligne | {"commentaire": commentaire})
        racks = {c["nom"]: casiers.creer(conn, cave, c) for c in CASIERS}
        for _, _, appellation, *_, casier in VINS:
            casiers.ranger(conn, cave, ids[appellation], *_premiere_place(conn, racks[casier]), suite=True)
        for nom, genre, quantite in AUTRES:
            autres.ajouter(conn, cave, {"nom": nom, "genre": genre, "quantite": quantite, "notes": ""})


def _premiere_place(conn: sqlite3.Connection, rack_id: int) -> tuple[int, int, int]:
    """La place qui suit la dernière bouteille rangée, ou la même s'il y reste de la place."""
    r = conn.execute("SELECT * FROM rack WHERE id = ?", (rack_id,)).fetchone()
    n = conn.execute("SELECT count(*) FROM slot WHERE rack_id = ?", (rack_id,)).fetchone()[0] // r["par_place"]
    return rack_id, n // r["colonnes"] + 1, n % r["colonnes"] + 1
