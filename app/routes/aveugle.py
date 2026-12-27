"""À l'aveugle : deviner ses propres bouteilles, seul ou à table."""

import json
import random
import sqlite3

from fastapi import APIRouter, Depends, Form, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse, Response

from app import aveugle, db, garde, vins
from app.acces import current_cellar
from app.web import is_htmx, render

router = APIRouter()
hasard = random.Random()


def _accueil(request: Request, conn: sqlite3.Connection, cave: int, erreur: str = ""):
    jouables = len(aveugle.fiches(vins.tous(conn, cave, garde.today())))
    seul, table = (aveugle.parties(conn, cave, mode) for mode in (aveugle.SEUL, aveugle.TABLE))
    en_cours = {m: aveugle.parties(conn, cave, m, finies=False) for m in (aveugle.SEUL, aveugle.TABLE)}
    return render(
        request,
        "aveugle.html",
        status_code=400 if erreur else 200,
        onglet="cave",
        erreur=erreur,
        jouables=jouables,
        minimum=aveugle.MINIMUM,
        themes=aveugle.par_theme(seul),
        dernieres=[(p, aveugle.points(p), len(aveugle.questions(p))) for p in seul[:5]],
        tables=[(p, aveugle.classement(p), len(aveugle.questions(p))) for p in table[:5]],
        en_cours=en_cours,
    )


@router.get("/aveugle")
def accueil(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _accueil(request, conn, cave)


@router.post("/aveugle")
def seul(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    jour = garde.today()
    try:
        partie_id = aveugle.jouer_seul(conn, cave, vins.tous(conn, cave, jour), jour, hasard)
    except aveugle.PartieImpossible as e:
        return _accueil(request, conn, cave, str(e))
    return RedirectResponse(f"/aveugle/{partie_id}", status_code=303)


def _table(request: Request, conn: sqlite3.Connection, cave: int, **ctx):
    choix = aveugle.fiches(vins.tous(conn, cave, garde.today()))
    response = render(
        request,
        "aveugle_table.html",
        status_code=400 if ctx.get("erreur") else 200,
        onglet="cave",
        fiches=choix,
        **ctx,
    )
    response.headers["Cache-Control"] = "no-store"  # « Précédent » ne doit pas montrer la bouteille choisie
    return response


@router.get("/aveugle/table")
def table(request: Request, vin: int | None = None, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _table(request, conn, cave, choisi=vin)


@router.post("/aveugle/table")
def cacher(
    request: Request,
    vin: str = Form(""),
    joueurs: str = Form(""),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    jour = garde.today()
    wine_id = int(vin) if vin.isascii() and vin.isdigit() else 0
    try:
        partie_id = aveugle.jouer_a_table(conn, cave, vins.tous(conn, cave, jour), jour, wine_id, joueurs, hasard)
    except aveugle.PartieImpossible as e:
        return _table(request, conn, cave, erreur=str(e), choisi=wine_id, joueurs=joueurs)
    return RedirectResponse(f"/aveugle/{partie_id}", status_code=303)


@router.post("/aveugle/effacer")
def effacer(conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    aveugle.effacer(conn, cave)
    evenement = json.dumps({"toast-suivant": "Parties effacées"})
    return Response(headers={"HX-Redirect": "/aveugle", "HX-Trigger": evenement})


def _partie(conn: sqlite3.Connection, cave: int, partie_id: int) -> dict:
    p = aveugle.une(conn, cave, partie_id)
    if not p:
        raise HTTPException(404, "Cette partie n'existe plus.")
    return p


def _question(p: dict, joueur: int, rang: int, corrige: bool) -> dict:
    questions = aveugle.questions(p)
    m, q = questions[rang]
    debut = next(i for i, (autre, _) in enumerate(questions) if autre is m)
    posees = [x["theme"] for x in m["questions"]]
    # Seul, l'étiquette se remplit au fil des réponses ; un indice sans question est donné d'entrée.
    connus = set(posees[: rang - debut + corrige]) | ({"cepage", "region"} - set(posees))
    derniere = corrige and rang - debut + 1 == len(posees)
    return {
        "ecran": "question",
        "m": m,
        "q": q,
        "titre": aveugle.THEMES[q["theme"]][1],
        "rang": rang,
        "joueur": joueur,
        "corrige": corrige,
        "choisi": p["reponses"][joueur][rang] if corrige else None,
        "connus": set(aveugle.THEMES) if derniere else connus,
        "numero": p["manches"].index(m) + 1,
        "suite": "Voir le score" if rang + 1 == len(questions) else "Bouteille suivante" if derniere else "Continuer",
    }


def _ecran(conn: sqlite3.Connection, cave: int, p: dict, pret: int | None = None, devoiler: bool = False) -> dict:
    """Ce qu'il faut montrer maintenant, d'après l'état enregistré : recharger la page ne fait rien perdre."""
    total = len(aveugle.questions(p))
    tour = aveugle.tour(p)
    ctx = {"p": p, "total": total, "a_table": p["mode"] == aveugle.TABLE}
    if tour:
        joueur, rang = tour
        if ctx["a_table"] and rang == 0 and pret != joueur:
            return ctx | {"ecran": "passage", "joueur": joueur, "nom": p["joueurs"][joueur]}
        return ctx | _question(p, joueur, rang, corrige=False)
    if ctx["a_table"] and not devoiler:
        return ctx | {"ecran": "devoiler"}
    bilan = aveugle.corriger(p)
    ctx |= {"themes": aveugle.THEMES, "encore": {b["vin"]["wine_id"] for b in bilan} & _ids(conn, cave)}
    if ctx["a_table"]:
        return ctx | {"ecran": "revele", "m": p["manches"][0], "classement": aveugle.classement(p)}
    rates = [(faits - justes, titre) for titre, justes, faits in aveugle.par_theme([p])]
    pire = max(rates, key=lambda x: x[0])
    return ctx | {"ecran": "bilan", "bilan": bilan, "points": aveugle.points(p), "pire": pire[1] if pire[0] else ""}


def _ids(conn: sqlite3.Connection, cave: int) -> set[int]:
    return {r["id"] for r in conn.execute("SELECT id FROM wine WHERE cellar_id = ?", (cave,))}


@router.get("/aveugle/{partie_id:int}")
def page(
    request: Request,
    partie_id: int,
    pret: int | None = None,
    devoiler: bool = False,
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    ctx = _ecran(conn, cave, _partie(conn, cave, partie_id), pret, devoiler)
    return render(request, "aveugle_partie.html", onglet="cave", **ctx)


@router.get("/partials/aveugle/{partie_id:int}")
def suite(request: Request, partie_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "partials/_aveugle.html", **_ecran(conn, cave, _partie(conn, cave, partie_id)))


def _apres(request: Request, ctx: dict):
    if is_htmx(request):
        return render(request, "partials/_aveugle.html", **ctx)
    return render(request, "aveugle_partie.html", onglet="cave", **ctx)


@router.post("/aveugle/{partie_id:int}/reponse")
def repondre(
    request: Request,
    partie_id: int,
    joueur: int = Form(...),
    rang: int = Form(...),
    choix: int = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    with db.transaction(conn):
        p = _partie(conn, cave, partie_id)
        compte = aveugle.repondre(conn, p, joueur, rang, choix)
    if compte and p["mode"] == aveugle.SEUL:
        ctx = {"p": p, "total": len(aveugle.questions(p)), "a_table": False}
        return _apres(request, ctx | _question(p, joueur, rang, corrige=True))
    return _apres(request, _ecran(conn, cave, p))


@router.post("/aveugle/{partie_id:int}/revenir")
def revenir(
    request: Request,
    partie_id: int,
    joueur: int = Form(...),
    rang: int = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    with db.transaction(conn):
        p = _partie(conn, cave, partie_id)
        aveugle.revenir(conn, p, joueur, rang)
    return _apres(request, _ecran(conn, cave, p, pret=joueur))
