"""Une cave neuve n'a que sa liste ; les autres pages arrivent une à une, quand elles commencent à servir.

L'ordre d'arrivée est celui de PAGES. Une page arrivée reste, même si la cave se vide. Toutes s'ouvrent à tout moment
par leur adresse, et Profil liste celles qui ne sont pas encore là.
"""

import sqlite3
from typing import NamedTuple

from app import vins

TOUT = "*"  # cellar.pages d'une cave qui a tout : celles d'avant les paliers, ou « Tout afficher »
SIMPLE = 6  # vins : en dessous, ni recherche, ni filtres, ni totaux


class Page(NamedTuple):
    cle: str
    nom: str
    url: str
    phrase: str
    seuil: int
    compte: str  # « vins », « bouteilles » ou « bues »


PAGES = (
    Page("code", "Ton code", "/profil", "À garder : il rouvre la cave, ici ou sur un autre appareil.", 1, "vins"),
    Page(
        "bouchon", "Le bouchon", "/partials/bouchon", "Boire ou ajouter une bouteille, sur toutes les pages.", 2, "vins"
    ),
    Page("conseil", "Conseil", "/conseil", "Un plat, une envie : la bouteille à ouvrir.", 3, "vins"),
    Page("carnet", "Carnet", "/carnet", "Une note pour chaque vin bu.", 1, "bues"),
    Page("garde", "Garde", "/horizon", "Ce qu'il y a à boire, année par année.", 6, "vins"),
    Page("casiers", "Casiers", "/casiers", "La place de chaque bouteille.", 12, "bouteilles"),
    Page("inventaire", "Inventaire", "/bilan/cave", "La cave par type, par région, et sa valeur.", 10, "vins"),
    Page("repas", "Un repas", "/repas", "Un menu, un vin par plat.", 12, "vins"),
    Page("annee", "Année", "/bilan", "Les bouteilles bues, mois par mois.", 5, "bues"),
    Page("journal", "Journal", "/bilan/journal", "Chaque bouteille bue ou rentrée, à sa date.", 8, "bues"),
    Page("carte", "La carte", "/carte", "Une carte des vins, à montrer aux invités.", 15, "vins"),
    Page("aveugle", "À l'aveugle", "/aveugle", "Un vin de la cave à reconnaître.", 18, "vins"),
    Page("autres", "Autres", "/autres", "Rhum, bière, sirop : tout ce qui n'est pas du vin.", 20, "vins"),
)
CLES = {p.cle for p in PAGES}
UNITES = {"vins": "vin", "bouteilles": "bouteille", "bues": "bouteille bue"}


class Etat(NamedTuple):
    urls: frozenset[str]  # ce que montre la navigation
    neuve: Page | None  # la page qui vient d'arriver, annoncée une fois
    simple: bool
    tout: bool
    grande: bool = False


def condition(page: Page) -> str:
    s = "s" if page.seuil > 1 else ""
    return f"À {page.seuil} " + " ".join(mot + s for mot in UNITES[page.compte].split())


def etat(conn: sqlite3.Connection, cave: int, chemin: str = "") -> Etat:
    """Ce que la cave montre. Ouvrir une page (chemin) la garde ; la suivante attend l'écran d'après."""
    vues = _vues(conn, cave)
    if TOUT in vues:
        return Etat(frozenset(p.url for p in PAGES), None, simple=False, tout=True)
    comptes = _comptes(conn, cave)
    neuve = next((p for p in PAGES if p.cle not in vues and comptes[p.compte] >= p.seuil), None)
    ouverte = next((p for p in PAGES if p.url == chemin and p.cle not in vues and p.cle != "code"), None)
    if ouverte:
        voir(conn, cave, ouverte.cle)
    urls = {p.url for p in PAGES if p.cle in vues or p in (neuve, ouverte)}
    nb = comptes["vins"]
    return Etat(frozenset(urls), neuve, simple=nb < SIMPLE, tout=False, grande=nb >= PAGES[-1].seuil)


def voir(conn: sqlite3.Connection, cave: int, cle: str) -> None:
    vues = _vues(conn, cave) | {cle}
    pages = TOUT if TOUT in vues or vues >= CLES else " ".join(sorted(vues))
    conn.execute("UPDATE cellar SET pages = ? WHERE id = ?", (pages, cave))


def a_venir(conn: sqlite3.Connection, cave: int) -> list[Page]:
    vues = _vues(conn, cave)
    return [] if TOUT in vues else [p for p in PAGES if p.cle not in vues | {"code"}]


def _vues(conn: sqlite3.Connection, cave: int) -> set[str]:
    return set(conn.execute("SELECT pages FROM cellar WHERE id = ?", (cave,)).fetchone()["pages"].split())


def _comptes(conn: sqlite3.Connection, cave: int) -> sqlite3.Row:
    return conn.execute(
        "SELECT count(*) AS vins, coalesce(sum(quantite), 0) AS bouteilles,"
        " (SELECT coalesce(sum(nombre), 0) FROM movement WHERE cellar_id = ?1 AND mouvement = ?2) AS bues"
        " FROM wine WHERE cellar_id = ?1",
        (cave, vins.SORTIE),
    ).fetchone()
