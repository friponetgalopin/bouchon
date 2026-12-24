"""La carte des vins : la composer, l'imprimer, la partager. /invite/<jeton> est la seule page ouverte sans code."""

import json
import sqlite3

import segno
from fastapi import APIRouter, Depends, Form, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import Response

from app import carte, db, garde
from app.acces import current_cellar
from app.web import render

router = APIRouter()


def _affichee(conn: sqlite3.Connection, cave: int, lignes: list[dict] | None = None) -> dict:
    """Ce que voient les invités, et rien d'autre."""
    r, jour = carte.reglages(conn, cave), garde.today()
    lignes = carte.lignes(conn, cave, jour) if lignes is None else lignes
    return {
        "titre": r["titre"] or carte.TITRE,
        "sous_titre": r["sous_titre"],
        "sections": carte.composer(lignes, bool(r["decrire"])),
        "jour": jour.isoformat(),
    }


def _choix(lignes: list[dict]) -> dict:
    return {
        "choix": carte.par_section(lignes),
        "sur": sum(w["sur"] for w in lignes),
        "gardes": sum(not w["sur"] for w in lignes),
        "a_la_main": any(w["choix"] for w in lignes),
        "max_mot": carte.MAX["mot"],
    }


def _partage(request: Request, conn: sqlite3.Connection, cave: int) -> dict:
    r = carte.reglages(conn, cave)
    if not r["jeton"]:
        return {"lien": None}
    lien = str(request.url_for("invites", jeton=r["jeton"]))
    qr = segno.make(lien, error="m").svg_inline(omitsize=True, border=2, svgclass="qr", lineclass=None)
    return {"lien": lien, "qr": qr, "titre": r["titre"] or carte.TITRE}


def _maj(response, message: str = ""):
    """L'aperçu se recharge ; un message quand rien d'autre à l'écran ne montre que c'est enregistré."""
    response.headers["HX-Trigger"] = json.dumps({"carte-maj": None} | ({"toast": message} if message else {}))
    return response


@router.get("/carte")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    lignes = carte.lignes(conn, cave, garde.today())
    contexte = _choix(lignes) | _partage(request, conn, cave)
    contexte |= {"reglages": carte.reglages(conn, cave), "max": carte.MAX, "defaut": carte.TITRE}
    contexte |= {"affichee": _affichee(conn, cave, lignes)}
    return render(request, "carte.html", onglet="conseil", **contexte)


@router.get("/partials/carte")
def apercu(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "partials/_carte.html", **_affichee(conn, cave))


@router.get("/carte/apercu")
def feuille(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "carte_feuille.html", hote=True, **_affichee(conn, cave))


@router.post("/carte/reglages")
def regler(
    titre: str = Form(""),
    sous_titre: str = Form(""),
    decrire: bool = Form(False),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    textes = {"titre": titre, "sous_titre": sous_titre}
    textes = {c: " ".join(t.split())[: carte.MAX[c]] for c, t in textes.items()}
    with db.transaction(conn):
        carte.regler(conn, cave, decrire=int(decrire), **textes)
    return _maj(Response(), "Carte enregistrée")


def _ligne(conn: sqlite3.Connection, cave: int, wine_id: int) -> tuple[dict, list[dict]]:
    lignes = carte.lignes(conn, cave, garde.today())
    w = next((w for w in lignes if w["id"] == wine_id), None)
    if not w:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    return w, lignes


def _ligne_maj(request: Request, conn: sqlite3.Connection, cave: int, wine_id: int):
    w, lignes = _ligne(conn, cave, wine_id)
    return _maj(render(request, "partials/_carte_ligne.html", w=w, hors_liste=True, **_choix(lignes)))


@router.post("/carte/vins/{wine_id:int}")
def choisir(
    request: Request,
    wine_id: int,
    sur: bool = Form(False),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    carte.choisir(conn, cave, _ligne(conn, cave, wine_id)[0], sur)
    return _ligne_maj(request, conn, cave, wine_id)


@router.post("/carte/vins/{wine_id:int}/mot")
def ecrire_mot(
    request: Request, wine_id: int, mot: str = Form(""), conn=Depends(db.get_db), cave: int = Depends(current_cellar)
):
    carte.ecrire_mot(conn, cave, _ligne(conn, cave, wine_id)[0], " ".join(mot.split())[: carte.MAX["mot"]])
    return _ligne_maj(request, conn, cave, wine_id)


@router.post("/carte/automatique")
def automatique(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    carte.tout_automatique(conn, cave)
    lignes = carte.lignes(conn, cave, garde.today())
    return _maj(render(request, "partials/_carte_choix.html", **_choix(lignes)), "Choix automatique rétabli")


@router.post("/carte/partage")
def partager(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    with db.transaction(conn):
        carte.partager(conn, cave)
    return render(request, "partials/_carte_partage.html", **_partage(request, conn, cave))


@router.delete("/carte/partage")
def arreter(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    carte.regler(conn, cave, jeton=None)
    return render(request, "partials/_carte_partage.html", arrete=True, **_partage(request, conn, cave))


@router.get("/invite/{jeton}")
def invites(request: Request, jeton: str, conn=Depends(db.get_db)):
    """Ouverte à qui a le lien, en lecture. La cave vient du jeton, jamais d'un cookie ni d'un paramètre."""
    cave = carte.cave_du_lien(conn, jeton)
    if cave is None:
        response = render(request, "carte_fermee.html", status_code=404)
    else:
        response = render(request, "carte_feuille.html", hote=False, **_affichee(conn, cave))
    response.headers.update({"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
    return response
