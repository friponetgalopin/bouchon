"""La cave garnie : propre à chaque visiteur, sans effet sur la sienne, effacée ensuite."""

from datetime import date

import pytest

from app import acces, casiers, connus, degustation, garde, vins, visite
from tests.test_cave import vin

PAGES = ("/", "/casiers", "/horizon", "/bilan/cave", "/autres", "/conseil?q=gigot", "/repas", "/carte", "/aveugle")
PAGES += ("/carnet", "/bilan", "/bilan/journal", "/profil")


def visites(conn):
    return [r["id"] for r in conn.execute("SELECT id FROM cellar WHERE visite ORDER BY id")]


def test_visiter_depuis_la_porte(client, conn, cave):
    r = client.post("/visite")
    assert "Château Haut-Marelle" in r.text and "Créer ma cave" in r.text and "Quitter" in r.text
    for page in PAGES:
        r = client.get(page)
        assert r.status_code == 200 and "Cave de visite" in r.text and "data-cave-vide" not in r.text, page
        assert "hors_ligne.js" not in r.text and "visite-" not in r.text, page
    client.post("/visite")  # la même, pas une de plus
    assert len(visites(conn)) == 1
    code = conn.execute("SELECT code FROM cellar WHERE visite").fetchone()["code"]
    assert client.post("/code", data={"code": code}).status_code == 400
    r = client.post("/visite/quitter")
    assert "Le code de ta cave" in r.text


def test_prise_en_main_et_page_remplie(logged, conn, cave):
    assert "Commencer" in logged.get("/").text  # proposée d'abord à qui vient de créer sa cave
    r = logged.post("/visite", data={"guide": "1", "next": "/horizon"}, follow_redirects=False)
    assert r.headers["location"] == "/" and r.cookies["guide"] == "0"
    assert "Toucher le bouchon" in logged.get("/").text
    logged.post("/visite/quitter")
    for page in ("/horizon", "/bilan/cave", "/carte", "/repas", "/aveugle", "/casiers", "/bilan", "/bilan/journal"):
        assert f'value="{page}"' in logged.get(page).text, page
    r = logged.post("/visite", data={"next": "/horizon"})
    assert r.url.path == "/horizon" and "guide" not in logged.cookies
    r = logged.post("/visite", data={"next": "//exemple.fr"}, follow_redirects=False)
    assert r.headers["location"] == "/"
    logged.post("/visite/quitter")
    logged.cookies.set("guide", "fait")
    assert "Commencer" not in logged.get("/").text and "Reprendre la prise en main" in logged.get("/").text


def test_la_visite_ne_touche_pas_a_sa_cave(logged, conn, cave):
    mien = vin(conn, cave, domaine="Le mien", quantite=3)
    r = logged.post("/visite")
    assert "Le mien" not in r.text and "Revenir à ma cave" in r.text
    assert logged.get(f"/vins/{mien}").status_code == 404
    assert "Le mien" in logged.get("/api/hors-ligne").text  # le téléphone garde la vraie cave
    fichier = {"fichier": ("c.csv", b"Domaine,Quantite\nNeuf,1\n")}
    assert logged.post("/donnees/import", files=fichier).status_code == 409
    assert logged.post("/profil/code").status_code == logged.post("/profil/nom", data={"nom": "X"}).status_code == 409
    assert "Le mien" in logged.post("/visite/quitter").text


def test_creer_sa_cave_termine_la_visite(client, conn):
    client.post("/visite")
    r = client.post("/nouvelle-cave", data={"nom": "Chez moi"})
    assert "Chez moi" in r.text and "Cave de visite" not in r.text and "Première bouteille" in r.text


def test_un_cookie_n_ouvre_que_son_genre_de_cave(client, conn, cave):
    client.post("/visite")
    visitee = acces.cookie_value(conn, visites(conn)[0])
    assert acces.cellar_from_cookie(conn, visitee) is None
    assert acces.cellar_from_cookie(conn, acces.cookie_value(conn, cave), visite=True) is None


def test_les_visites_s_effacent(client, conn, cave, monkeypatch):
    vin(conn, cave, domaine="Le mien")
    client.post("/visite")
    premiere = visites(conn)[0]
    conn.execute("UPDATE cellar SET created_at = datetime('now', '-25 hours')")  # la vraie cave aussi : elle reste
    client.cookies.clear()
    client.post("/visite")
    assert premiere not in visites(conn) and len(visites(conn)) == 1
    assert not conn.execute("SELECT 1 FROM slot WHERE cellar_id = ?", (premiere,)).fetchone()
    assert [w["domaine"] for w in vins.tous(conn, cave, garde.today())] == ["Le mien"]
    monkeypatch.setattr(acces, "MAX_VISITES", 2)
    for _ in range(3):
        client.cookies.clear()
        client.post("/visite")
    assert len(visites(conn)) == 2
    client.cookies.clear()
    assert client.post("/visite").status_code == 429


@pytest.mark.parametrize("jour", [date(2026, 12, 27), date(2027, 1, 2), date(2031, 6, 15)])
def test_la_cave_garnie_montre_tout(conn, cave, jour):
    visite.remplir(conn, cave, jour)
    tous = casiers.situer(conn, cave, vins.tous(conn, cave, jour))
    assert all(w["profil"] and w["garde_fin"] and not w["a_ranger"] for w in tous)
    assert [t for t, _ in vins.par_urgence(tous)] == ["À ouvrir maintenant", "Prêtes à boire", "À laisser dormir"]
    assert len(degustation.toutes(conn, cave)) >= 4


def test_domaines_inventes():
    """Un prix ou une note inventés ne doivent pas tomber sur un vrai domaine."""

    def nu(domaine):  # « Château X » et « X » sont le même
        return connus.TITRES.sub("", connus.cle(domaine))

    vrais = {nu(v.split("\t")[0]) for v in connus.tous()[2]}
    assert not [domaine for domaine, *_ in visite.VINS if nu(domaine) in vrais]
