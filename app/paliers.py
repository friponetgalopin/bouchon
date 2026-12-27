"""Une cave neuve n'a que sa liste ; les autres pages arrivent une à une, quand elles commencent à servir.

L'ordre d'arrivée est celui de PAGES. Une page arrivée reste, même si la cave se vide. Toutes s'ouvrent à tout moment
par leur adresse, et Profil liste celles qui ne sont pas encore là.
"""

import sqlite3
from typing import NamedTuple

from app import vins

TOUT = "*"  # cellar.pages d'une cave qui a tout : celles d'avant les paliers, ou « Tout afficher »
SIMPLE = 6  # vins : en dessous, ni recherche, ni filtres, ni totaux
GRANDE = 20  # vins : une cave importée d'un coup peut tout afficher sans attendre les annonces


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
    Page("bues", "Bues", "/carnet", "Les bouteilles bues, avec leur note.", 1, "bues"),
    Page("casiers", "Casiers", "/casiers", "La place de chaque bouteille.", 12, "bouteilles"),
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
    # Le bouchon n'attend pas son annonce : après un import, c'est le seul « Ajouter » d'un téléphone.
    sans_attendre = {p for p in PAGES if p.cle == "bouchon" and comptes[p.compte] >= p.seuil}
    urls = {p.url for p in PAGES if p.cle in vues or p in {neuve, ouverte} | sans_attendre}
    nb = comptes["vins"]
    return Etat(frozenset(urls), neuve, simple=nb < SIMPLE, tout=False, grande=nb >= GRANDE)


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
