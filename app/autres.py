"""Le rayon « Autres bouteilles » : tout ce qui n'est pas du vin. Table à part, donc jamais lue par le conseil,
la garde, le quiz, la carte, les casiers ni les bilans. Chaque fonction reçoit cellar_id et filtre dessus."""

import sqlite3

from app import garde

CHAMPS = ("nom", "genre", "quantite", "notes")
# Proposées à la saisie, dans l'ordre de la liste ; le genre reste un texte libre.
GENRES = (
    "Whisky",
    "Rhum",
    "Gin",
    "Vodka",
    "Tequila",
    "Cognac",
    "Armagnac",
    "Eau-de-vie",
    "Liqueur",
    "Apéritif",
    "Bière",
    "Cidre",
    "Sans alcool",
)


def tous(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM autre WHERE cellar_id = ? ORDER BY id", (cellar_id,))
    return sorted(map(dict, rows), key=lambda b: garde.normaliser(b["nom"]))


def chercher(conn: sqlite3.Connection, cellar_id: int, q: str) -> list[dict]:
    """Celles qui restent en cave et qui contiennent chaque mot cherché."""
    mots = garde.normaliser(q).split()

    def garder(b: dict) -> bool:
        texte = garde.normaliser(f"{b['nom']} {b['genre']} {b['notes']}")
        return b["quantite"] > 0 and all(mot in texte for mot in mots)

    return [b for b in tous(conn, cellar_id) if garder(b)]


def par_genre(bouteilles: list[dict]) -> list[tuple[str, list[dict]]]:
    """Les genres proposés, puis ceux écrits à la main par ordre alphabétique, puis ce qui n'en a pas."""
    titres, groupes = {garde.normaliser(g): g for g in GENRES}, {}
    rangs = {cle: rang for rang, cle in enumerate(titres)}
    for b in bouteilles:
        cle = garde.normaliser(b["genre"])
        titres.setdefault(cle, b["genre"] or "Sans catégorie")
        groupes.setdefault(cle, []).append(b)
    ordre = sorted(groupes, key=lambda cle: (not cle, rangs.get(cle, len(rangs)), cle))
    return [(titres[cle], groupes[cle]) for cle in ordre]


def un(conn: sqlite3.Connection, cellar_id: int, autre_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM autre WHERE id = ? AND cellar_id = ?", (autre_id, cellar_id)).fetchone()


def valider(ligne: dict) -> dict[str, str]:
    erreurs = {}
    if not ligne["nom"]:
        erreurs["nom"] = "Nom à indiquer."
    if (ligne["quantite"] or 0) < 0:
        erreurs["quantite"] = "Nombre positif attendu, ou rien."
    return erreurs


def ajouter(conn: sqlite3.Connection, cellar_id: int, ligne: dict) -> None:
    conn.execute(
        "INSERT INTO autre(cellar_id, nom, genre, quantite, notes) VALUES (?, ?, ?, ?, ?)",
        (cellar_id, *(ligne[c] for c in CHAMPS)),
    )


def modifier(conn: sqlite3.Connection, cellar_id: int, autre_id: int, ligne: dict) -> None:
    conn.execute(
        "UPDATE autre SET nom = ?, genre = ?, quantite = ?, notes = ? WHERE id = ? AND cellar_id = ?",
        (*(ligne[c] for c in CHAMPS), autre_id, cellar_id),
    )


def compter(conn: sqlite3.Connection, cellar_id: int, autre_id: int, ecart: int) -> None:
    conn.execute(
        "UPDATE autre SET quantite = max(quantite + ?, 0) WHERE id = ? AND cellar_id = ?", (ecart, autre_id, cellar_id)
    )


def supprimer(conn: sqlite3.Connection, cellar_id: int, autre_id: int) -> None:
    conn.execute("DELETE FROM autre WHERE id = ? AND cellar_id = ?", (autre_id, cellar_id))


def remplacer(conn: sqlite3.Connection, cellar_id: int, lignes: list[dict]) -> None:
    conn.execute("DELETE FROM autre WHERE cellar_id = ?", (cellar_id,))
    for ligne in lignes:
        ajouter(conn, cellar_id, ligne)
