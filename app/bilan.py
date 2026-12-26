"""Ce que racontent le journal et la cave : l'année bue, l'inventaire du stock. Rien n'est écrit en base."""

import math
import sqlite3
from collections import Counter
from datetime import date, timedelta

from app import appellations, garde, vins

INCONNU = "Type inconnu"
TYPES = (*appellations.TYPES, INCONNU)
HAUTEUR = 24  # bouchons au plus dans une colonne ; au-delà, un bouchon vaut plusieurs bouteilles
MAX_PILE = 400  # ronds sous la voûte ; plus petits, ils ne se voient plus
MOMENTS = {"Trop jeune": "tot", "Passé": "tard", garde.SANS_STATUT: None}


def mouvements(conn: sqlite3.Connection, cellar_id: int, cave: list[dict]) -> list[dict]:
    """Le journal, du plus récent au plus ancien, sans date en dernier. « w » : le vin, s'il est encore en cave."""
    par_id = {w["id"]: w for w in cave}
    rows = conn.execute(
        "SELECT * FROM movement WHERE cellar_id = ? ORDER BY date IS NULL, date DESC, id DESC", (cellar_id,)
    )
    return [dict(m) | {"w": par_id.get(m["wine_id"])} for m in rows]


def comptables(journal: list[dict]) -> list[dict]:
    """Un tableur importé peut contenir des lignes sans date, sans nombre ou sans sens : elles ne comptent pas."""
    return [m for m in journal if m["date"] and m["nombre"] and m["mouvement"]]


def _bouteilles(lignes: list[dict]) -> int:
    return sum(m["nombre"] for m in lignes)


def _type(m: dict) -> str:
    return (m["w"]["couleur"] if m["w"] else "") or INCONNU


def _moment(m: dict) -> str | None:
    """« tot », « bien » ou « tard » d'après l'année où la bouteille a été ouverte. Une estimation ne juge pas."""
    w = m["w"]
    if not w or w["estimee"]:
        return None
    return MOMENTS.get(garde.statut(w["garde_debut"], w["garde_fin"], int(m["date"][:4])), "bien")


def _colonnes(bues: list[dict]) -> tuple[list[dict], int]:
    """Douze mois de bouchons empilés, rangés par type. Renvoie aussi combien de bouteilles vaut un bouchon."""
    par_mois = [Counter() for _ in range(12)]
    for m in bues:
        par_mois[int(m["date"][5:7]) - 1][_type(m)] += m["nombre"]
    par_bouchon = -(-max(c.total() for c in par_mois) // HAUTEUR) or 1
    colonnes = []
    for numero, compte in enumerate(par_mois, start=1):
        bouchons, vus = [], 0
        for i, t in enumerate(TYPES):
            avant, vus = vus, vus + compte[t]
            # Le bouchon n° k est celui de la bouteille n° k × par_bouchon : le total du mois reste juste.
            bouchons += [i] * (-(-vus // par_bouchon) - -(-avant // par_bouchon))
        colonnes.append({"mois": numero, "nombre": compte.total(), "bouchons": bouchons})
    return colonnes, par_bouchon


def _palmares(bues: list[dict]) -> dict:
    """Les bouteilles et les habitudes à retenir. Une clé absente : rien à en dire."""
    dit = {}
    if not bues:
        return dit
    noms = Counter()
    for m in bues:
        noms[(m["vin"], m["millesime"])] += m["nombre"]
    (vin, millesime), fois = noms.most_common(1)[0]
    if fois > 1:
        dit["favori"] = {"vin": vin, "millesime": millesime, "fois": fois}
    lieux = Counter()
    for m in bues:
        if m["w"] and m["w"]["appellation"]:
            lieux[m["w"]["appellation"]] += m["nombre"]
    if lieux and lieux.most_common(1)[0][1] > 1:
        dit["appellation"] = lieux.most_common(1)[0]
    ages = [(int(m["date"][:4]) - m["millesime"], m) for m in bues if m["millesime"]]
    ages = [(age, m) for age, m in ages if age >= 0]
    if ages:
        dit["doyenne"] = max(ages, key=lambda a: a[0])
        dit["age_moyen"] = round(sum(age * m["nombre"] for age, m in ages) / _bouteilles([m for _, m in ages]))
    cotees = [m for m in bues if m["w"] and m["w"]["valeur"]]
    if cotees:
        dit["precieuse"] = max(cotees, key=lambda m: m["w"]["valeur"])
    jours = Counter()
    for m in bues:
        jours[m["date"]] += m["nombre"]
    jour, nombre = jours.most_common(1)[0]
    if nombre > 2:
        dit["tablee"] = (jour, nombre)
    dit["etoilees"] = list({m["wine_id"]: m for m in bues if m["w"] and m["w"]["etoile"]}.values())
    return dit


def _ecart(compte: list[dict], annee: int, jour: date) -> int | None:
    """Bouteilles bues en plus ou en moins que l'an d'avant, à la même date si l'année est en cours."""
    if min(m["date"] for m in compte) > f"{annee - 1}-01-31":
        return None  # le journal ne couvre pas l'année d'avant : la comparaison serait fausse
    fin = f"-{jour:%m-%d}" if annee == jour.year else "-12-31"

    def bues(a: int) -> int:
        return _bouteilles([m for m in compte if m["mouvement"] == vins.SORTIE and f"{a}" <= m["date"] <= f"{a}{fin}"])

    return bues(annee) - bues(annee - 1)


def annee(journal: list[dict], choisie: int | None, jour: date) -> dict:
    """L'année en bouteilles. Sans année choisie : la dernière qui a des mouvements, sans dépasser aujourd'hui."""
    compte = comptables(journal)
    par_annee = {}
    for m in compte:
        par_annee.setdefault(int(m["date"][:4]), Counter())[m["mouvement"]] += m["nombre"]
    if not par_annee:
        return {"annees": []}
    choisie = choisie or max((a for a in par_annee if a <= jour.year), default=max(par_annee))
    dans = [m for m in compte if m["date"][:4] == f"{choisie:04}"]
    bues = [m for m in dans if m["mouvement"] == vins.SORTIE]
    cotees = [m for m in bues if m["w"] and m["w"]["valeur"] is not None]
    moments = Counter()
    for m in bues:
        moments[_moment(m)] += m["nombre"]
    types = Counter()
    for m in bues:
        types[_type(m)] += m["nombre"]
    colonnes, par_bouchon = _colonnes(bues)
    return {
        "annee": choisie,
        "en_cours": choisie == jour.year,
        "annees": [(a, par_annee[a][vins.SORTIE], par_annee[a][vins.ENTREE]) for a in sorted(par_annee, reverse=True)],
        "plus": max(c[vins.SORTIE] for c in par_annee.values()),
        "avant": max((a for a in par_annee if a < choisie), default=None),
        "apres": min((a for a in par_annee if a > choisie), default=None),
        "bues": _bouteilles(bues),
        "rentrees": _bouteilles(dans) - _bouteilles(bues),
        "ecart": _ecart(compte, choisie, jour),
        "colonnes": colonnes,
        "par_bouchon": par_bouchon,
        "types": [(i, t, types[t]) for i, t in enumerate(TYPES) if types[t]],
        "valeur": sum(m["nombre"] * m["w"]["valeur"] for m in cotees),
        "cotees": _bouteilles(cotees),
        "moments": moments,
        "jugees": moments.total() - moments[None],
        **_palmares(bues),
    }


def _parts(en_stock: list[dict], champ: str) -> list[tuple[str, int]]:
    """Bouteilles par valeur de `champ`, les plus nombreuses d'abord, sans valeur en dernier."""
    compte = Counter()
    for w in en_stock:
        compte[w[champ]] += w["quantite"]
    return sorted(compte.items(), key=lambda c: (not c[0], -c[1], c[0]))


def pile(types: list[tuple[str, int]]) -> dict:
    """Les bouteilles vues de dos, empilées sous une voûte de 300 de large : (x, y, type) du bas vers le haut."""
    total = sum(n for _, n in types)
    un = -(-total // MAX_PILE) or 1  # au-delà, un rond vaut plusieurs bouteilles
    fonds = [
        TYPES.index(t or INCONNU)
        for t, n in sorted(types, key=lambda c: TYPES.index(c[0] or INCONNU))
        for _ in range(-(-n // un))
    ]
    for large in range(12, 60):
        rayon, places = 280 / large / 2, []
        for rang in range(large):
            y = 176 - rayon - rang * rayon * math.sqrt(3)
            for i in range(large - rang % 2):
                x = 150 + (2 * i - (large - rang % 2 - 1)) * rayon
                if y > 150 or math.hypot(x - 150, y - 150) < 146 - rayon:
                    places.append((round(x, 1), round(y, 1)))
        if len(places) >= len(fonds):
            break
    if len(fonds) < large:  # une rangée à peine entamée se range au milieu
        places = [(round(150 + (2 * i - len(fonds) + 1) * rayon, 1), places[0][1]) for i in range(len(fonds))]
    return {"rayon": round(rayon * 0.9, 1), "ronds": [(*xy, t) for xy, t in zip(places, fonds, strict=False)], "un": un}


def cave(tous: list[dict], journal: list[dict], jour: date) -> dict:
    """L'inventaire d'aujourd'hui."""
    en_stock = [w for w in tous if w["quantite"] > 0]
    achetes = [w for w in en_stock if w["valeur"] is not None and w["prix_achat"] is not None]
    annees = [w["millesime"] for w in en_stock if w["millesime"]]
    debut = (jour - timedelta(days=365)).isoformat()
    sorties = [m for m in comptables(journal) if m["mouvement"] == vins.SORTIE]
    presses = [w for w in en_stock if w["statut"] in garde.URGENTS]
    types = _parts(en_stock, "couleur")
    return {
        "references": len(en_stock),
        "bouteilles": sum(w["quantite"] for w in en_stock),
        "premier": min(annees, default=None),
        "dernier": max(annees, default=None),
        "total": sum(w["total"] for w in en_stock),
        "cotees": sum(w["quantite"] for w in en_stock if w["valeur"] is not None),
        "payees": sum(w["quantite"] for w in achetes),
        "paye": sum(w["quantite"] * w["prix_achat"] for w in achetes),
        "vaut": sum(w["total"] for w in achetes),
        "bues": _bouteilles([m for m in sorties if debut < m["date"] <= jour.isoformat()]),
        # « À boire vite » va jusqu'à la fin de l'année prochaine
        "echeance": jour.year + 1,
        "presses": sorted(presses, key=lambda w: (w["garde_fin"], w["domaine"])),
        "types": [(TYPES.index(t or INCONNU), t, n) for t, n in types],
        "regions": _parts(en_stock, "region"),
        "pile": pile(types),
    }


def filtrer(journal: list[dict], q: str = "", sens: str = "", annee: int | None = None, mois: int | None = None):
    """Le journal réduit : chaque mot cherché doit se trouver dans le vin, son appellation ou le commentaire."""
    mots = garde.normaliser(q).split()

    def garder(m: dict) -> bool:
        w = m["w"] or {}
        champs = (m["vin"], str(m["millesime"] or ""), m["commentaire"], w.get("appellation", ""), w.get("region", ""))
        texte = garde.normaliser(" ".join(champs))
        jour = m["date"] or ""
        return (
            (not sens or m["mouvement"] == sens)
            and (annee is None or jour[:4] == f"{annee:04}")
            and (mois is None or jour[5:7] == f"{mois:02}")
            and all(mot in texte for mot in mots)
        )

    return [m for m in journal if garder(m)]
