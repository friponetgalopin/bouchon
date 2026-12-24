"""Le carnet : noter un vin, relire ses notes, voir ses goûts et ce qu'ils conseillent."""

import json
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import Response

from app import appellations, db, degustation, garde, lecture, vins
from app import gouts as calcul
from app.acces import current_cellar
from app.web import MOIS, render

router = APIRouter()
PAQUET = 20
MOIS_LONGS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre",
              "Novembre", "Décembre"]  # fmt: skip


def _jour(iso: str) -> str:
    """« 3 déc. » : le mois et l'année sont déjà dans le titre du groupe ou ajoutés par l'appelant."""
    return f"{int(iso[8:])} {MOIS[int(iso[5:7]) - 1]}"


def _notes(toutes: list[dict], q: str, tout: bool) -> dict:
    """Les notes affichées, groupées par mois."""
    trouvees = degustation.filtrer(toutes, q)
    montrees = trouvees if tout else trouvees[:PAQUET]
    mois: dict[str, list[dict]] = {}
    for d in montrees:
        titre = f"{MOIS_LONGS[int(d['date'][5:7]) - 1]} {d['date'][:4]}"
        plus = {"jour": _jour(d["date"]), "surprise": calcul.surprise(toutes, d)}
        plus["reproches"] = [calcul.REPROCHES[r][0] for r in d["reproches"]]
        mois.setdefault(titre, []).append(d | plus)
    return {"mois": mois, "q": q, "reste": len(trouvees) - len(montrees), "nb": len(toutes)}


@router.get("/carnet")
def page(request: Request, q: str = "", conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    jour = garde.today()
    toutes = degustation.toutes(conn, cave)
    g = calcul.calculer(toutes)
    en_cave = vins.tous(conn, cave, jour)
    a_noter = [dict(r) | {"jour": _jour(r["bu_le"])} for r in degustation.a_noter(conn, cave, jour)]
    familles = {
        f: sorted((e for e in g.effets.values() if e.famille == f), key=lambda e: (-e.ecart, -e.vins))
        for f in calcul.POIDS
    }
    connues = {w["connue"] for w in (*toutes, *en_cave)}
    return render(
        request,
        "carnet.html",
        onglet="carnet",
        g=g,
        a_noter=a_noter,
        portrait=calcul.portrait(g),
        manque=calcul.MIN_VINS - g.vins,
        marquants=[*g.nets(1)[:6], *reversed(g.nets(-1)[:4])],
        familles=familles,
        conseils=calcul.pour_la_cave(g, en_cave, jour.year),
        essais=calcul.a_essayer(g, connues) if g.fiable else [],
        **_notes(toutes, q, False),
    )


@router.get("/partials/carnet")
def notes(
    request: Request,
    q: str = "",
    tout: bool = False,
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return render(request, "partials/_carnet_notes.html", **_notes(degustation.toutes(conn, cave), q, tout))


@router.get("/partials/carnet/vin/{wine_id:int}")
def avis(request: Request, wine_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Sur la page d'une bouteille : les notes déjà données, sinon ce que les goûts en disent."""
    row = vins.un(conn, cave, wine_id)
    if not row:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    jour = garde.today()
    w = vins.enrichir(row, jour)
    toutes = degustation.toutes(conn, cave)
    siennes = [d | {"jour": f"{_jour(d['date'])} {d['date'][:4]}"} for d in toutes if d["wine_id"] == wine_id]
    affinite = None if siennes else calcul.affinite(calcul.calculer(toutes), w, jour.year)
    return render(request, "partials/_avis_vin.html", w=w, siennes=siennes, a=affinite)


# ——— noter ———

VIN_VIDE = {
    "domaine": "",
    "cuvee": "",
    "appellation": "",
    "region": "",
    "couleur": "",
    "millesime": None,
    "garde_debut": None,
    "garde_fin": None,
}


def _formulaire(request: Request, d: dict, en_cave: bool, erreurs: dict | None = None, page: bool = False):
    """d : le vin et ce qu'on en a dit. en_cave : le vin est connu, on ne redemande pas son nom."""
    ctx = {
        "d": d,
        "en_cave": en_cave,
        "erreurs": erreurs or {},
        "notes": degustation.NOTES,
        "reproches": calcul.REPROCHES,
        "types": appellations.TYPES,
        "noms": appellations.noms(),
        "aujourdhui": garde.today().isoformat(),
    }
    return render(request, "noter.html" if page else "partials/_noter.html", onglet="carnet", **ctx)


@router.get("/carnet/noter")
def noter(
    request: Request,
    vin: int | None = None,
    bu_le: str = "",
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    vide = {"id": None, "wine_id": None, "note": None, "reproches": [], "plat": "", "commentaire": ""}
    d = vide | VIN_VIDE | {"date": _date(bu_le) or garde.today().isoformat()}
    if vin is not None:
        row = vins.un(conn, cave, vin)
        if not row:
            raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
        d |= {c: row[c] for c in degustation.COPIES} | {"wine_id": row["id"]}
        d["plat"] = degustation.dernier_plat(conn, cave, vin, garde.today())
    return _formulaire(request, d, vin is not None, page=True)


def _la_note(conn: sqlite3.Connection, cave: int, tasting_id: int) -> dict:
    d = degustation.une(conn, cave, tasting_id)
    if not d:
        raise HTTPException(404, "Cette note n'est plus dans ton carnet.")
    return d


@router.get("/carnet/{tasting_id:int}")
def modifier_page(request: Request, tasting_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    d = _la_note(conn, cave, tasting_id)
    return _formulaire(request, d, d["wine_id"] is not None, page=True)


def _date(texte: str) -> str | None:
    """Une date passée ou du jour, sinon None."""
    try:
        d = date.fromisoformat(texte)
    except ValueError:
        return None
    return d.isoformat() if d.year >= 1900 and d <= garde.today() else None


async def saisie(request: Request) -> dict:
    """Dépendance : ce qui a été écrit, et les erreurs par champ."""
    form = await request.form()
    texte = {c: lecture.lire_texte(str(form.get(c, ""))) for c in ("domaine", "cuvee", "appellation", "plat")}
    erreurs = {}
    brut = str(form.get("note", ""))
    note = int(brut) if brut in {str(n) for n in degustation.NOTES} else None
    if note is None:
        erreurs["note"] = "Choisis un verre, ou « Bouteille abîmée »."
    jour = _date(str(form.get("date", "")))
    if not jour:
        erreurs["date"] = "Choisis un jour passé, ou aujourd'hui."
    vin = VIN_VIDE | {c: texte[c] for c in ("domaine", "cuvee", "appellation")}
    couleur = str(form.get("couleur", ""))
    vin["couleur"] = couleur if couleur in appellations.TYPES else ""
    if millesime := str(form.get("millesime", "")).strip():
        lu = int(millesime) if millesime.isascii() and millesime.isdigit() and len(millesime) == 4 else 0
        vin["millesime"] = lu if 1900 <= lu <= garde.today().year + 1 else None
        if vin["millesime"] is None:
            erreurs["millesime"] = f"Entre une année de 1900 à {garde.today().year + 1}, ou laisse vide."
    ligne = {
        "date": jour,
        "note": note,
        "reproches": ",".join(r for r in calcul.REPROCHES if r in form.getlist("reproches")),
        "plat": texte["plat"],
        "commentaire": str(form.get("commentaire", "")).strip(),
    }
    wine_id = str(form.get("wine_id", ""))
    # Ce qui a été tapé, tel quel : un formulaire refusé revient sans rien perdre.
    tape = vin | ligne | {"date": str(form.get("date", "")), "millesime": millesime or None}
    tape["reproches"] = form.getlist("reproches")
    return {
        "vin": vin,
        "ligne": ligne,
        "erreurs": erreurs,
        "tape": tape,
        "wine_id": int(wine_id) if wine_id.isascii() and wine_id.isdigit() and len(wine_id) < 16 else None,
    }


def _enregistre(message: str) -> Response:
    return Response(headers={"HX-Redirect": "/carnet", "HX-Trigger": json.dumps({"toast-suivant": message})})


def _vin_inconnu(s: dict) -> None:
    if not s["vin"]["domaine"] and not s["vin"]["appellation"]:
        s["erreurs"]["domaine"] = "Indique le domaine, ou au moins l'appellation."


@router.post("/carnet")
def ajouter(request: Request, s: dict = Depends(saisie), conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    row = vins.un(conn, cave, s["wine_id"]) if s["wine_id"] else None
    if s["wine_id"] and not row:
        raise HTTPException(404, "Ce vin n'est plus dans ta cave.")
    if row:
        s["vin"] = {c: row[c] for c in degustation.COPIES}
    else:
        _vin_inconnu(s)
    if s["erreurs"]:
        d = {"id": None, "wine_id": s["wine_id"]} | s["tape"] | (s["vin"] if row else {})
        return _formulaire(request, d, bool(row), s["erreurs"])
    degustation.ajouter(conn, cave, s["wine_id"], s["vin"], s["ligne"])
    return _enregistre("C'est noté")


@router.post("/carnet/{tasting_id:int}")
def modifier(
    request: Request,
    tasting_id: int,
    s: dict = Depends(saisie),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    avant = _la_note(conn, cave, tasting_id)
    en_cave = avant["wine_id"] is not None
    if not en_cave:
        _vin_inconnu(s)
    if s["erreurs"]:
        return _formulaire(request, avant | s["tape"] | (_vin(avant) if en_cave else {}), en_cave, s["erreurs"])
    # Région et garde n'ont pas de champ ici : la copie faite au moment de noter reste.
    choisis = {} if en_cave else {c: s["vin"][c] for c in ("domaine", "cuvee", "appellation", "couleur", "millesime")}
    degustation.modifier(conn, cave, tasting_id, choisis | s["ligne"])
    return _enregistre("Note modifiée")


def _vin(d: dict) -> dict:
    return {c: d[c] for c in degustation.COPIES}


@router.delete("/carnet/{tasting_id:int}")
def supprimer(tasting_id: int, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    _la_note(conn, cave, tasting_id)
    degustation.supprimer(conn, cave, tasting_id)
    return _enregistre("Note supprimée")
