"""Une cave qui débute : presque rien à l'écran, puis une page de plus à la fois."""

import re
from html import unescape

import pytest

from app import paliers
from tests.test_cave import vin


@pytest.fixture
def neuve(logged, conn, cave):
    conn.execute("UPDATE cellar SET pages = ''")
    return logged


def nav(html):
    """Les pages que montre la navigation, onglets puis vues."""
    liens = re.findall(r"<nav.*?</nav>", html, re.S)
    return set(re.findall(r'(?:href|hx-get)="([^"]+)"', "".join(liens)))


def annonce(html):
    trouve = re.search(r'<aside class="annonce".*?<h2>(.*?)</h2>', html, re.S)
    return trouve and unescape(trouve[1])


def remplir(conn, cave, n, quantite=1):
    return [vin(conn, cave, domaine=f"Mas {i}", quantite=quantite) for i in range(n)]


def test_cave_vide(neuve):
    page = neuve.get("/").text
    assert not nav(page) and page.count('class="btn') == 1 + page.count("btn-icone")
    assert nav(neuve.get("/profil").text) == {"/", "/profil"}


def test_une_page_a_la_fois(neuve, conn, cave):
    remplir(conn, cave, 3)
    page = neuve.get("/").text
    assert annonce(page) == "Ton code" and nav(page) == {"/", "/profil"} and 'type="search"' not in page
    neuve.post("/pages/code", headers={"HX-Request": "true"})
    page = neuve.get("/").text
    assert annonce(page) == "Le bouchon" and nav(page) == {"/", "/profil", "/partials/bouchon"}
    assert "Quoi ouvrir" not in neuve.get("/partials/bouchon").text
    page = neuve.get("/").text
    assert annonce(page) == "Conseil" and "/conseil" in nav(page)
    assert nav(neuve.get("/conseil").text) == {"/", "/profil", "/partials/bouchon", "/conseil"}
    page = neuve.get("/").text
    assert annonce(page) is None and "Quoi ouvrir" in neuve.get("/partials/bouchon").text


def test_la_premiere_bouteille_bue_ouvre_le_carnet(neuve, conn, cave):
    [w] = remplir(conn, cave, 1)
    neuve.post("/pages/code")
    assert "/carnet" not in nav(neuve.get("/").text)
    neuve.post(f"/vins/{w}/boire")
    assert annonce(neuve.get("/").text) == "Carnet"


def test_gros_import(neuve, conn, cave):
    remplir(conn, cave, 40, quantite=3)
    page = neuve.get("/").text
    assert 'type="search"' in page and annonce(page) == "Ton code" and "Afficher toutes les pages" in page
    vus = []
    while (nom := annonce(neuve.get("/").text)) and len(vus) < 20:
        vus.append(nom)
        neuve.post("/pages/" + next(p.cle for p in paliers.PAGES if p.nom == nom))
    assert vus == [p.nom for p in paliers.PAGES if p.compte != "bues"]
    neuve.post("/pages/tout")
    assert conn.execute("SELECT pages FROM cellar WHERE id = ?", (cave,)).fetchone()["pages"] == "*"
    assert "Toutes les pages" not in neuve.get("/profil").text


def test_une_page_pas_encore_arrivee_se_trouve_et_reste(neuve, conn, cave):
    remplir(conn, cave, 1)
    page = neuve.get("/profil").text
    for p in paliers.PAGES[1:]:
        assert f'"{p.url}"' in page, p.nom
        assert neuve.get(p.url).status_code == 200
    assert "À 12 bouteilles." in page and "À 5 bouteilles bues." in page and "À 1 bouteille bue." in page
    assert "/casiers" in nav(neuve.get("/").text)


def test_une_page_vue_reste_quand_la_cave_se_vide(neuve, conn, cave):
    remplir(conn, cave, 3)
    neuve.get("/conseil")
    conn.execute("DELETE FROM wine")
    assert "/conseil" in nav(neuve.get("/profil").text)


def test_les_adresses_annoncees_sont_celles_de_la_navigation(logged):
    """Déplacer une page dans base_app.html ou dans paliers.py ne doit pas la perdre."""
    urls = set().union(*(nav(logged.get(u).text) for u in ("/", "/conseil", "/carnet")))
    assert urls == {p.url for p in paliers.PAGES} | {"/"}


def test_page_inconnue(neuve):
    assert neuve.post("/pages/xyz").status_code == 404
