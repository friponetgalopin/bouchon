"""Page Cave : liste filtrée, fiche d'un vin, ajout, modification, ±1 bouteille."""

import json
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse, Response

from app import db, garde, lecture, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
PAQUET = 30
EXEMPLE = Path(__file__).resolve().parent.parent / "exemple.csv"


def _annee(texte: str) -> int | None:
    return int(texte) if texte.isascii() and texte.isdigit() and len(texte) <= 4 else None


def _contexte(request: Request, conn: sqlite3.Connection, cave: int) -> dict:
    """Tout ce qu'affichent la liste et les filtres, d'après les paramètres de l'URL."""
    p = request.query_params
    filtres = {
        "q": p.get("q", ""),
        "regions": p.getlist("region"),
        "statuts": p.getlist("statut"),
        "appellations": p.getlist("appellation"),
        "domaines": p.getlist("domaine"),
        "de": _annee(p.get("de", "")),
        "a": _annee(p.get("a", "")),
        # Une case décochée n'est pas envoyée : « f » distingue « décochée » de « première visite ».
        "masquer": "masquer" in p or "f" not in p,
    }
    tous = vins.tous(conn, cave, garde.today())
    choisis = vins.filtrer(tous, **filtres)
    epuises = 0 if choisis else len(vins.filtrer(tous, **filtres | {"masquer": False}))
    sans_masque = [(k, v) for k, v in p.multi_items() if k not in ("f", "masquer", "n")]
    presents = {w["statut"] for w in tous}
    groupes = ("regions", "statuts", "appellations", "domaines")
    return {
        "tous": tous,
        "vins": choisis,
        "epuises": epuises,
        "voir_epuises": "/?" + urlencode([("f", "1"), *sans_masque]),
        "nombre": max(PAQUET, int(p["n"]) if p.get("n", "").isascii() and p.get("n", "").isdigit() else 0),
        "paquet": PAQUET,
        "vue": "tableau" if p.get("vue") == "tableau" else "fiches",
        "bouteilles": sum(w["quantite"] for w in choisis),
        "total": sum(w["total"] for w in choisis),
        "filtres": filtres,
        "actifs": sum(len(filtres[g]) for g in groupes)
        + (filtres["de"] is not None)
        + (filtres["a"] is not None)
        + (not filtres["masquer"]),
        "choix": [
            ("Statut", "statut", [s for s in (*garde.STATUTS, garde.SANS_STATUT) if s in presents], filtres["statuts"]),
            ("Région", "region", vins.valeurs(tous, "region"), filtres["regions"]),
            ("Appellation", "appellation", vins.valeurs(tous, "appellation"), filtres["appellations"]),
            ("Domaine", "domaine", vins.valeurs(tous, "domaine"), filtres["domaines"]),
        ],
    }


@router.get("/")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    ctx = _contexte(request, conn, cave)
    if not ctx["tous"]:
        code = conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]
        return render(request, "accueil.html", onglet="cave", code=code)
    return render(request, "cave.html", onglet="cave", **ctx)


@router.get("/partials/vins")
def liste(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    response = render(request, "partials/_vins.html", partiel=True, **_contexte(request, conn, cave))
    response.headers["HX-Replace-Url"] = "/?" + request.url.query  # recharger la page garde les filtres
    return response


@router.get("/partials/filtres")
def filtres(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "partials/_filtres.html", **_contexte(request, conn, cave))


# ——— bouteille : boire ou ranger depuis n'importe quelle page ———


def _bouteille(request: Request, conn: sqlite3.Connection, cave: int, gabarit: str, sens: str, q: str):
    boire = sens != "entree"
    tous = vins.tous(conn, cave, garde.today())
    urgents = vins.prioritaires(tous) if boire and not q.strip() else []
    trouves = urgents or vins.filtrer(tous, q=q, masquer=boire)
    titre = "À ouvrir en priorité" if urgents else "En cave" if boire else "Tes vins"
    ctx = {"boire": boire, "q": q, "titre": titre, "vins": trouves[:PAQUET], "reste": len(trouves[PAQUET:])}
    return render(request, gabarit, **ctx)


@router.get("/partials/bouteille")
def bouteille(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _bouteille(request, conn, cave, "partials/_bouteille.html", "sortie", "")


@router.get("/partials/bouteille/vins")
def bouteille_vins(
    request: Request, sens: str = "sortie", q: str = "", conn=Depends(db.get_db), cave: int = Depends(current_cellar)
):
    return _bouteille(request, conn, cave, "partials/_bouteille_vins.html", sens, q)


# ——— fiche ———


def _fiche(request: Request, conn: sqlite3.Connection, cave: int, wine_id: int, maj: bool = False, **ctx):
    row = vins.un(conn, cave, wine_id)
    if not row:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    response = render(request, "partials/_fiche.html", w=vins.enrichir(row, garde.today()), **ctx)
    if maj:
        response.headers["HX-Trigger"] = "cave-maj"
    return response


@router.get("/partials/vin")
def fiche_choisie(request: Request, vin: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _fiche(request, conn, cave, vin)


@router.get("/partials/vins/{wine_id:int}")
def fiche(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _fiche(request, conn, cave, wine_id)


@router.post("/vins/{wine_id:int}/{sens}")
def bouger(
    request: Request,
    wine_id: int,
    sens: str,
    commentaire: str = Form(""),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """− 1 ou + 1 bouteille, avec sa ligne de journal."""
    mouvement = {"sortie": vins.SORTIE, "entree": vins.ENTREE}.get(sens)
    if not mouvement or not vins.un(conn, cave, wine_id):
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    try:
        fait = vins.mouvement(conn, cave, wine_id, mouvement, 1, garde.today(), commentaire)
    except vins.MouvementRefuse as e:
        return _fiche(request, conn, cave, wine_id, maj=True, erreur=str(e), commentaire=commentaire)
    message = f"{mouvement.capitalize()} enregistrée dans le journal."
    return _fiche(request, conn, cave, wine_id, maj=True, message=message, annulable=fait)


@router.post("/mouvements/{movement_id:int}/annuler")
def annuler(request: Request, movement_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        wine_id = vins.annuler(conn, cave, movement_id)
    except vins.MouvementRefuse as e:
        raise HTTPException(409, str(e)) from None
    return _fiche(request, conn, cave, wine_id, maj=True, message="Mouvement annulé, stock rétabli.")


@router.delete("/vins/{wine_id:int}")
def supprimer(wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    if not vins.un(conn, cave, wine_id):
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    vins.supprimer(conn, cave, wine_id)
    if not conn.execute("SELECT 1 FROM wine WHERE cellar_id = ?", (cave,)).fetchone():
        return Response(headers={"HX-Redirect": "/"})
    evenements = {"cave-maj": None, "fermer-fenetre": None, "toast": "Vin supprimé"}
    return Response(headers={"HX-Trigger": json.dumps(evenements)})


# ——— formulaire ———


def _formulaire(request: Request, conn: sqlite3.Connection, cave: int, w):
    tous = vins.tous(conn, cave, garde.today())
    listes = {
        "domaine": vins.valeurs(tous, "domaine"),
        "appellation": vins.valeurs(tous, "appellation"),
        "region": vins.valeurs(tous, "region", vins.REGIONS),
    }
    return render(request, "partials/_formulaire.html", w=w, listes=listes)


@router.get("/partials/vins/nouveau")
def formulaire_ajout(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _formulaire(request, conn, cave, None)


@router.get("/partials/vins/{wine_id:int}/modifier")
def formulaire_modif(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    row = vins.un(conn, cave, wine_id)
    if not row:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    return _formulaire(request, conn, cave, row)


EXEMPLES = {"date_achat": "31/12/2024", "prix_achat": "12,50", "valeur": "12,50", "quantite": "6"}


async def saisie(request: Request) -> dict:
    """Dépendance : les champs du formulaire, lus et validés."""
    form = await request.form()
    ligne, erreurs = {}, {}
    for champ in vins.CHAMPS:
        brut = str(form.get(champ, ""))
        try:
            ligne[champ] = lecture.lire_champ(champ, brut)
        except lecture.Illisible:
            ligne[champ] = None
            erreurs[champ] = f"« {brut[:20]} » n'est pas lisible. Écris par exemple {EXEMPLES.get(champ, '2019')}."
    erreurs = vins.valider(ligne, garde.today()) | erreurs
    ligne["quantite"] = ligne["quantite"] or 0
    return {"ligne": ligne, "erreurs": erreurs, "force": "force" in form}


def _verdict(request: Request, conn: sqlite3.Connection, cave: int, s: dict, wine_id: int | None, envoi: bool):
    """Messages sous les champs, statut calculé et avertissement de doublon."""
    ligne = s["ligne"]
    statut = None
    if ligne["garde_fin"] and not {"garde_debut", "garde_fin"} & set(s["erreurs"]):
        statut = garde.statut(ligne["garde_debut"], ligne["garde_fin"], garde.today().year)
    return render(
        request,
        "partials/_verdict.html",
        erreurs=s["erreurs"],
        statut=statut,
        classe=garde.STATUTS.get(statut, "sans"),
        doublon=bool(ligne["domaine"]) and vins.doublon(conn, cave, ligne, sauf=wine_id),
        force=s["force"],
        envoi=envoi,
    )


@router.post("/partials/vins/verifier")
def verifier(
    request: Request,
    id: int | None = None,
    s: dict = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return _verdict(request, conn, cave, s, id, envoi=False)


def _refus(conn: sqlite3.Connection, cave: int, s: dict, wine_id: int | None) -> bool:
    return bool(s["erreurs"]) or (not s["force"] and vins.doublon(conn, cave, s["ligne"], sauf=wine_id))


@router.post("/vins")
def ajouter(request: Request, s: dict = Depends(saisie), conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    if _refus(conn, cave, s, None):
        return _verdict(request, conn, cave, s, None, envoi=True)
    premier = not conn.execute("SELECT 1 FROM wine WHERE cellar_id = ?", (cave,)).fetchone()
    wine_id = vins.ajouter(conn, cave, s["ligne"])
    if premier:  # l'écran d'accueil laisse la place à la liste
        return Response(headers={"HX-Redirect": "/"})
    response = _fiche(request, conn, cave, wine_id, maj=True, message="Vin ajouté.", nouveau=True)
    response.headers["HX-Retarget"] = "#fenetre-contenu"
    return response


@router.post("/vins/{wine_id:int}")
def modifier(
    request: Request,
    wine_id: int,
    s: dict = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    if not vins.un(conn, cave, wine_id):
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    if _refus(conn, cave, s, wine_id):
        return _verdict(request, conn, cave, s, wine_id, envoi=True)
    vins.modifier(conn, cave, wine_id, s["ligne"])
    response = _fiche(request, conn, cave, wine_id, maj=True, message="Vin modifié.")
    response.headers["HX-Retarget"] = "#fenetre-contenu"
    return response


@router.post("/exemple")
def charger_exemple(conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Trois vins fictifs, seulement dans une cave vide."""
    with db.transaction(conn):
        if not conn.execute("SELECT 1 FROM wine WHERE cellar_id = ?", (cave,)).fetchone():
            for ligne in lecture.analyser(lecture.lire_csv(EXEMPLE.read_bytes()), "cave", garde.today()).lignes:
                vins.ajouter(conn, cave, ligne)
    return RedirectResponse("/", status_code=303)
