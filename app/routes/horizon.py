"""Page Horizon : lit wine et movement, n'écrit rien. Rythme et achats envisagés vivent dans l'adresse."""

import sqlite3
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request

from app import config, db, garde, horizon, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
COOKIE = "rythme"  # le dernier rythme choisi, gardé sur l'appareil


def _rythme(texte: str | None) -> int | None:
    if not texte or not (texte.isascii() and texte.isdigit() and len(texte) <= 6):
        return None
    return min(max(int(texte), 1), horizon.RYTHME_MAX)


def _achats(request: Request, annee: int) -> list[horizon.Lot]:
    """« Cahors|rouge|6 » dans l'adresse ; ce qui n'est pas reconnu est ignoré."""
    achats = {}
    for texte in request.query_params.getlist("achat")[:30]:
        nom, type_, nombre = ([*texte.split("|"), "", ""])[:3]
        if nombre in map(str, horizon.LOTS) and (lot := horizon.acheter(nom, type_, int(nombre), annee)):
            achats[nom, type_] = lot
    return list(achats.values())


def _adresse(rythme: int, achats: list[horizon.Lot]) -> str:
    choix = [("achat", f"{c.achat['nom']}|{c.achat['type']}|{c.nombre}") for c in achats]
    return "?" + urlencode([("rythme", rythme), *choix])


def _periodes(conseils, achats, sans, avec) -> list[dict]:
    """Les vins à acheter, rangés par période, avec la quantité déjà choisie."""
    annee, choisis = avec[0].an, {(c.achat["nom"], c.type): c.nombre for c in achats}
    connus = {(c.achat["nom"], c.type) for c in conseils}
    # Un achat choisi reste affiché même si un autre rythme ne le conseille plus.
    for c in achats:
        if (c.achat["nom"], c.type) not in connus:
            c.achat |= {"periode": horizon.periode(c, annee), "raison": "tu l'as choisi"}
            conseils = [*conseils, c]
    r = []
    for p, (debut, fin) in enumerate(horizon.PERIODES):
        ici = [(c, choisis.get((c.achat["nom"], c.type), 0)) for c in conseils if c.achat["periode"] == p]
        if ici or horizon.manque(sans, p):
            titre = f"De {annee + debut} à {annee + fin}"
            r.append({"titre": titre, "avant": horizon.manque(sans, p), "reste": horizon.manque(avec, p), "vins": ici})
    return r


def _contexte(request: Request, conn: sqlite3.Connection, cave: int) -> dict:
    jour = garde.today()
    tous = vins.tous(conn, cave, jour)
    rangs = horizon.ranger(tous, jour.year)
    lots = rangs.pop("lots")
    journal = horizon.rythme_du_journal(conn, cave, jour)
    demande = request.query_params.get("rythme")
    choisi = _rythme(request.cookies.get(COOKIE) if demande is None else demande)
    rythme = choisi or journal or horizon.RYTHME
    achats = _achats(request, jour.year)
    sans = horizon.projeter(lots, rythme, jour)
    avec = horizon.projeter([*lots, *achats], rythme, jour) if achats else sans
    conseils = horizon.conseiller(sans, tous)
    remplis = horizon.remplir(lots, conseils, rythme, jour)
    perd = any(a.perdre for a in avec[1:])
    un = horizon.unite(avec)
    entrees = sum(lot.nombre for lot in [*lots, *achats])
    return {
        "vide": not any(w["quantite"] for w in tous),
        "lots": lots,
        "a_cote": rangs,
        "rythme": rythme,
        "journal": journal,
        "reglage": "choisi" if choisi and choisi != journal else "journal" if journal else "depart",
        "titre": horizon.titre(avec),
        "constats": horizon.constats(
            avec, horizon.rythme_sans_perte([*lots, *achats], rythme, jour) if perd else None, rythme
        ),
        "annees": [(a, horizon.ronds(a, un)) for a in avec],
        "unite": un,
        "apres": entrees - sum(a.ouvertes + a.perdues for a in avec),
        "legende": [t for t in (*horizon.TYPES_CSS, "") if any(lot.type == t for lot in [*lots, *achats])],
        "classes": horizon.TYPES_CSS,
        "frise": horizon.frise([*lots, *achats], avec),
        "estimes": sum(lot.vin["estimee"] for lot in lots),
        "periodes": _periodes(conseils, achats, sans, avec),
        "quantites": horizon.LOTS,
        "nb_achats": sum(c.nombre for c in achats),
        "nb_remplis": sum(c.nombre for c in remplis),
        "adresse": _adresse(rythme, achats),
        "remplir": _adresse(rythme, remplis),
        "retirer": _adresse(rythme, []),
        "moins": _adresse(max(1, rythme - 1), achats),
        "plus": _adresse(min(horizon.RYTHME_MAX, rythme + 1), achats),
        "au_journal": _adresse(journal, achats) if journal else "",
    }


def _reponse(request: Request, gabarit: str, ctx: dict):
    response = render(request, gabarit, onglet="profil", **ctx)
    if "rythme" in request.query_params:
        if ctx["reglage"] == "choisi":
            response.set_cookie(
                COOKIE, str(ctx["rythme"]), max_age=31536000, httponly=True, samesite="lax", secure=config.SECURE
            )
        else:  # revenu au journal : on le suit de nouveau
            response.delete_cookie(COOKIE)
    return response


@router.get("/horizon")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    return _reponse(request, "horizon.html", _contexte(request, conn, cave))


@router.get("/partials/horizon")
def partie(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    ctx = _contexte(request, conn, cave)
    response = _reponse(request, "partials/_horizon.html", ctx | {"partiel": True})
    response.headers["HX-Replace-Url"] = "/horizon" + ctx["adresse"]  # recharger la page garde les achats
    return response
