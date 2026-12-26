"""Tout ce qui est propre à une cave dans un classeur .xlsx, avec les en-têtes que l'import sait relire."""

import io
import sqlite3
from datetime import date
from string import ascii_uppercase

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from app import autres, carte, casiers, degustation, gouts, parties
from app.colonnes import AUTRES, COLONNES


def _valeur(champ: str, v):
    if v is None or v == "":
        return None
    if champ in ("prix_achat", "valeur"):
        return v / 100
    if champ in ("date", "date_achat"):
        return date.fromisoformat(v)
    if champ == "etoile":
        return "oui" if v else None
    if champ == "note":
        return degustation.NOTES[v]
    if champ == "reproches":
        return ", ".join(gouts.REPROCHES[cle][0] for cle in v.split(",") if cle in gouts.REPROCHES)
    return ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v


def _carnet(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """Tant que le vin est en cave, sa fiche actuelle passe avant la copie, comme sur la page Carnet."""
    cave = {w["id"]: w for w in conn.execute("SELECT * FROM wine WHERE cellar_id = ?", (cellar_id,))}
    notes = []
    for r in conn.execute("SELECT * FROM tasting WHERE cellar_id = ? ORDER BY id", (cellar_id,)):
        w = cave.get(r["wine_id"])
        actuelle = w and w["millesime"] == r["millesime"]
        notes.append(dict(r) | ({c: w[c] for c in degustation.COPIES} if actuelle else {}))
    return notes


def _casiers(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """Les casiers, puis chaque bouteille rangée. Les places déjà quittées (movement_id) n'y sont pas."""
    places = conn.execute(
        "SELECT nom, rangee, colonne, domaine, cuvee, millesime FROM slot JOIN rack ON rack.id = rack_id"
        " JOIN wine ON wine.id = wine_id WHERE slot.cellar_id = ? AND movement_id IS NULL ORDER BY slot.id",
        (cellar_id,),
    )
    return [dict(r) for r in casiers.tous(conn, cellar_id)] + [
        dict(p) | {"place": f"{ascii_uppercase[p['rangee'] - 1]}{p['colonne']}"} for p in places
    ]


def classeur(conn: sqlite3.Connection, cellar_id: int) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for titre, table, lignes in (
        ("Cave", "cave", conn.execute("SELECT * FROM wine WHERE cellar_id = ? ORDER BY id", (cellar_id,))),
        ("Journal", "journal", conn.execute("SELECT * FROM movement WHERE cellar_id = ? ORDER BY id", (cellar_id,))),
        ("Carnet", "carnet", _carnet(conn, cellar_id)),
        ("Casiers", "casiers", _casiers(conn, cellar_id)),
        ("Carte", "carte", carte.pour_export(conn, cellar_id)),
        ("Parties", "parties", parties.lignes(conn, cellar_id)),
        (AUTRES, "autres", autres.tous(conn, cellar_id)),
    ):
        ws = wb.create_sheet(titre)
        ws.append(list(COLONNES[table].values()))
        for ligne in map(dict, lignes):
            ws.append([_valeur(champ, ligne.get(champ)) for champ in COLONNES[table]])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # une note qui commence par « = » reste du texte, jamais une formule
                elif isinstance(cell.value, date):
                    cell.number_format = "DD/MM/YYYY"
        ws.freeze_panes = "A2"
        for colonne in ws.columns:
            ws.column_dimensions[colonne[0].column_letter].width = 18
    sortie = io.BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
