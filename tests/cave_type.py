"""Une cave variée, pour juger le conseiller : (domaine, appellation, type, millésime, quantité, valeur en €)."""

from app import vins

VINS = (
    ("Pradel", "Pauillac", "rouge", 2012, 3, 55),
    ("Bastor", "Saint-Émilion", "rouge", 2016, 6, 28),
    ("Lormont", "Bordeaux", "rouge", 2022, 12, 9),
    ("Chanteau", "Chinon", "rouge", 2020, 4, 14),
    ("Dalmas", "Terrasses du Larzac", "rouge", 2019, 6, 22),
    ("Ferrand", "Hermitage", "rouge", 2010, 2, 90),
    ("Joly", "Morgon", "rouge", 2021, 5, 16),
    ("Rameau", "Volnay", "rouge", 2017, 2, 60),
    ("Tissier", "Madiran", "rouge", 2015, 3, 18),
    ("Collin", "Chablis", "blanc", 2021, 6, 20),
    ("Moreau", "Meursault", "blanc", 2019, 2, 65),
    ("Guerin", "Muscadet Sèvre et Maine", "blanc", 2023, 6, 9),
    ("Vacheron", "Sancerre", "blanc", 2023, 4, 19),
    ("Weber", "Alsace Gewurztraminer", "blanc", 2021, 3, 17),
    ("Perret", "Savoie", "blanc", 2023, 5, 10),
    ("Clairac", "Bandol", "rosé", 2025, 3, 21),
    ("Lenoir", "Champagne", "bulles", 2019, 4, 38),
    ("Castel", "Sauternes", "doux", 2009, 2, 45),
    ("Vidal", "Maury", "doux", 2015, 2, 18),
    ("Berthier", "Arbois", "blanc", 2018, 2, 24),
    ("Sorel", "Pommard", "rouge", 2024, 6, 48),
)


def remplir(conn, cave) -> None:
    vide = dict.fromkeys(vins.CHAMPS) | {"cuvee": "", "region": "", "notes": ""}
    for domaine, appellation, couleur, millesime, quantite, valeur in VINS:
        ligne = {"domaine": f"Domaine {domaine}", "appellation": appellation, "couleur": couleur}
        ligne |= {"millesime": millesime, "quantite": quantite, "valeur": valeur * 100}
        vins.ajouter(conn, cave, vide | ligne)
