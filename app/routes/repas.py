"""Page Repas : un menu, un vin de la cave par plat. Tout l'état est dans l'URL, comme pour le conseil."""

import sqlite3
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Header, Request
from fastapi.exceptions import HTTPException

from app import casiers, conseil, db, degustation, garde, menu, phrase, repas, vins
from app.acces import current_cellar
from app.web import render

router = APIRouter()
CONVIVES, MAX_CONVIVES = 6, 60
LONGUEUR = 600
FAMILLES = ("viande-rouge", "volaille", "poisson", "legumes", "fromages", "desserts")
MENUS = {  # mois → des repas de saison, à toucher pour essayer
    (12,): (
        ("Réveillon", "Huîtres\nFoie gras\nChapon aux morilles\nComté\nBûche au chocolat"),
        ("Dîner d'hiver", "Velouté\nPot-au-feu\nTarte tatin"),
    ),
    (1, 2): (
        ("Dîner d'hiver", "Velouté\nPot-au-feu\nTarte tatin"),
        ("Dimanche midi", "Saint-Jacques\nBlanquette de veau\nCamembert\nTarte aux pommes"),
    ),
    (3, 4, 5): (
        ("Repas de Pâques", "Asperges\nGigot d'agneau\nFromage de chèvre\nFraisier"),
        ("Dîner de la mer", "Huîtres\nTurbot\nTarte au citron"),
    ),
    (6, 7, 8): (
        ("Soir d'été", "Tapas\nCôte de bœuf\nFromage de brebis\nTarte aux abricots"),
        ("Déjeuner au soleil", "Gaspacho\nDorade\nPavlova"),
    ),
    (9, 10, 11): (
        ("Dîner d'automne", "Poêlée de champignons\nMagret de canard\nComté\nTarte aux noix"),
        ("Table de chasse", "Terrine\nCivet de sanglier\nRoquefort\nFondant au chocolat"),
    ),
}


def _entier(texte: str, maxi: int) -> int | None:
    lisible = texte.isascii() and texte.isdigit() and len(texte) < 5
    return int(texte) if lisible and 1 <= int(texte) <= maxi else None


def _imposes(texte: str) -> list[int]:
    morceaux = texte.split(".")
    return [int(m) for m in morceaux] if all(m.isascii() and m.isdigit() and len(m) < 10 for m in morceaux) else []


def _composer(conn: sqlite3.Connection, cave: int, p: dict[str, str]) -> dict:
    """Du menu écrit au repas servi. Lit wine et movement, n'écrit rien."""
    jour = garde.today()
    tous = degustation.juger(conn, cave, vins.tous(conn, cave, jour), jour.year)
    casiers.situer(conn, cave, tous)
    m = menu.lire(p.get("menu", "")[:LONGUEUR])
    if p.get("ordre") != "menu":
        menu.ordonner(m)
    convives = min(m.convives or _entier(p.get("convives", ""), MAX_CONVIVES) or CONVIVES, MAX_CONVIVES)
    r = {"m": m, "convives": convives, "tous": tous, "etapes": [], "jour": jour}
    if m.services:
        sql = "SELECT * FROM movement WHERE cellar_id = ? AND mouvement = ? ORDER BY date DESC, id DESC"
        journal = [dict(x) for x in conn.execute(sql, (cave, vins.SORTIE))]
        nombre = _entier(p.get("nombre", ""), len(m.services))
        r["table"], r["etapes"] = repas.servir(m, tous, journal, jour, convives, nombre, _imposes(p.get("vins", "")))
        r["sorties"] = repas.sorties(r["table"], r["etapes"])
    return r


def _commun(d: phrase.Demande) -> list[str]:
    """Ce qui a été compris pour tout le repas."""
    dits = [
        phrase.OCCASIONS[d.occasion][1] if d.occasion else "",
        f"{garde.euros(d.budget, True)} au plus par bouteille" if d.budget is not None else "",
        "seulement " + " ou ".join(d.couleurs) if d.couleurs else "",
        phrase.STYLES[d.style][1].lower() if d.style else "",
        d.lieu,
        f"pas de {d.sauf_lieu}" if d.sauf_lieu else "",
        "bouteilles à finir" if d.urgent else "",
        "un vin exceptionnel sur le plat principal" if d.etoile else "",
    ]
    return [x for x in dits if x]


def _question(s: menu.Service) -> tuple[str, list[str]]:
    """« Poisson » : il est préparé comment ? (question, réponses possibles), vide si le plat est assez précis."""
    plat = phrase.plats()[s.demande.plats[0]]
    return plat.question, [phrase.plats()[c].nom for c in plat.preciser] if len(s.demande.plats) == 1 else []


@router.get("/repas")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    p = {k: v for k, v in request.query_params.items() if k in ("menu", "convives", "nombre", "ordre", "vins")}
    r = _composer(conn, cave, p)
    m, etapes = r["m"], r["etapes"]
    base = {"menu": "\n".join(m.lignes), "convives": r["convives"]}
    base |= {k: p[k] for k in ("nombre", "ordre") if k in p}

    def lien(**change) -> str:
        return "/repas?" + urlencode({k: v for k, v in (base | change).items() if v})

    ctx = {
        "m": m,
        "texte": base["menu"],
        "convives": r["convives"],
        "max_convives": MAX_CONVIVES,
        "commun": _commun(m.commun),
        "familles": [phrase.plats()[c].nom for c in FAMILLES],
        "preciser": lambda ligne, nom: lien(menu=m.avec(ligne, menu.sans_article(nom)), nombre=None),
        "etapes": etapes,
        "en_stock": any(w["quantite"] for w in r["tous"]),
        "sans_type": sum(1 for w in r["tous"] if w["quantite"] and not w["couleur"]),
    }
    if not etapes:
        exemples = next(x for mois, x in MENUS.items() if r["jour"].month in mois)
        ctx["exemples"] = [(nom, x.split("\n"), "/repas?" + urlencode({"menu": x})) for nom, x in exemples]
        return render(request, "repas.html", onglet="conseil", **ctx)

    table, sorties = r["table"], r["sorties"]
    choisis = [e.note.vin["id"] if e.note else 0 for e in etapes]

    def changer(i: int, wine_id: int) -> str:
        """Un seul verre change : les autres restent, sinon tout le repas bougerait."""
        return lien(vins=".".join(str(x) for x in (*choisis[:i], wine_id, *choisis[i + 1 :]))) + f"#plat-{i + 1}"

    bouteilles = sum(n for _, n, _ in sorties)
    bon = min(repas.bon_nombre(r["convives"]), len(etapes))
    prix = [(conseil.prix(w), n) for w, n, _ in sorties]
    ctx |= {
        "changer": changer,
        "questions": [_question(e.service) for e in etapes],
        "acheter": {i: conseil.a_acheter(e.service.demande) for i, e in enumerate(etapes) if not e.candidats},
        "sorties": sorted(((w, n, *repas.preparer(w, r["jour"].year)) for w, n, _ in sorties), key=lambda s: -s[2]),
        "bouteilles": bouteilles,
        "valeur": sum(c * n for c, n in prix if c is not None),
        "sans_prix": sum(1 for c, _ in prix if c is None),
        "choix_nombre": [(k, lien(nombre=k)) for k in range(1, len(etapes) + 1)] if len(etapes) > 1 else [],
        "nombre": table.nombre,
        "bon": (bon, lien(nombre=bon)) if bon < len(sorties) else None,
        "autre_ordre": lien(ordre=None if p.get("ordre") == "menu" else "menu"),
        "refaire": lien() if p.get("vins") else "",
        "envoi": base | {"vins": ".".join(str(x) for x in choisis)},
    }
    return render(request, "repas.html", onglet="conseil", **ctx)


def _note(request: Request, titre: str, **ctx):
    return render(request, "partials/_repas_note.html", titre=titre, **ctx)


@router.post("/repas/sortir")
def sortir(
    request: Request,
    menu: str = Form(""),
    convives: str = Form(""),
    nombre: str = Form(""),
    ordre: str = Form(""),
    vins_: str = Form("", alias="vins"),
    cle: str = Header("", alias="X-Geste", max_length=40),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    """Toutes les bouteilles du repas sortent de la cave ensemble, chacune avec sa ligne de journal, ou aucune."""
    p = {"menu": menu, "convives": convives, "nombre": nombre, "ordre": ordre, "vins": vins_}
    jour = garde.today()
    with db.transaction(conn):
        sorties = [s for s in _composer(conn, cave, p).get("sorties", []) if s[1]]
        # Si la cave a changé entre-temps, ne pas sortir d'autres vins que ceux affichés.
        if not sorties or {w["id"] for w, _, _ in sorties} != set(_imposes(vins_)) - {0}:
            raise HTTPException(409, "Ta cave a changé depuis. Recharge la page pour revoir le repas.")
        faits = [
            vins.mouvement(conn, cave, w["id"], vins.SORTIE, n, jour, f"Avec {plats}", cle=cle and f"{cle}:{w['id']}")
            for w, n, plats in sorties
        ]
        places = [casiers.quittee(conn, cave, f) for f in faits]
    annulables = ".".join(str(f) for f in faits)
    total = sum(n for _, n, _ in sorties)
    titre = f"{total} bouteilles sorties" if total > 1 else "Une bouteille sortie"
    return _note(request, titre, sorties=list(zip(sorties, places, strict=True)), annulables=annulables)


@router.post("/repas/annuler")
def annuler(request: Request, mouvements: str = Form(""), conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        with db.transaction(conn):
            for movement_id in _imposes(mouvements):
                vins.annuler(conn, cave, movement_id)
    except vins.MouvementRefuse as e:
        raise HTTPException(409, str(e)) from None
    return _note(request, "C'est annulé")
