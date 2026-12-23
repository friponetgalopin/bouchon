"""La cave et l'historique dans un classeur .xlsx, avec les en-têtes que l'import sait relire."""

import io
import sqlite3
from datetime import date

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from app.lecture import COLONNES


def _valeur(champ: str, v):
    if v is None or v == "":
        return None
    if champ in ("prix_achat", "valeur"):
        return v / 100
    if champ in ("date", "date_achat"):
        return date.fromisoformat(v)
    if champ == "etoile":
        return "oui" if v else None
    return ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v


def classeur(conn: sqlite3.Connection, cellar_id: int) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for titre, table, sql in (
        ("Cave", "cave", "SELECT * FROM wine WHERE cellar_id = ? ORDER BY id"),
        ("Journal", "journal", "SELECT * FROM movement WHERE cellar_id = ? ORDER BY id"),
    ):
        ws = wb.create_sheet(titre)
        ws.append(list(COLONNES[table].values()))
        for row in conn.execute(sql, (cellar_id,)):
            ws.append([_valeur(champ, row[champ]) for champ in COLONNES[table]])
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
