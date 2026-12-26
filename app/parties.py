"""Les parties à l'aveugle dans le fichier d'export : une cellule de texte par partie, vérifiée avant d'être reprise."""

import json
import sqlite3
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import aveugle, garde

Texte = Annotated[str, Field(max_length=1000)]


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Question(_Strict):
    theme: Literal[*aveugle.THEMES]
    choix: list[Texte | int] = Field(min_length=2, max_length=aveugle.MAUVAIS_CHOIX + 1)
    juste: int = Field(ge=0)

    @model_validator(mode="after")
    def _juste_existe(self):
        if self.juste >= len(self.choix):
            raise ValueError("bonne réponse absente des choix")
        return self


class Manche(_Strict):
    wine_id: int
    domaine: Texte
    cuvee: Texte
    appellation: Texte
    millesime: int | None
    region: Texte
    type: Literal["rouge", "blanc", "rosé", "bulles", "doux"]
    gout: Texte
    cepages: list[Texte] = Field(max_length=30)
    questions: list[Question] = Field(min_length=1, max_length=len(aveugle.THEMES))


class Partie(_Strict):
    mode: Literal[aveugle.SEUL, aveugle.TABLE]
    joueurs: list[Annotated[str, Field(max_length=20)]] = Field(min_length=1, max_length=aveugle.JOUEURS_MAX)
    manches: list[Manche] = Field(min_length=1, max_length=aveugle.BOUTEILLES)
    reponses: list[list[Annotated[int, Field(ge=0)]]]

    @model_validator(mode="after")
    def _reponses_possibles(self):
        choix = [len(q.choix) for m in self.manches for q in m.questions]
        if len(self.reponses) != len(self.joueurs):
            raise ValueError("il manque les réponses d'un joueur")
        if any(len(r) > len(choix) or any(x >= n for x, n in zip(r, choix, strict=False)) for r in self.reponses):
            raise ValueError("réponse hors des choix")
        return self


def lire(texte: str) -> dict:
    """ValueError si une page du jeu ne saurait pas afficher cette partie."""
    return Partie.model_validate_json(texte).model_dump()


def lignes(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """Pour l'export. Une partie en cours ne dévoile pas ses bouteilles dans les colonnes lisibles."""
    resultat = []
    for r in conn.execute("SELECT * FROM partie WHERE cellar_id = ? ORDER BY id", (cellar_id,)):
        p = dict(r) | json.loads(r["donnees"])
        a_table, total = p["mode"] == aveugle.TABLE, len(aveugle.questions(p))
        scores = [f"{x['nom']} {x['points']}".strip() for x in aveugle.classement(p)] if r["finie"] else []
        resultat.append(
            {
                "date": p["date"],
                "mode": "À table" if a_table else "Seul",
                "joueurs": ", ".join(p["joueurs"]),
                "bouteilles": ", ".join(garde.libelle(m["domaine"], m["cuvee"]) for m in p["manches"])
                if r["finie"]
                else "",
                "score": f"{', '.join(scores)} sur {total}" if scores else "En cours",
                "detail": json.dumps({"mode": p["mode"]} | json.loads(r["donnees"]), ensure_ascii=False),
            }
        )
    return resultat


def remplacer(conn: sqlite3.Connection, cellar_id: int, lignes_: list[dict]) -> None:
    aveugle.effacer(conn, cellar_id)
    for ligne in lignes_:
        p = ligne["detail"]
        donnees = json.dumps({c: p[c] for c in ("joueurs", "manches", "reponses")}, ensure_ascii=False)
        conn.execute(
            "INSERT INTO partie(cellar_id, mode, date, finie, donnees) VALUES (?, ?, ?, ?, ?)",
            (cellar_id, p["mode"], ligne["date"], int(aveugle.tour(p) is None), donnees),
        )


def relier(conn: sqlite3.Connection, cellar_id: int) -> None:
    """Après un import, les vins ont changé de numéro : chaque bouteille jouée retrouve le sien, ou aucun (0)."""
    cave = conn.execute("SELECT * FROM wine WHERE cellar_id = ? ORDER BY id DESC", (cellar_id,))
    par_cle = {aveugle.cle(w): w["id"] for w in cave}
    for r in conn.execute("SELECT id, donnees FROM partie WHERE cellar_id = ?", (cellar_id,)).fetchall():
        donnees = json.loads(r["donnees"])
        for m in donnees["manches"]:
            m["wine_id"] = par_cle.get(aveugle.cle(m), 0)
        conn.execute("UPDATE partie SET donnees = ? WHERE id = ?", (json.dumps(donnees, ensure_ascii=False), r["id"]))
