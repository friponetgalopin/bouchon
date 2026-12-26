"""Le rayon « Autres bouteilles » : une liste, un formulaire libre, plus ou moins une bouteille."""

import json
import sqlite3

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import Response

from app import autres, db, lecture
from app.acces import current_cellar
from app.web import render

router = APIRouter()
ECARTS = {"plus": 1, "moins": -1}


def _une(conn: sqlite3.Connection, cave: int, autre_id: int) -> sqlite3.Row:
    if not (b := autres.un(conn, cave, autre_id)):
        raise HTTPException(404, "Cette bouteille n'est plus dans ton rayon.")
    return b


def _fait(message: str) -> Response:
    """Ferme la fenêtre, relit la liste et dit ce qui vient de se passer."""
    evenements = {"autres-maj": None, "fermer-fenetre": None, "toast": message}
    return Response(headers={"HX-Trigger": json.dumps(evenements), "HX-Reswap": "none"})


async def saisie(request: Request) -> tuple[dict, dict]:
    """Dépendance : (la ligne, les erreurs par champ)."""
    form = await request.form()
    ligne, erreurs = {}, {}
    for champ in autres.CHAMPS:
        brut = str(form.get(champ, ""))
        try:
            ligne[champ] = lecture.lire_champ(champ, brut)
        except lecture.Illisible:
            ligne[champ] = None
            erreurs[champ] = f"« {brut[:20]} » n'est pas lisible. Écris par exemple 2."
    erreurs = autres.valider(ligne) | erreurs
    ligne["quantite"] = ligne["quantite"] or 0
    return ligne, erreurs


@router.get("/autres")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "autres.html", onglet="cave", groupes=autres.par_genre(autres.tous(conn, cave)))


@router.get("/partials/autres")
def liste(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "partials/_autres.html", groupes=autres.par_genre(autres.tous(conn, cave)))


@router.get("/partials/autres/nouvelle")
def formulaire_ajout(request: Request, cave: int = Depends(current_cellar)):
    return render(request, "partials/_autre_formulaire.html", b=None, genres=autres.GENRES)


@router.get("/partials/autres/{autre_id:int}")
def formulaire_modif(request: Request, autre_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    b = _une(conn, cave, autre_id)
    return render(request, "partials/_autre_formulaire.html", b=b, genres=autres.GENRES)


@router.post("/autres")
def ajouter(request: Request, s: tuple = Depends(saisie), conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    ligne, erreurs = s
    if erreurs:
        return render(request, "partials/_autre_verdict.html", erreurs=erreurs)
    autres.ajouter(conn, cave, ligne)
    return _fait("Bouteille ajoutée")


@router.post("/autres/{autre_id:int}")
def modifier(
    request: Request,
    autre_id: int,
    s: tuple = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    _une(conn, cave, autre_id)
    ligne, erreurs = s
    if erreurs:
        return render(request, "partials/_autre_verdict.html", erreurs=erreurs)
    autres.modifier(conn, cave, autre_id, ligne)
    return _fait("Bouteille modifiée")


@router.post("/autres/{autre_id:int}/{sens}")
def compter(request: Request, autre_id: int, sens: str, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    _une(conn, cave, autre_id)
    if sens not in ECARTS:
        raise HTTPException(404, "Choisis d'ajouter ou d'enlever une bouteille.")
    autres.compter(conn, cave, autre_id, ECARTS[sens])
    return liste(request, conn, cave)


@router.delete("/autres/{autre_id:int}")
def supprimer(autre_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    _une(conn, cave, autre_id)
    autres.supprimer(conn, cave, autre_id)
    return _fait("Bouteille supprimée")
