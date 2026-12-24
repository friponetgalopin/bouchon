"""À l'aveugle : fabriquer les questions d'après la cave, suivre une partie, compter les points. Sans HTTP.

Cépages et goût viennent de l'appellation, pas de la bouteille. Une question n'est donc posée que si aucun mauvais
choix ne pourrait être défendu, et elle est sautée quand il n'en reste pas.
"""

import json
import sqlite3
from collections import Counter
from datetime import date
from functools import cache
from random import Random

from app import appellations, garde

THEMES = {
    "cepage": ("Cépages", "Quel cépage domine ?"),
    "region": ("Régions", "De quelle région vient ce vin ?"),
    "bouteille": ("Bouteilles", "Quelle bouteille est-ce ?"),
    "millesime": ("Millésimes", "De quel millésime ?"),
}
SEUL, TABLE = "seul", "table"
BOUTEILLES, MINIMUM, MAUVAIS_CHOIX, JOUEURS_MAX = 5, 3, 3, 8
FOURRE_TOUT = {"Autres régions de France", "Reste du monde"}  # ni une bonne ni une mauvaise réponse
MEMES_CEPAGES = [
    {"mourvedre", "monastrell"},
    {"sangiovese", "niellucciu"},
    {"tempranillo", "aragonez", "tinta roriz"},
    {"macabeu", "viura"},
    {"albarino", "alvarinho"},
    {"fer servadou", "braucol", "pinenc"},
]


class PartieImpossible(ValueError):
    """Message destiné à l'utilisateur."""


# ——— ce qu'on sait d'un vin ———


def _cepages(profil: dict) -> list[str]:
    noms = (c.strip() for c in profil["cepages"].split(","))
    return [c for c in noms if not c.startswith("cépages")]  # « cépages locaux » n'est pas une réponse


def fiches(vins: list[dict]) -> list[dict]:
    """Les vins en stock dont l'appellation et le type sont connus : les seuls qu'on peut faire deviner."""
    return [
        {
            "wine_id": w["id"],
            "domaine": w["domaine"],
            "cuvee": w["cuvee"],
            "appellation": w["appellation"],
            "millesime": w["millesime"],
            "region": appellations.trouver(w["appellation"]).region,
            "type": w["profil"]["type"],
            "gout": w["profil"]["gout"],
            "cepages": _cepages(w["profil"]),
        }
        for w in vins
        if w["quantite"] > 0 and w["domaine"] and w["profil"]
    ]


def cle(f: dict) -> tuple:
    return garde.cle_vin(f["domaine"], f["cuvee"], f["millesime"])


@cache
def _reperes(type_: str) -> list[tuple[str, str, list[str]]]:
    """Région, goût et cépages de chaque appellation qui fait ce type de vin."""
    connues = (appellations.trouver(nom) for nom in appellations.noms())
    return [(a.region, p["gout"], _cepages(p)) for a in connues if (p := a.profils.get(type_))]


# ——— questions ———


def _confondus(a: str, b: str) -> bool:
    """« cabernet » et « cabernet sauvignon », ou deux noms du même cépage."""
    a, b = garde.normaliser(a), garde.normaliser(b)
    return f"{a} ".startswith(f"{b} ") or f"{b} ".startswith(f"{a} ") or any({a, b} <= noms for noms in MEMES_CEPAGES)


def _question(theme: str, juste: str, viviers: list[list[str]], exclus: set[str], r: Random) -> dict | None:
    """Trois mauvais choix au plus, pris dans le premier vivier puis dans les suivants."""
    faux = []
    for vivier in viviers:
        for c in r.sample(vivier, len(vivier)):
            if len(faux) < MAUVAIS_CHOIX and not any(_confondus(c, x) for x in (juste, *exclus, *faux)):
                faux.append(c)
    if not faux:
        return None
    choix = r.sample([juste, *faux], len(faux) + 1)
    return {"theme": theme, "choix": choix, "juste": choix.index(juste)}


def _cepage(f: dict, cave: list[dict], annee: int, r: Random) -> dict | None:
    if not f["cepages"]:
        return None
    reperes = _reperes(f["type"])
    exclus = {c for _, gout, cepages in reperes if gout == f["gout"] for c in cepages} | set(f["cepages"])
    en_cave = [g["cepages"][0] for g in cave if g["type"] == f["type"] and g["cepages"]]
    courants = [c for c, _ in Counter(cepages[0] for *_, cepages in reperes if cepages).most_common(10)]
    return _question("cepage", f["cepages"][0], [en_cave, courants], exclus, r)


def _region(f: dict, cave: list[dict], annee: int, r: Random) -> dict | None:
    if f["region"] in FOURRE_TOUT:
        return None
    reperes = _reperes(f["type"])
    exclus = FOURRE_TOUT | {
        region for region, gout, cepages in reperes if gout == f["gout"] and cepages[:1] == f["cepages"][:1]
    }
    en_cave = [g["region"] for g in cave if g["type"] == f["type"]]
    return _question("region", f["region"], [en_cave, sorted({region for region, *_ in reperes})], exclus, r)


def _nom(f: dict) -> str:
    return f"{garde.libelle(f['domaine'], f['cuvee'])}, {f['appellation']}"


def _bouteille(f: dict, cave: list[dict], annee: int, r: Random) -> dict | None:
    def indices(g: dict) -> tuple:
        return g["region"], g["gout"], g["cepages"]

    autres = [g for g in cave if g["type"] == f["type"] and indices(g) != indices(f)]
    voisins = [_nom(g) for g in autres if g["region"] == f["region"]]
    return _question("bouteille", _nom(f), [voisins, [_nom(g) for g in autres]], set(), r)


def _millesime(f: dict, cave: list[dict], annee: int, r: Random) -> dict | None:
    m = f["millesime"]
    if not m:
        return None
    aussi = {g["millesime"] for g in cave if cle(g)[:2] == cle(f)[:2]}  # le même vin dans une autre année
    possibles = [a for a in range(m - 6, min(m + 6, annee) + 1) if a not in aussi]
    choix = sorted([m, *r.sample(possibles, min(MAUVAIS_CHOIX, len(possibles)))])
    return {"theme": "millesime", "choix": choix, "juste": choix.index(m)} if len(choix) > 1 else None


def manche(f: dict, cave: list[dict], annee: int, r: Random) -> dict | None:
    """Une bouteille et ses questions, dans l'ordre où l'on déduit."""
    questions = [q for faire in (_cepage, _region, _bouteille, _millesime) if (q := faire(f, cave, annee, r))]
    return f | {"questions": questions} if questions else None


# ——— parties ———


def _creer(conn: sqlite3.Connection, cave: int, mode: str, jour: date, manches: list[dict], joueurs: list[str]) -> int:
    donnees = {"joueurs": joueurs, "manches": manches, "reponses": [[] for _ in joueurs]}
    conn.execute("DELETE FROM partie WHERE cellar_id = ? AND mode = ? AND finie = 0", (cave, mode))
    return conn.execute(
        "INSERT INTO partie(cellar_id, mode, date, donnees) VALUES (?, ?, ?, ?)",
        (cave, mode, jour.isoformat(), json.dumps(donnees, ensure_ascii=False)),
    ).lastrowid


def jouer_seul(conn: sqlite3.Connection, cave: int, vins: list[dict], jour: date, r: Random) -> int:
    """Cinq bouteilles au hasard ; celles jamais vues ou ratées la dernière fois sortent plus souvent."""
    en_cave = fiches(vins)
    if len(en_cave) < MINIMUM:
        raise PartieImpossible(f"Il faut au moins {MINIMUM} vins dont l'appellation est reconnue.")
    ratees = _part_ratee(parties(conn, cave, SEUL))
    ordre = sorted(en_cave, key=lambda f: r.random() ** (1 / (1 + 2 * ratees.get(cle(f), 1))), reverse=True)
    manches = []
    for f in ordre:
        if len(manches) < BOUTEILLES and (m := manche(f, en_cave, jour.year, r)):
            manches.append(m)
    if not manches:
        raise PartieImpossible("Tes vins se ressemblent trop pour en tirer des questions. Ajoute des millésimes.")
    return _creer(conn, cave, SEUL, jour, manches, [""])


def jouer_a_table(
    conn: sqlite3.Connection, cave: int, vins: list[dict], jour: date, wine_id: int, noms: str, r: Random
) -> int:
    en_cave = fiches(vins)
    choisie = next((f for f in en_cave if f["wine_id"] == wine_id), None)
    if not choisie:
        raise PartieImpossible("Choisis une bouteille de la liste.")
    joueurs = [n.strip()[:20] for n in noms.split(",") if n.strip()]
    if len(joueurs) > JOUEURS_MAX:
        raise PartieImpossible(f"{JOUEURS_MAX} personnes au plus : tu en as écrit {len(joueurs)}.")
    m = manche(choisie, en_cave, jour.year, r)
    if not m:
        raise PartieImpossible("Pas assez d'informations sur cette bouteille. Ajoute son millésime, ou change de vin.")
    return _creer(conn, cave, TABLE, jour, [m], joueurs or [""])


def _lire(row: sqlite3.Row) -> dict:
    return dict(row) | json.loads(row["donnees"])


def une(conn: sqlite3.Connection, cave: int, partie_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM partie WHERE id = ? AND cellar_id = ?", (partie_id, cave)).fetchone()
    return _lire(row) if row else None


def parties(conn: sqlite3.Connection, cave: int, mode: str, finies: bool = True) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM partie WHERE cellar_id = ? AND mode = ? AND finie = ? ORDER BY id DESC LIMIT 50",
        (cave, mode, int(finies)),
    )
    return [_lire(row) for row in rows]


def questions(p: dict) -> list[tuple[dict, dict]]:
    return [(m, q) for m in p["manches"] for q in m["questions"]]


def tour(p: dict) -> tuple[int, int] | None:
    """Qui joue et à quelle question ; None quand tout le monde a répondu."""
    total = len(questions(p))
    return next(((j, len(r)) for j, r in enumerate(p["reponses"]) if len(r) < total), None)


def _ecrire(conn: sqlite3.Connection, p: dict) -> None:
    donnees = json.dumps({c: p[c] for c in ("joueurs", "manches", "reponses")}, ensure_ascii=False)
    conn.execute("UPDATE partie SET donnees = ?, finie = ? WHERE id = ?", (donnees, int(tour(p) is None), p["id"]))


def repondre(conn: sqlite3.Connection, p: dict, joueur: int, rang: int, choix: int) -> bool:
    """À appeler dans une transaction. Un double envoi ou une page périmée ne compte pas : False."""
    if tour(p) != (joueur, rang) or not 0 <= choix < len(questions(p)[rang][1]["choix"]):
        return False
    p["reponses"][joueur].append(choix)
    _ecrire(conn, p)
    return True


def revenir(conn: sqlite3.Connection, p: dict, joueur: int, rang: int) -> None:
    """À table, corriger sa réponse précédente. Seul, la bonne réponse a déjà été montrée."""
    if p["mode"] == TABLE and rang > 0 and tour(p) == (joueur, rang):
        p["reponses"][joueur].pop()
        _ecrire(conn, p)


def effacer(conn: sqlite3.Connection, cave: int) -> None:
    conn.execute("DELETE FROM partie WHERE cellar_id = ?", (cave,))


# ——— résultats ———


def _majuscule(choix: str | int) -> str:
    return str(choix)[:1].upper() + str(choix)[1:]


def corriger(p: dict, joueur: int = 0) -> list[dict]:
    """Par bouteille, ce que ce joueur a trouvé ou raté."""
    reponses = iter(p["reponses"][joueur])
    bilan = []
    for m in p["manches"]:
        lignes = []
        for q, choix in zip(m["questions"], reponses, strict=False):
            juste = choix == q["juste"]
            dit, vrai = (_majuscule(q["choix"][i]) for i in (choix, q["juste"]))
            lignes.append({"theme": q["theme"], "juste": juste, "dit": dit, "vrai": vrai})
        bilan.append({"vin": m, "lignes": lignes, "points": sum(x["juste"] for x in lignes)})
    return bilan


def points(p: dict, joueur: int = 0) -> int:
    return sum(b["points"] for b in corriger(p, joueur))


def classement(p: dict) -> list[dict]:
    joueurs = [
        {"nom": nom, "points": points(p, j), "lignes": corriger(p, j)[0]["lignes"]}
        for j, nom in enumerate(p["joueurs"])
    ]
    return sorted(joueurs, key=lambda x: -x["points"])


def par_theme(finies: list[dict]) -> list[tuple[str, int, int]]:
    """Titre du thème, réponses justes, réponses données."""
    lignes = [x for p in finies for b in corriger(p) for x in b["lignes"]]
    comptes = Counter(x["theme"] for x in lignes)
    justes = Counter(x["theme"] for x in lignes if x["juste"])
    return [(titre, justes[t], comptes[t]) for t, (titre, _) in THEMES.items() if comptes[t]]


def _part_ratee(finies: list[dict]) -> dict[tuple, float]:
    """Pour chaque vin déjà vu, la part de réponses fausses à sa dernière apparition."""
    ratees = {}
    for p in reversed(finies):  # de la plus ancienne à la plus récente
        for b in corriger(p):
            ratees[cle(b["vin"])] = 1 - b["points"] / len(b["lignes"])
    return ratees
