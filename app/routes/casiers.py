"""Le plan des casiers : voir, chercher, ranger, déplacer, boire à une place, dessiner un casier."""

import json
import sqlite3
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import Response

from app import casiers, db, garde, lecture, vins
from app.acces import current_cellar
from app.routes.cave import PAQUET, _retour, _vin
from app.web import render

router = APIRouter()


def _refus(e: ValueError) -> HTTPException:
    return HTTPException(409, str(e))  # app.js en fait un toast


def _tous(conn: sqlite3.Connection, cave: int) -> list[dict]:
    return casiers.situer(conn, cave, vins.tous(conn, cave, garde.today()))


# ——— le plan ———


def _plan(
    conn: sqlite3.Connection,
    cave: int,
    q: str = "",
    statut: str = "",
    vin: int | None = None,
    ranger: int | None = None,
    deplacer: int | None = None,
) -> dict:
    """Tout ce qu'affiche le plan. ranger et deplacer changent ce que fait un toucher sur une place."""
    tous = _tous(conn, cave)
    par_id = {w["id"]: w for w in tous}
    trouves = None
    if vin in par_id:
        trouves = [par_id[vin]]
    elif q.strip() or statut:
        trouves = vins.filtrer(tous, q=q, statuts=(statut,) if statut else ())
    consigne = None
    if ranger in par_id and par_id[ranger]["a_ranger"]:
        consigne = {"geste": "ranger", "w": par_id[ranger], "vals": {"vin": ranger}}
        trouves = [par_id[ranger]]
    elif deplacer is not None:
        for w in tous:
            for p in w["places"]:
                if p["id"] == deplacer:
                    consigne = {"geste": "deplacer", "w": w, "p": p, "vals": {"place": deplacer}}
    racks = casiers.tous(conn, cave)
    a_ranger = [w for w in tous if w["a_ranger"]]
    presents = {w["statut"] for w in tous if w["places"]}
    return {
        "plan": casiers.dessiner(racks, tous, None if trouves is None else {w["id"] for w in trouves}),
        "trouves": trouves,
        "consigne": consigne,
        "a_ranger": a_ranger,
        "nb_a_ranger": sum(w["a_ranger"] for w in a_ranger),
        "nb_rangees": sum(len(w["places"]) for w in tous),
        "statuts": [(s, c) for s, c in (*garde.STATUTS.items(), (garde.SANS_STATUT, "sans")) if s in presents],
        "q": q,
        "statut": statut,
        "vin": vin if trouves and vin in par_id else None,
    }


@router.get("/casiers")
def page(
    request: Request,
    q: str = "",
    statut: str = "",
    vin: int | None = None,
    ranger: int | None = None,
    deplacer: int | None = None,
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return render(request, "casiers.html", onglet="profil", **_plan(conn, cave, q, statut, vin, ranger, deplacer))


@router.get("/partials/casiers")
def partie(
    request: Request, q: str = "", statut: str = "", conn=Depends(db.get_db), cave: int = Depends(current_cellar)
):
    response = render(request, "partials/_casiers.html", **_plan(conn, cave, q, statut))
    filtres = {k: v for k, v in (("q", q), ("statut", statut)) if v}
    response.headers["HX-Replace-Url"] = "/casiers" + ("?" + urlencode(filtres) if filtres else "")
    return response


def _apres(request: Request, conn: sqlite3.Connection, cave: int, message: str, annuler: tuple, **mode):
    """Le plan à jour, ce qui vient de se passer, et de quoi revenir en arrière. annuler = (adresse, valeurs)."""
    ctx = _plan(conn, cave, **mode)
    response = render(request, "partials/_casiers.html", message=message, annuler=annuler, **ctx)
    suite = "?" + urlencode(mode) if ctx["consigne"] else ""
    response.headers["HX-Replace-Url"] = "/casiers" + suite
    response.headers["HX-Trigger"] = "fermer-fenetre"
    return response


# ——— une place ———


def _place(conn: sqlite3.Connection, cave: int, rack_id: int, rangee: int, colonne: int, q: str = "") -> dict:
    tous = _tous(conn, cave)
    try:
        rack = casiers.un(conn, cave, rack_id)
    except casiers.RangementRefuse as e:
        raise HTTPException(404, str(e)) from None
    if not (1 <= rangee <= rack["rangees"] and 1 <= colonne <= rack["colonnes"]):
        raise HTTPException(404, "Cette place n'existe plus.")
    case = (rack_id, rangee, colonne)
    ici = []
    for w in tous:
        ids = [p["id"] for p in w["places"] if (p["rack_id"], p["rangee"], p["colonne"]) == case]
        if ids:
            ici.append({"w": w, "ids": ids})
    candidats = [w for w in vins.filtrer(tous, q=q) if w["a_ranger"]]
    return {
        "rack": rack,
        "titre": casiers.nom_place(rack, rangee, colonne),
        "adresse": f"{rack_id}/{rangee}/{colonne}",
        "ici": ici,
        "libres": rack["par_place"] - sum(len(g["ids"]) for g in ici),
        "candidats": candidats[:PAQUET],
        "reste": len(candidats[PAQUET:]),
        "q": q,
    }


@router.get("/partials/casiers/{rack_id:int}/{rangee:int}/{colonne:int}")
def ouvrir_place(
    request: Request,
    rack_id: int,
    rangee: int,
    colonne: int,
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return render(request, "partials/_place_ouverte.html", **_place(conn, cave, rack_id, rangee, colonne))


@router.get("/partials/casiers/{rack_id:int}/{rangee:int}/{colonne:int}/vins")
def candidats(
    request: Request,
    rack_id: int,
    rangee: int,
    colonne: int,
    q: str = "",
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return render(request, "partials/_place_vins.html", **_place(conn, cave, rack_id, rangee, colonne, q))


@router.post("/casiers/{rack_id:int}/{rangee:int}/{colonne:int}/ranger")
def ranger(
    request: Request,
    rack_id: int,
    rangee: int,
    colonne: int,
    vin: int = Form(...),
    suite: bool = Form(False),
    retour: bool = Form(False),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    try:
        ids = casiers.ranger(conn, cave, vin, rack_id, rangee, colonne, suite)
        nom = casiers.nom_place(casiers.un(conn, cave, rack_id), rangee, colonne)
    except casiers.RangementRefuse as e:
        raise _refus(e) from None
    mode = {} if retour else {"ranger": vin}  # retour : on annule une sortie de casier, rien d'autre à ranger
    message = f"Rangée en {nom}" if len(ids) == 1 else f"{len(ids)} bouteilles rangées à partir de {nom}"
    return _apres(request, conn, cave, message, ("/casiers/retirer", {"place": ids, "vin": vin}), **mode)


@router.post("/casiers/{rack_id:int}/{rangee:int}/{colonne:int}/deplacer")
def deplacer(
    request: Request,
    rack_id: int,
    rangee: int,
    colonne: int,
    place: int = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    try:
        fait = casiers.deplacer(conn, cave, place, rack_id, rangee, colonne)
    except casiers.RangementRefuse as e:
        raise _refus(e) from None
    message = f"Échangée avec celle de {fait['nom']}" if fait["echange"] else f"Déplacée en {fait['nom']}"
    retour = "/casiers/{}/{}/{}/deplacer".format(*fait["avant"])
    return _apres(request, conn, cave, message, (retour, {"place": place}))


@router.post("/casiers/retirer")
def retirer(
    request: Request,
    place: list[int] = Form(...),
    vin: int | None = Form(None),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """vin : on annule un rangement, le plan reste prêt à ranger ce vin."""
    try:
        p = casiers.place(conn, cave, place[0])
    except casiers.RangementRefuse as e:
        raise _refus(e) from None
    casiers.retirer(conn, cave, place)
    if vin:
        return _apres(request, conn, cave, "C'est annulé", (), ranger=vin)
    retour = f"/casiers/{p['rack_id']}/{p['rangee']}/{p['colonne']}/ranger"
    return _apres(
        request, conn, cave, "Sortie du casier, toujours en cave", (retour, {"vin": p["wine_id"], "retour": 1})
    )


@router.post("/casiers/places/{slot_id:int}/boire")
def boire(request: Request, slot_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Boit la bouteille de cette place précise ; même confirmation que le bouchon."""
    try:
        wine_id = casiers.place(conn, cave, slot_id)["wine_id"]
        fait = vins.mouvement(conn, cave, wine_id, vins.SORTIE, 1, garde.today(), place=slot_id)
    except (casiers.RangementRefuse, vins.MouvementRefuse) as e:
        raise _refus(e) from None
    ctx = {"message": "Une bouteille bue", "annulable": fait, "bue": True, "choisie": True}
    ctx["quittee"] = casiers.quittee(conn, cave, fait)
    return _retour(request, _vin(conn, cave, wine_id), **ctx)


@router.post("/casiers/sorties/{movement_id:int}")
def corriger(
    request: Request,
    movement_id: int,
    place: int = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """La bouteille bue venait d'ailleurs. place=0 : elle n'était pas rangée."""
    try:
        wine_id = casiers.designer(conn, cave, movement_id, place or None)
    except casiers.RangementRefuse as e:
        raise _refus(e) from None
    ctx = {"annulable": movement_id, "bue": True, "quittee": casiers.quittee(conn, cave, movement_id)}
    return _retour(request, _vin(conn, cave, wine_id), message="Une bouteille bue, place corrigée", **ctx)


# ——— dessiner un casier ———


def _formulaire(request: Request, champs: dict, rack_id: int | None, erreurs: dict | None = None):
    apercu = _apercu(champs)
    return render(
        request, "partials/_casier_formulaire.html", c=champs, id=rack_id, erreurs=erreurs or {}, apercu=apercu
    )


def _apercu(champs: dict) -> dict | None:
    if any(not 1 <= (champs[c] or 0) <= maximum for c, maximum in casiers.LIMITES.items()):
        return None
    return casiers.dessiner([champs | {"id": 0}], [])[0]


async def saisie(request: Request) -> dict:
    form = await request.form()
    champs = {"nom": " ".join(str(form.get("nom", "")).split())}
    for champ in casiers.LIMITES:
        try:
            champs[champ] = lecture.lire_entier(str(form.get(champ, "")))
        except lecture.Illisible:
            champs[champ] = None
    return champs


@router.get("/partials/casiers/nouveau/{forme}")
def nouveau(request: Request, forme: str, cave: int = Depends(current_cellar)):
    if forme not in casiers.FORMES:
        raise HTTPException(404, "Choisis une forme de la liste.")
    return _formulaire(request, casiers.FORMES[forme], None)


@router.get("/partials/casiers/{rack_id:int}/modifier")
def formulaire(request: Request, rack_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        return _formulaire(request, dict(casiers.un(conn, cave, rack_id)), rack_id)
    except casiers.RangementRefuse as e:
        raise HTTPException(404, str(e)) from None


@router.post("/partials/casiers/apercu")
def apercu(request: Request, champs: dict = Depends(saisie), cave: int = Depends(current_cellar)):
    return render(request, "partials/_casier_apercu.html", apercu=_apercu(champs))


def _enregistre(message: str) -> Response:
    evenements = {"cave-maj": None, "fermer-fenetre": None, "toast": message}
    # Retarget : une réponse qui vise la feuille la rouvrirait (composant « fenetre » d'app.js).
    return Response(headers={"HX-Trigger": json.dumps(evenements), "HX-Reswap": "none", "HX-Retarget": "#plan"})


@router.post("/casiers")
def creer(
    request: Request, champs: dict = Depends(saisie), conn=Depends(db.get_db), cave: int = Depends(current_cellar)
):
    if erreurs := casiers.valider(conn, cave, champs):
        return _formulaire(request, champs, None, erreurs)
    try:
        casiers.creer(conn, cave, champs)
    except casiers.RangementRefuse as e:
        raise _refus(e) from None
    return _enregistre("Casier ajouté")


@router.post("/casiers/{rack_id:int}")
def modifier(
    request: Request,
    rack_id: int,
    champs: dict = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    if erreurs := casiers.valider(conn, cave, champs, sauf=rack_id):
        return _formulaire(request, champs, rack_id, erreurs)
    try:
        casiers.modifier(conn, cave, rack_id, champs)
    except casiers.RangementRefuse as e:
        return _formulaire(request, champs, rack_id, {"casier": str(e)})
    return _enregistre("Casier modifié")


@router.delete("/casiers/{rack_id:int}")
def supprimer(rack_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        nom = casiers.un(conn, cave, rack_id)["nom"]
    except casiers.RangementRefuse as e:
        raise HTTPException(404, str(e)) from None
    casiers.supprimer(conn, cave, rack_id)
    return _enregistre(f"{nom} supprimé")
