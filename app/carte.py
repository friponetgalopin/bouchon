"""La carte des vins : ce qu'on montre aux invités, rangé comme au restaurant.

Le choix est automatique (en stock et bon à boire), sauf ce qui est mis ou retiré à la main.
composer() est la seule porte vers les invités : elle recopie des champs choisis, jamais une ligne de la base.
"""

import secrets
import sqlite3
from datetime import date
from functools import cache
from itertools import groupby

from app import appellations, garde, vins

TITRE = "Carte des vins"
MAX = {"titre": 60, "sous_titre": 80, "mot": 140}
# Dans l'ordre du service : (type de vin, titre, suffixe de classe CSS et ancre).
SECTIONS = (
    ("bulles", "Bulles", "bulles"),
    ("blanc", "Blancs", "blanc"),
    ("rosé", "Rosés", "rose"),
    ("rouge", "Rouges", "rouge"),
    ("doux", "Doux", "doux"),
    ("", "Autres vins", "autre"),
)
RANG_TYPE = {type_: i for i, (type_, _, _) in enumerate(SECTIONS)}


@cache
def _rang_region() -> dict[str, int]:
    """L'ordre des régions est celui d'appellations.txt."""
    regions = dict.fromkeys(garde.normaliser(a.region) for a in appellations._index().values())
    return {r: i for i, r in enumerate(regions)}


def _ordre(w: dict) -> tuple:
    region = garde.normaliser(w["region"])
    return (
        RANG_TYPE.get(w["couleur"], RANG_TYPE[""]),
        not region,
        _rang_region().get(region, 999),
        region,
        *(garde.normaliser(w[c]) for c in ("appellation", "domaine", "cuvee")),
        w["millesime"] or 0,
    )


def _cle(w) -> str:
    domaine, cuvee, millesime = garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"])
    return f"{domaine}|{cuvee}|{millesime or ''}"


def raison(w: dict) -> str:
    """Pourquoi ce vin n'est pas proposé d'office ; vide s'il l'est."""
    if w["etoile"]:
        return "Exceptionnel, gardé pour toi"
    if w["statut"] in ("Trop jeune", "Passé"):
        return garde.phrase(w["statut"], w["garde_debut"], w["garde_fin"], w["estimee"])
    return ""


def reglages(conn: sqlite3.Connection, cellar_id: int) -> dict:
    row = conn.execute("SELECT * FROM carte WHERE cellar_id = ?", (cellar_id,)).fetchone()
    return dict(row) if row else {"titre": "", "sous_titre": "", "decrire": 1, "jeton": None}


def personnalisee(conn: sqlite3.Connection, cellar_id: int) -> bool:
    r = reglages(conn, cellar_id)
    return bool(r["titre"] or r["sous_titre"] or not r["decrire"])


def regler(conn: sqlite3.Connection, cellar_id: int, **champs) -> None:
    """regler(conn, cave, titre=…, jeton=…) : seulement les colonnes de la table carte."""
    conn.execute("INSERT OR IGNORE INTO carte(cellar_id) VALUES (?)", (cellar_id,))
    for champ in ("titre", "sous_titre", "decrire", "jeton"):
        if champ in champs:
            conn.execute(f"UPDATE carte SET {champ} = ? WHERE cellar_id = ?", (champs[champ], cellar_id))


def partager(conn: sqlite3.Connection, cellar_id: int) -> None:
    """Un lien déjà donné reste le même ; après un arrêt, c'en est un nouveau."""
    if not reglages(conn, cellar_id)["jeton"]:
        regler(conn, cellar_id, jeton=secrets.token_urlsafe(16))


def cave_du_lien(conn: sqlite3.Connection, jeton: str) -> int | None:
    row = conn.execute("SELECT cellar_id FROM carte WHERE jeton = ?", (jeton,)).fetchone()
    return row["cellar_id"] if row else None


def lignes(conn: sqlite3.Connection, cellar_id: int, jour: date) -> list[dict]:
    """Les vins en stock dans l'ordre de la carte, avec « sur » (sur la carte ou non), raison, choix et mot."""
    par_id, orphelins = {}, {}
    for r in conn.execute("SELECT * FROM carte_vin WHERE cellar_id = ? ORDER BY id", (cellar_id,)):
        if r["wine_id"] is None:
            orphelins[r["cle"]] = r
        else:
            par_id[r["wine_id"]] = r
    resultat = []
    for w in vins.tous(conn, cellar_id, jour):
        if not w["quantite"]:
            continue
        note = par_id.get(w["id"]) or orphelins.get(_cle(w))
        w["choix"], w["mot"] = (note["choix"], note["mot"]) if note else ("", "")
        w["raison"] = raison(w)
        w["sur"] = w["choix"] == "oui" or (not w["choix"] and not w["raison"])
        resultat.append(w)
    return sorted(resultat, key=_ordre)


def _noter(conn: sqlite3.Connection, cellar_id: int, w: dict, choix: str, mot: str) -> None:
    conn.execute(
        "INSERT INTO carte_vin(cellar_id, wine_id, cle, choix, mot) VALUES (?, ?, ?, ?, ?)"
        " ON CONFLICT(wine_id) DO UPDATE SET cle = excluded.cle, choix = excluded.choix, mot = excluded.mot",
        (cellar_id, w["id"], _cle(w), choix, mot),
    )


def choisir(conn: sqlite3.Connection, cellar_id: int, w: dict, sur: bool) -> None:
    """Un vin retiré à la main le reste ; un vin remis suit de nouveau l'automatique s'il y serait d'office."""
    choix = "non" if not sur else "oui" if w["raison"] else ""
    _noter(conn, cellar_id, w, choix, w["mot"])


def ecrire_mot(conn: sqlite3.Connection, cellar_id: int, w: dict, mot: str) -> None:
    _noter(conn, cellar_id, w, w["choix"], mot)


def tout_automatique(conn: sqlite3.Connection, cellar_id: int) -> None:
    """Oublie les choix faits à la main ; les mots restent."""
    conn.execute("UPDATE carte_vin SET choix = '' WHERE cellar_id = ?", (cellar_id,))


def pour_export(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """Les réglages, puis les vins choisis ou commentés à la main. Le lien des invités n'en sort pas."""
    r = reglages(conn, cellar_id)
    resultat = [{"titre": r["titre"], "sous_titre": r["sous_titre"], "decrire": "oui" if r["decrire"] else "non"}]
    for v in conn.execute(
        "SELECT v.cle, v.choix, v.mot, w.id, w.domaine, w.cuvee, w.millesime FROM carte_vin v"
        " LEFT JOIN wine w ON w.id = v.wine_id WHERE v.cellar_id = ? AND (v.choix != '' OR v.mot != '') ORDER BY v.id",
        (cellar_id,),
    ):
        vin = dict(v)
        if v["id"] is None:  # plus en cave : il ne reste que sa clé
            reste, millesime = v["cle"].rsplit("|", 1)
            domaine, cuvee = reste.split("|", 1)
            vin |= {"domaine": domaine, "cuvee": cuvee, "millesime": int(millesime) if millesime else None}
        resultat.append(vin)
    return resultat


def remplacer(conn: sqlite3.Connection, cellar_id: int, lignes_: list[dict]) -> None:
    """La carte d'un fichier importé. Un lien déjà donné aux invités reste le même."""
    r = next((x for x in lignes_ if x["decrire"]), {"titre": "", "sous_titre": "", "decrire": "oui"})
    regler(conn, cellar_id, titre=r["titre"], sous_titre=r["sous_titre"], decrire=int(r["decrire"] == "oui"))
    conn.execute("DELETE FROM carte_vin WHERE cellar_id = ?", (cellar_id,))
    choisis = [x for x in lignes_ if not x["decrire"] and (x["choix"] or x["mot"])]
    # Deux lignes pour le même vin : « non » est écrit en dernier et l'emporte, un vin gardé pour soi le reste.
    for x in sorted(choisis, key=lambda x: x["choix"] == "non"):
        conn.execute(
            "INSERT INTO carte_vin(cellar_id, cle, choix, mot) VALUES (?, ?, ?, ?)",
            (cellar_id, _cle(x), x["choix"], x["mot"]),
        )


def relier(conn: sqlite3.Connection, cellar_id: int) -> None:
    """Après un import, un choix retrouve son vin : sans ce lien, renommer le vin l'oublierait."""
    par_cle: dict[str, list[int]] = {}
    for w in conn.execute("SELECT * FROM wine WHERE cellar_id = ?", (cellar_id,)):
        par_cle.setdefault(_cle(w), []).append(w["id"])
    seuls = conn.execute(
        "SELECT max(id) AS id, cle FROM carte_vin WHERE cellar_id = ? AND wine_id IS NULL GROUP BY cle", (cellar_id,)
    ).fetchall()
    for v in seuls:
        if len(ids := par_cle.get(v["cle"], [])) == 1:
            conn.execute("UPDATE OR IGNORE carte_vin SET wine_id = ? WHERE id = ?", (ids[0], v["id"]))


def par_section(vins_: list[dict]) -> list[tuple[str, str, list[dict]]]:
    """(titre, classe, vins) pour chaque type présent. vins_ est déjà dans l'ordre de la carte."""
    groupes = groupby(vins_, key=lambda w: RANG_TYPE.get(w["couleur"], RANG_TYPE[""]))
    return [(SECTIONS[rang][1], SECTIONS[rang][2], list(g)) for rang, g in groupes]


def _entree(bouteilles: list[dict], decrire: bool) -> dict:
    """Une ligne de la carte : un même vin en plusieurs millésimes n'en fait qu'une."""
    w = bouteilles[0]
    noms = [n for n in (w["domaine"], w["cuvee"]) if n] or [w["appellation"] or "Vin sans étiquette"]
    annees = list(dict.fromkeys(b["millesime"] for b in bouteilles if b["millesime"]))
    mots = [
        f"{b['millesime']} : {b['mot']}" if len(annees) > 1 and b["millesime"] else b["mot"]
        for b in bouteilles
        if b["mot"]
    ]
    gout = w["profil"]["gout"] if decrire and w["profil"] else ""
    return {
        "nom": noms[0],
        "cuvee": noms[1] if len(noms) > 1 else "",
        "appellation": w["appellation"] if noms[0] != w["appellation"] else "",
        "annees": annees,
        "textes": mots or ([gout] if gout else []),
        "derniere": sum(b["quantite"] for b in bouteilles) == 1,
    }


def composer(lignes_: list[dict], decrire: bool) -> list[dict]:
    """La carte prête à afficher. Ni prix, ni quantité, ni note personnelle, ni identifiant n'en sort."""

    def meme_vin(w):
        return [garde.normaliser(w[c]) for c in ("appellation", "domaine", "cuvee")]

    sections = []
    for titre, classe, groupe in par_section([w for w in lignes_ if w["sur"]]):
        regions = []
        for _, de_region in groupby(groupe, key=lambda w: garde.normaliser(w["region"])):
            de_region = list(de_region)
            entrees = [_entree(list(g), decrire) for _, g in groupby(de_region, key=meme_vin)]
            regions.append({"nom": de_region[0]["region"], "vins": entrees})
        sections.append({"titre": titre, "classe": classe, "regions": regions})
    return sections
