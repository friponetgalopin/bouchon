"""Bilan : l'année en bouteilles, la cave en chiffres, le journal. Lecture seule."""

import sqlite3
from itertools import groupby

from fastapi import APIRouter, Depends, Request

from app import bilan, db, garde, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
PAQUET = 100
MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def _entier(texte: str, maxi: int) -> int | None:
    return int(texte) if texte.isascii() and texte.isdigit() and len(texte) <= 6 and 1 <= int(texte) <= maxi else None


def _lire(conn: sqlite3.Connection, cave: int) -> tuple[list[dict], list[dict]]:
    tous = vins.tous(conn, cave, garde.today())
    return tous, bilan.mouvements(conn, cave, tous)


def _annee(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)) -> dict:
    choisie = _entier(request.query_params.get("annee", ""), 9999)
    return {"mois": MOIS, **bilan.annee(_lire(conn, cave)[1], choisie, garde.today())}


def _cave(conn=Depends(db.get_db), cave: int = Depends(current_cellar)) -> dict:
    nom = conn.execute("SELECT name FROM cellar WHERE id = ?", (cave,)).fetchone()["name"]
    return {"nom": nom, **bilan.cave(*_lire(conn, cave), garde.today())}


def _titre(m: dict) -> str:
    return f"{MOIS[int(m['date'][5:7]) - 1].capitalize()} {m['date'][:4]}" if m["date"] else "Sans date"


def _journal(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)) -> dict:
    p = request.query_params
    sens = p.get("sens", "")
    filtres = {
        "q": p.get("q", ""),
        "sens": sens if sens in (vins.ENTREE, vins.SORTIE) else "",
        "annee": _entier(p.get("annee", ""), 9999),
        "mois": _entier(p.get("mois", ""), 12),
    }
    journal = _lire(conn, cave)[1]
    choisis = bilan.filtrer(journal, **filtres)
    visibles = _entier(p.get("n", ""), 100_000) or PAQUET
    return {
        "vide": not journal,
        "filtres": filtres,
        "mois": MOIS,
        "annees": sorted({m["date"][:4] for m in journal if m["date"]}, reverse=True),
        "groupes": [(titre, list(lignes)) for titre, lignes in groupby(choisis[:visibles], key=_titre)],
        "reste": len(choisis[visibles:]),
        "suite": visibles + PAQUET,
        "bues": sum(m["nombre"] or 0 for m in choisis if m["mouvement"] == vins.SORTIE),
        "rentrees": sum(m["nombre"] or 0 for m in choisis if m["mouvement"] == vins.ENTREE),
    }


@router.get("/bilan")
def page_annee(request: Request, ctx: dict = Depends(_annee)):
    return render(request, "bilan.html", onglet="carnet", vue="annee", **ctx)


@router.get("/partials/bilan/annee")
def partie_annee(request: Request, ctx: dict = Depends(_annee)):
    return render(request, "partials/_bilan_annee.html", **ctx)


@router.get("/bilan/cave")
def page_cave(request: Request, ctx: dict = Depends(_cave)):
    return render(request, "bilan.html", onglet="cave", vue="cave", **ctx)


@router.get("/partials/bilan/cave")
def partie_cave(request: Request, ctx: dict = Depends(_cave)):
    return render(request, "partials/_bilan_cave.html", **ctx)


@router.get("/bilan/journal")
def page_journal(request: Request, ctx: dict = Depends(_journal)):
    return render(request, "bilan.html", onglet="carnet", vue="journal", **ctx)


@router.get("/partials/bilan/journal")
def partie_journal(request: Request, ctx: dict = Depends(_journal)):
    response = render(request, "partials/_bilan_journal.html", **ctx)
    response.headers["HX-Replace-Url"] = "/bilan/journal?" + request.url.query  # recharger garde les filtres
    return response
