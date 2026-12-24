"""Les pistes ensemble dans un vrai navigateur : conseil, casiers, carnet et réseau coupé. Ignoré sans Chromium."""

import re

from app import casiers
from tests.test_cave import stock, vin
from tests.test_hors_ligne_navigateur import FILE_VIDE, attendre, entrer, page, serveur, sync_api  # noqa: F401

voir = sync_api.expect


def ranger(conn, cave, wine_id, rangee):
    racks = casiers.tous(conn, cave)
    champs = {"nom": "Mur", "rangees": 3, "colonnes": 6, "par_place": 1}
    rack = racks[0]["id"] if racks else casiers.creer(conn, cave, champs)
    casiers.ranger(conn, cave, wine_id, rack, rangee, 1, suite=True)


def places(conn, cave, wine_id):
    return casiers.dire(casiers.places(conn, cave).get(wine_id, []))


def test_du_conseil_au_carnet_puis_sans_reseau(page, serveur, conn, cave):  # noqa: F811
    a = vin(conn, cave, domaine="Domaine Joly", appellation="Morgon", millesime=2023, quantite=3)
    ranger(conn, cave, a, 1)
    entrer(page, serveur, conn, cave)

    page.get_by_role("link", name="Conseil").click()
    page.get_by_label("Qu'est-ce que tu manges ?").fill("charcuterie")
    page.get_by_role("button", name="Conseiller").click()
    voir(page.get_by_role("link", name="Mur A1, A2, A3")).to_be_visible()
    page.get_by_role("button", name="Boire").click()
    voir(page.get_by_text("Prise en Mur A3")).to_be_visible()
    assert places(conn, cave, a) == "Mur A1, A2"
    page.get_by_role("button", name="Annuler").click()
    voir(page.get_by_text("C'est annulé")).to_be_visible()
    assert stock(conn, a) == 3 and places(conn, cave, a) == "Mur A1, A2, A3"
    page.get_by_role("button", name="Fermer").click()
    page.get_by_role("button", name="Boire").click()
    page.get_by_role("link", name="Noter ce vin").click()
    voir(page.locator("[name=plat]")).to_have_value("la charcuterie")

    page.goto(serveur.url + "/conseil?q=charcuterie")
    attendre(page, "Attente.copie().then((c) => c.vins[0].quantite === 2)")
    serveur.couper()
    page.get_by_role("button", name="Boire").click()
    page.wait_for_url("**/hors-ligne#vin-*")
    voir(page.locator(".vin dl").get_by_text("Mur A1", exact=True)).to_be_visible()  # une seule reste : une seule place
    page.get_by_role("link", name="Cave").click()
    voir(page.get_by_text("Boire : Domaine Joly 2023")).to_be_visible()  # le geste a gardé le nom du vin
    serveur.lancer()
    page.get_by_role("button", name="Réessayer").click()
    attendre(page, FILE_VIDE)
    assert stock(conn, a) == 1 and places(conn, cave, a) == "Mur A1"


def test_repas_dont_la_reponse_se_perd(page, serveur, conn, cave):  # noqa: F811
    a = vin(conn, cave, domaine="Domaine Collin", appellation="Chablis", millesime=2023, quantite=6)
    ranger(conn, cave, a, 2)
    entrer(page, serveur, conn, cave)
    page.goto(serveur.url + "/repas?menu=Huîtres&convives=2")

    def perdre(route):  # le serveur a sorti les bouteilles, la page n'en sait rien
        route.fetch()
        route.abort()

    page.route("**/repas/sortir", perdre)
    sortir = page.get_by_role("button", name=re.compile("^Sortir"))
    sortir.click()
    voir(page.get_by_text("Pas de connexion")).to_be_visible()
    assert stock(conn, a) == 5
    page.unroute("**/repas/sortir")
    sortir.click()
    voir(page.get_by_text("Prise en Mur B6")).to_be_visible()
    assert stock(conn, a) == 5
    page.get_by_role("button", name="Annuler").click()
    voir(page.get_by_text("Les bouteilles sont revenues")).to_be_visible()
    assert stock(conn, a) == 6 and places(conn, cave, a) == "Mur B1, B2, B3, B4, B5, B6"
    page.get_by_role("button", name="Fermer").click()
    sortir.click()  # une nouvelle sortie voulue compte bien
    voir(page.get_by_text("Prise en Mur B6")).to_be_visible()
    assert stock(conn, a) == 5
