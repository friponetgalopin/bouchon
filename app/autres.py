"""Le rayon « Autres bouteilles » : tout ce qui n'est pas du vin. Table à part, donc jamais lue par le conseil,
la garde, le quiz, la carte, les casiers ni les bilans. Chaque fonction reçoit cellar_id et filtre dessus."""

import sqlite3

from app import garde

CHAMPS = ("nom", "genre", "quantite", "notes")


def tous(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """Par genre puis par nom ; ce qui n'a pas de genre vient en dernier."""
    rows = conn.execute("SELECT * FROM autre WHERE cellar_id = ? ORDER BY id", (cellar_id,))
    return sorted(
        map(dict, rows), key=lambda b: (not b["genre"], garde.normaliser(b["genre"]), garde.normaliser(b["nom"]))
    )


def un(conn: sqlite3.Connection, cellar_id: int, autre_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM autre WHERE id = ? AND cellar_id = ?", (autre_id, cellar_id)).fetchone()


def valider(ligne: dict) -> dict[str, str]:
    erreurs = {}
    if not ligne["nom"]:
        erreurs["nom"] = "Donne-lui un nom."
    if (ligne["quantite"] or 0) < 0:
        erreurs["quantite"] = "Entre un nombre positif, ou laisse vide."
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
