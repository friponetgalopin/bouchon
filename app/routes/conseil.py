"""Page Conseil : une phrase, une bouteille et ses raisons. Tout l'état est dans l'URL : « retour » annule."""

import sqlite3
from dataclasses import replace
from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request

from app import appellations, casiers, conseil, db, degustation, garde, phrase, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
CHOIX = ("plat", "couleur", "style", "budget", "etoile", "urgent")  # touchés à l'écran
CRITERE = {"plat": "plats", "couleur": "couleurs"}  # le reste porte le même nom dans l'URL et dans la Demande
SAISONS = {  # mois → ce qu'on mange à ce moment-là
    (12,): ("Huîtres", "Foie gras", "Chapon", "Bûche au chocolat"),
    (1, 2): ("Raclette", "Pot-au-feu", "Blanquette", "Galette des rois"),
    (3, 4, 5): ("Gigot d'agneau", "Asperges", "Fromage de chèvre", "Tarte aux fraises"),
    (6, 7, 8): ("Barbecue", "Salade", "Poisson grillé", "Melon"),
    (9, 10, 11): ("Champignons", "Magret", "Gibier", "Comté"),
}


def _journal(conn: sqlite3.Connection, cave: int) -> list[dict]:
    sql = "SELECT * FROM movement WHERE cellar_id = ? AND mouvement = ? ORDER BY date DESC, id DESC"
    return [dict(m) for m in conn.execute(sql, (cave, vins.SORTIE))]


def _lien(params: list[tuple[str, str]], retirer: str = "", **ajout) -> str:
    """La même demande, avec un critère en plus ou en moins."""
    ajoutes = {k: str(v) for k, v in ajout.items()}
    critere = CRITERE.get(retirer, retirer)
    garder = []
    for k, v in params:
        remplace = k in ajoutes and k != "pas"
        leve = k == "sauf" and any(v == CRITERE.get(a, a) for a in ajoutes)
        if not remplace and not leve and k != retirer:
            garder.append((k, v))
    garder += ajoutes.items()
    if retirer:
        garder.append(("sauf", critere))
    return "/conseil?" + urlencode(list(dict.fromkeys(garder)))


def _compris(d: phrase.Demande, params: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(libellé, lien qui le retire) pour chaque chose comprise."""
    absents = [t for t in appellations.TYPES if t not in d.couleurs]
    couleur = f"Pas de {absents[0]}" if len(absents) == 1 else " ou ".join(d.couleurs).capitalize()
    libelles = {
        "plat": ", ".join(phrase.plats()[p].nom for p in d.plats),
        "personnes": f"{d.personnes} personne{'s' if (d.personnes or 0) > 1 else ''}" if d.personnes else "",
        "budget": f"{garde.euros(d.budget, True)} au plus" if d.budget is not None else "",
        "occasion": phrase.OCCASIONS[d.occasion][1] if d.occasion else "",
        "couleur": couleur if d.couleurs else "",
        "style": phrase.STYLES[d.style][1] if d.style else "",
        "lieu": d.lieu,
        "sauf_lieu": f"Pas de {d.sauf_lieu}" if d.sauf_lieu else "",
        "urgent": "À finir" if d.urgent else "",
        "etoile": "Vin exceptionnel" if d.etoile else "",
    }
    return [(texte[0].upper() + texte[1:], _lien(params, retirer=nom)) for nom, texte in libelles.items() if texte]


def _difference(n: conseil.Note, premier: conseil.Note) -> str:
    """Ce qui distingue cette bouteille du premier conseil, en deux mots."""
    v, p = n.vin, premier.vin
    if v["couleur"] != p["couleur"]:
        return {"bulles": "Des bulles", "doux": "Un vin doux"}.get(v["couleur"], f"En {v['couleur']}")
    ecart = conseil.structure(v)[0] - conseil.structure(p)[0]
    if ecart:
        return "Plus corsée" if ecart > 0 else "Plus légère"
    if (conseil.prix(v) or 0) < 0.8 * (conseil.prix(p) or 0) and conseil.prix(v):
        return "Moins chère"
    if v["statut"] in garde.URGENTS and p["statut"] not in garde.URGENTS:
        return "Plus pressée"
    return "Dans le même esprit"


def _deux_autres(notes: list[conseil.Note], premier: conseil.Note, d: phrase.Demande) -> list[tuple[str, conseil.Note]]:
    """Deux autres pistes vraiment différentes : une autre couleur si elle convient, puis une autre appellation."""
    bons = [n for n in notes if n is not premier and conseil.convaincant(n, d) and n.vin["statut"] != "Trop jeune"]
    autre_couleur = [n for n in bons if n.vin["couleur"] != premier.vin["couleur"]][:1]
    meme_couleur = [
        n for n in bons if n.vin["couleur"] == premier.vin["couleur"] and n.vin["connue"] != premier.vin["connue"]
    ]
    choisis = [*autre_couleur, *meme_couleur, *(n for n in bons if n not in autre_couleur + meme_couleur)][:2]
    return [(_difference(n, premier), n) for n in choisis]


def _envies(
    notes: list[conseil.Note], premier: conseil.Note, d: phrase.Demande, tous: list[dict], params: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Les façons de changer d'avis, seulement celles qui mènent à une bouteille."""
    autres = [n for n in notes if n is not premier]
    if not autres:
        return []
    force, cout = conseil.structure(premier.vin)[0], conseil.prix(premier.vin)
    forces = [conseil.structure(n.vin)[0] for n in autres]
    envies = [("Une autre", _lien(params, pas=premier.vin["id"]))]
    if force > 2 and min(forces) <= 2 and d.style != "leger":
        envies.append(("Plus légère", _lien(params, style="leger")))
    if force < 4 and max(forces) >= 4 and d.style != "corse":
        envies.append(("Plus corsée", _lien(params, style="corse")))
    if cout:
        plafond = (cout - 1) // 100 * 100
        if any(conseil.prix(n.vin) is not None and conseil.prix(n.vin) <= plafond for n in autres):
            envies.append(("Moins chère", _lien(params, budget=plafond)))
    if d.occasion in ("fete", "amoureux") and not d.etoile and any(w["etoile"] and w["quantite"] for w in tous):
        envies.append(("Un vin exceptionnel", _lien(params, etoile=1)))
    return envies


def _ecartees(notes: list[conseil.Note], montres: list[conseil.Note]) -> list[tuple[str, list[dict]]]:
    groupes: dict[str, list[dict]] = {}
    for n in notes:
        if not any(n is m for m in montres):
            groupes.setdefault(n.defaut, []).append(n.vin)
    return sorted(groupes.items(), key=lambda g: -len(g[1]))


def _repondre(
    d: phrase.Demande, tous: list[dict], cites: list[dict], journal: list[dict], jour: date, params: list
) -> dict:
    ecartes = {v for k, v in params if k == "pas"}
    choix = cites or conseil.possibles(tous, d)
    notes = conseil.classer(tous, d, journal, jour, [w for w in choix if str(w["id"]) not in ecartes])
    r = {
        "mode": "vide",
        "tour_fini": bool(choix and not notes),
        "relancer": _lien([p for p in params if p[0] != "pas"]),
    }
    if notes:
        premier = notes[0]
        va = conseil.convaincant(premier, d)
        if cites:  # une bouteille précise est en question : la comparer au reste de la cave
            reste = [w for w in conseil.possibles(tous, d) if w["id"] not in {n.vin["id"] for n in notes}]
            notes = [premier, *conseil.classer(tous, d, journal, jour, reste)]
        autres = _deux_autres(notes, premier, d)
        r |= {
            "mode": "conseil",
            "n": premier,
            "va": va,
            "autres": autres,
            "ecartees": _ecartees(notes, [premier, *(n for _, n in autres)]),
            "envies": [] if cites else _envies(notes, premier, d, tous, params),
            "service": conseil.service(premier.vin, jour.year),
            "besoin": conseil.bouteilles(d),
            "commentaire": "Avec " + " et ".join(phrase.plats()[p].nom for p in d.plats) if d.plats else "",
        }
    if not notes or not r["va"]:
        r["acheter"] = conseil.a_acheter(d)
    return r


@router.get("/conseil")
def page(
    request: Request,
    q: str = "",
    vin: int | None = None,
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    jour = garde.today()
    tous = degustation.juger(conn, cave, vins.tous(conn, cave, jour), jour.year)
    casiers.situer(conn, cave, tous)
    params = [(k, v) for k, v in request.query_params.multi_items() if k in (*CHOIX, "q", "sauf", "pas") and v]
    d = phrase.preciser(phrase.comprendre(q), dict(params), request.query_params.getlist("sauf"))
    cites = [w for w in tous if w["id"] == vin] or conseil.nommes(q, tous)
    noms = {m for w in cites for m in phrase.mots(w["domaine"])}
    d = replace(d, inconnus=tuple(m for m in d.inconnus if m not in noms))
    ctx = {"q": q, "d": d, "mode": "accueil", "compris": _compris(d, params), "sans_type": 0}
    if cites and not d.plats:
        ctx |= {"mode": "a_table", "cites": [(w, conseil.a_table(w)) for w in cites[:3]]}
    elif d.vide() and d.inconnus:
        ctx |= {"mode": "incompris"}
    elif q.strip() or not d.vide():
        ctx |= _repondre(d, tous, [w for w in cites if w["couleur"]], _journal(conn, cave), jour, params)
        ctx["sans_type"] = sum(1 for w in tous if w["quantite"] and not w["couleur"])
    if len(d.plats) == 1 and (plat := phrase.plats()[d.plats[0]]).preciser:
        ctx["question"] = plat.question
        ctx["precisions"] = [(phrase.plats()[c].nom, _lien(params, plat=c)) for c in plat.preciser]
    familles = ("viande-rouge", "volaille", "poisson", "legumes", "fromages", "desserts")
    ctx["familles"] = [(phrase.plats()[c].nom, _lien(params, plat=c)) for c in familles]
    ctx["idees"] = next(idees for mois, idees in SAISONS.items() if jour.month in mois)
    ctx["plats"] = [phrase.plats()[p].nom for p in d.plats]
    ctx["en_stock"] = any(w["quantite"] for w in tous)
    return render(request, "conseil.html", onglet="conseil", **ctx)
