"""La cave, une bouteille, le bouchon (boire ou ajouter), le formulaire."""

import json
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Header, Query, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse, Response

from app import appellations, casiers, connus, db, garde, lecture, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
PAQUET = 30
GESTES = {"boire": vins.SORTIE, "ajouter": vins.ENTREE}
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
        "couleurs": p.getlist("couleur"),
        "de": _annee(p.get("de", "")),
        "a": _annee(p.get("a", "")),
        # Une case décochée n'est pas envoyée : « f » distingue « décochée » de « première visite ».
        "masquer": "masquer" in p or "f" not in p,
    }
    tous = vins.tous(conn, cave, garde.today())
    choisis = vins.filtrer(tous, **filtres)
    epuises = len(vins.filtrer(tous, **filtres | {"masquer": False})) - len(choisis)
    sans_masque = [(k, v) for k, v in p.multi_items() if k not in ("f", "masquer")]
    presents = {w["statut"] for w in tous}
    groupes = ("regions", "statuts", "appellations", "domaines", "couleurs")
    return {
        "tous": tous,
        "vins": choisis,
        "groupes": vins.par_urgence(choisis),
        "epuises": epuises,
        "voir_epuises": "/?" + urlencode([("f", "1"), *sans_masque]),
        "vue": "tableau" if p.get("vue") == "tableau" else "liste",
        "bouteilles": sum(w["quantite"] for w in choisis),
        "total": sum(w["total"] for w in choisis),
        "filtres": filtres,
        "actifs": sum(len(filtres[g]) for g in groupes)
        + (filtres["de"] is not None)
        + (filtres["a"] is not None)
        + (not filtres["masquer"]),
        "choix": [
            ("Statut", "statut", [s for s in (*garde.STATUTS, garde.SANS_STATUT) if s in presents], filtres["statuts"]),
            (
                "Type",
                "couleur",
                [c for c in appellations.TYPES if c in {w["couleur"] for w in tous}],
                filtres["couleurs"],
            ),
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


# ——— bouchon : boire ou ajouter depuis n'importe quelle page, dans la feuille du bas ———


@router.get("/partials/bouchon")
def bouchon(request: Request, cave: int = Depends(current_cellar)):
    return render(request, "partials/_bouchon.html")


def _geste(request: Request, conn: sqlite3.Connection, cave: int, geste: str, gabarit: str, q: str = ""):
    if geste not in GESTES:
        raise HTTPException(404, "Choisis Boire ou Ajouter.")
    boire = geste == "boire"
    tous = vins.tous(conn, cave, garde.today())
    urgents = vins.prioritaires(tous) if boire and not q.strip() else []
    trouves = urgents or vins.filtrer(tous, q=q, masquer=boire)
    titre = "À ouvrir en priorité" if urgents else "En cave" if boire else "Une bouteille d'un vin que tu as déjà"
    situes = casiers.situer(conn, cave, trouves[:PAQUET])
    ctx = {"boire": boire, "q": q, "titre": titre, "vins": situes, "reste": len(trouves[PAQUET:])}
    return render(request, gabarit, geste=geste, **ctx)


@router.get("/partials/bouchon/{geste}")
def bouchon_geste(request: Request, geste: str, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _geste(request, conn, cave, geste, "partials/_geste.html")


@router.get("/partials/bouchon/{geste}/vins")
def bouchon_vins(
    request: Request, geste: str, q: str = "", conn=Depends(db.get_db), cave: int = Depends(current_cellar)
):
    return _geste(request, conn, cave, geste, "partials/_geste_vins.html", q)


# ——— une bouteille ———


def _vin(conn: sqlite3.Connection, cave: int, wine_id: int) -> dict:
    row = vins.un(conn, cave, wine_id)
    if not row:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    return casiers.situer(conn, cave, [vins.enrichir(row, garde.today())])[0]


def _retour(request: Request, w: dict, **ctx):
    """Le même geste répond dans la feuille du bouchon ou sur la page de la bouteille, selon d'où il vient."""
    if request.headers.get("HX-Target") != "fenetre-contenu":
        return render(request, "partials/_vin.html", w=w, **ctx)
    response = render(request, "partials/_note.html", w=w, **ctx)
    response.headers["HX-Trigger"] = "cave-maj"
    return response


@router.get("/vins/{wine_id:int}")
def page_vin(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "vin.html", onglet="cave", w=_vin(conn, cave, wine_id))


@router.get("/partials/vins/{wine_id:int}")
def partie_vin(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return render(request, "partials/_vin.html", w=_vin(conn, cave, wine_id))


@router.post("/vins/{wine_id:int}/etoile")
def etoiler(
    request: Request,
    wine_id: int,
    etoile: bool = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    _vin(conn, cave, wine_id)
    vins.etoiler(conn, cave, wine_id, etoile)
    return render(request, "partials/_vin.html", w=_vin(conn, cave, wine_id))


@router.post("/vins/{wine_id:int}/type")
def choisir_type(
    request: Request,
    wine_id: int,
    couleur: str = Form(...),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    _vin(conn, cave, wine_id)
    if couleur not in appellations.TYPES:
        raise HTTPException(422, "Choisis un type de vin de la liste.")
    vins.typer(conn, cave, wine_id, couleur)
    return render(request, "partials/_vin.html", w=_vin(conn, cave, wine_id))


@router.post("/vins/{wine_id:int}/{geste}")
def bouger(
    request: Request,
    wine_id: int,
    geste: str,
    commentaire: str = Form(""),
    cle: str = Header("", alias="X-Geste", max_length=64),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """Une bouteille bue ou ajoutée, avec sa ligne de journal."""
    _vin(conn, cave, wine_id)
    if geste not in GESTES:
        raise HTTPException(404, "Choisis Boire ou Ajouter.")
    try:
        fait = vins.mouvement(conn, cave, wine_id, GESTES[geste], 1, garde.today(), commentaire, cle=cle)
    except vins.MouvementRefuse as e:
        return _retour(request, _vin(conn, cave, wine_id), erreur=str(e), commentaire=commentaire)
    message = "Une bouteille bue" if geste == "boire" else "Une bouteille ajoutée"
    ctx = {"annulable": fait, "bue": geste == "boire", "quittee": casiers.quittee(conn, cave, fait)}
    return _retour(request, _vin(conn, cave, wine_id), message=message, **ctx)


@router.post("/mouvements/{movement_id:int}/annuler")
def annuler(request: Request, movement_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        wine_id = vins.annuler(conn, cave, movement_id)
    except vins.MouvementRefuse as e:
        raise HTTPException(409, str(e)) from None
    return _retour(request, _vin(conn, cave, wine_id), message="C'est annulé")


@router.delete("/vins/{wine_id:int}")
def supprimer(wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    _vin(conn, cave, wine_id)
    vins.supprimer(conn, cave, wine_id)
    # Le message attend la page suivante (app.js).
    return Response(headers={"HX-Redirect": "/", "HX-Trigger": json.dumps({"toast-suivant": "Vin supprimé"})})


# ——— formulaire ———


def _formulaire(request: Request, conn: sqlite3.Connection, cave: int, w):
    tous = vins.tous(conn, cave, garde.today())
    listes = {
        "domaine": vins.valeurs(tous, "domaine"),
        "appellation": vins.valeurs(tous, "appellation", appellations.noms()),
        "region": vins.valeurs(tous, "region", vins.REGIONS),
    }
    return render(request, "partials/_formulaire.html", w=w, listes=listes, types=appellations.TYPES)


@router.get("/partials/connus")
def vins_connus(
    request: Request,
    domaine: str = Query("", max_length=100),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """Les vins qui ressemblent à ce qui est tapé dans « Domaine », pour remplir le reste d'un toucher."""
    siens = conn.execute("SELECT domaine, cuvee, appellation, region, couleur FROM wine WHERE cellar_id = ?", (cave,))
    trouves, autres = connus.chercher(domaine, siens.fetchall())
    return render(request, "partials/_connus.html", vins=trouves, autres=autres)


@router.get("/partials/vins/nouveau")
def formulaire_ajout(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _formulaire(request, conn, cave, None)


@router.get("/partials/vins/{wine_id:int}/modifier")
def formulaire_modif(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    _vin(conn, cave, wine_id)
    return _formulaire(request, conn, cave, vins.un(conn, cave, wine_id))  # brut : une estimation ne s'enregistre pas


EXEMPLES = {"couleur": "rouge", "date_achat": "31/12/2024", "prix_achat": "12,50", "valeur": "12,50", "quantite": "6"}


def lire_saisie(form) -> tuple[dict, dict]:
    """Les champs d'un vin, lus et validés : la ligne, puis les erreurs par champ."""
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
    return ligne, erreurs


async def saisie(request: Request) -> dict:
    """Dépendance : le formulaire d'un vin."""
    form = await request.form()
    ligne, erreurs = lire_saisie(form)
    return {"ligne": ligne, "erreurs": erreurs, "force": "force" in form}


def _verdict(request: Request, conn: sqlite3.Connection, cave: int, s: dict, wine_id: int | None, envoi: bool):
    """Messages sous les champs, statut calculé et avertissement de doublon."""
    ligne = s["ligne"]
    # Un champ en erreur ne doit pas passer pour un champ vide, que l'appellation compléterait.
    garde_lue = not {"garde_debut", "garde_fin", "millesime"} & set(s["erreurs"])
    w = vins.enrichir(ligne, garde.today()) if garde_lue else None
    return render(
        request,
        "partials/_verdict.html",
        erreurs=s["erreurs"],
        w=w,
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
    response = render(request, "partials/_note.html", w=_vin(conn, cave, wine_id), message="Vin ajouté", nouveau=True)
    response.headers.update({"HX-Retarget": "#fenetre-contenu", "HX-Trigger": "cave-maj"})
    return response


@router.post("/vins/{wine_id:int}")
def modifier(
    request: Request,
    wine_id: int,
    s: dict = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    _vin(conn, cave, wine_id)
    if _refus(conn, cave, s, wine_id):
        return _verdict(request, conn, cave, s, wine_id, envoi=True)
    vins.modifier(conn, cave, wine_id, s["ligne"])
    evenements = {"cave-maj": None, "fermer-fenetre": None, "toast": "Vin modifié"}
    return Response(headers={"HX-Trigger": json.dumps(evenements), "HX-Reswap": "none"})


@router.post("/exemple")
def charger_exemple(conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Trois vins fictifs, seulement dans une cave vide."""
    with db.transaction(conn):
        if not conn.execute("SELECT 1 FROM wine WHERE cellar_id = ?", (cave,)).fetchone():
            for ligne in lecture.analyser(lecture.lire_csv(EXEMPLE.read_bytes()), "cave", garde.today()).lignes:
                vins.ajouter(conn, cave, ligne)
    return RedirectResponse("/", status_code=303)
