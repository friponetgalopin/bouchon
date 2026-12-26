"""Sans réseau : la copie de la cave gardée par le téléphone, et l'envoi des gestes faits en attendant."""

import hashlib
import json
import sqlite3
from datetime import date
from functools import partial

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app import casiers, db, garde, vins
from app.acces import current_cellar
from app.routes.cave import GESTES, lire_saisie
from app.web import render

router = APIRouter()
# Ce que le téléphone garde. Ni prix ni valeur : inutiles devant les casiers, autant ne pas les laisser traîner.
GARDES = ("id", "domaine", "cuvee", "appellation", "region", "couleur", "millesime", "quantite", "etoile")
GARDES += ("statut", "classe", "phrase", "notes", "a_ranger")


def _copie(titre: str, w: dict) -> dict:
    profil = w["profil"] or {}
    places = [{c: p[c] for c in ("id", "nom", "place")} for p in w["places"]]
    ajouts = {c: profil.get(c, "") for c in ("gout", "avec", "servir")}
    return {c: w[c] for c in GARDES} | {"groupe": titre, "places": places} | ajouts


def copie(conn: sqlite3.Connection, cave: int, tous: list[dict]) -> list[dict]:
    casiers.situer(conn, cave, tous)
    return [_copie(titre, w) for titre, groupe in vins.par_urgence(tous) for w in groupe]


@router.get("/hors-ligne")
def page(request: Request):
    return render(request, "hors_ligne.html")


@router.get("/api/hors-ligne")
def cave_a_garder(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    gardes = copie(conn, cave, vins.tous(conn, cave, garde.today()))
    corps = json.dumps({"cave": cave, "vins": gardes}, ensure_ascii=False)
    etag = f'"{hashlib.md5(corps.encode()).hexdigest()}"'
    # Caddy peut affaiblir l'empreinte en compressant (W/"…") : on compare sans ce préfixe.
    if request.headers.get("if-none-match", "").removeprefix("W/") == etag:
        return Response(status_code=304, headers={"ETag": etag})
    return Response(corps, media_type="application/json", headers={"ETag": etag})


class Geste(BaseModel):
    cave: int
    cle: str = Field(min_length=8, max_length=64)
    geste: str  # boire | ajouter | nouveau
    annule: bool = False
    vin: int | None = None
    place: int | None = None  # la place choisie dans un casier ; vide : la règle de casiers.ajuster
    jour: str = ""
    commentaire: str = Field("", max_length=500)
    champs: dict[str, str] = {}


def _jour(texte: str) -> date:
    """Le jour du geste, pas celui de l'envoi ; jamais dans le futur, même si l'horloge du téléphone avance."""
    try:
        return min(date.fromisoformat(texte), garde.today())
    except ValueError:
        return garde.today()


def _nouveau(conn: sqlite3.Connection, cave: int, g: Geste) -> int:
    """Un vin rentré sans réseau. S'il est déjà en cave, ses bouteilles s'ajoutent à la ligne existante."""
    ligne, erreurs = lire_saisie(g.champs)
    if erreurs:
        raise vins.MouvementRefuse(" ".join(erreurs.values()))
    cle_vin = garde.cle_vin(ligne["domaine"], ligne["cuvee"], ligne["millesime"])
    with db.transaction(conn):
        if recu := vins.geste_recu(conn, cave, g.cle):
            return recu["wine_id"]
        rows = conn.execute("SELECT id, domaine, cuvee, millesime FROM wine WHERE cellar_id = ?", (cave,))
        memes = [r["id"] for r in rows if garde.cle_vin(r["domaine"], r["cuvee"], r["millesime"]) == cle_vin]
        if not memes:
            wine_id = vins.ajouter(conn, cave, ligne)
            vins.noter_geste(conn, cave, g.cle, wine_id=wine_id)
            return wine_id
    if ligne["quantite"]:
        vins.mouvement(conn, cave, memes[0], vins.ENTREE, ligne["quantite"], _jour(g.jour), g.commentaire, cle=g.cle)
    return memes[0]


def _bouger(conn: sqlite3.Connection, cave: int, g: Geste) -> bool:
    """Vrai si la place choisie s'est vidée entre-temps : la bouteille est bue quand même, la place reste à vérifier."""
    mouvement = partial(vins.mouvement, conn, cave, g.vin, GESTES[g.geste], 1, _jour(g.jour), g.commentaire, cle=g.cle)
    try:
        mouvement(place=g.place if g.geste == "boire" else None)
    except casiers.RangementRefuse:
        mouvement()
        return True
    return False


def _annuler(conn: sqlite3.Connection, cave: int, cle: str) -> int | None:
    """Défait un geste dont le téléphone ignore s'il est arrivé. Jamais reçu : sa clé est brûlée, il ne passera plus."""
    with db.transaction(conn):
        recu = vins.geste_recu(conn, cave, cle)
        if not recu:
            vins.noter_geste(conn, cave, cle)
            return None
    if recu["wine_id"]:
        vins.supprimer(conn, cave, recu["wine_id"])
        return recu["wine_id"]
    # Déjà annulé si la ligne de journal n'existe plus : la première annulation avait abouti.
    if conn.execute("SELECT 1 FROM movement WHERE id = ? AND cellar_id = ?", (recu["movement_id"], cave)).fetchone():
        return vins.annuler(conn, cave, recu["movement_id"])
    return None


@router.post("/api/gestes")
def recevoir(g: Geste, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Un geste à la fois, dans l'ordre. 409 : refusé, et le téléphone le montre au lieu de l'oublier."""
    if g.cave != cave:  # noté pendant qu'une autre cave était ouverte sur ce téléphone : il attend son retour
        return JSONResponse({"detail": "Ce mouvement concerne une autre cave.", "autre": True}, status_code=409)
    place_perdue = False
    try:
        if g.annule:
            wine_id = _annuler(conn, cave, g.cle)
        elif g.geste == "nouveau":
            wine_id = _nouveau(conn, cave, g)
        elif g.geste in GESTES and g.vin:
            wine_id = g.vin
            place_perdue = _bouger(conn, cave, g)
        else:
            raise vins.MouvementRefuse("Choisis Boire ou Ajouter.")
    except vins.MouvementRefuse as e:
        return JSONResponse({"detail": str(e)}, status_code=409)
    row = vins.un(conn, cave, wine_id) if wine_id else None
    vin = copie(conn, cave, [vins.enrichir(row, garde.today())])[0] if row else None
    return {"id": wine_id, "vin": vin, "place_perdue": place_perdue}
