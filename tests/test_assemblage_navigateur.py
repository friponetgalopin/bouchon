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
    page.get_by_label("Au menu").fill("charcuterie")
    page.get_by_role("button", name="Chercher en cave").click()
    voir(page.get_by_role("link", name="Mur A1, A2, A3")).to_be_visible()
    page.get_by_role("button", name="Boire").click()
    voir(page.get_by_text("Prise en Mur A3")).to_be_visible()
    assert places(conn, cave, a) == "Mur A1, A2"
    page.get_by_role("button", name="Annuler").click()
    voir(page.get_by_role("heading", name="Annulé")).to_be_visible()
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
    voir(page.get_by_text("Pas de réseau.")).to_be_visible()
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


def test_une_cave_qui_debute(page, serveur, conn):  # noqa: F811
    page.goto(serveur.url)
    page.get_by_role("button", name="Créer ma cave").click()
    voir(page.get_by_role("heading", name="Ma cave")).to_be_visible()
    voir(page.locator("nav")).to_have_count(0)
    page.get_by_role("button", name="Ajouter un vin").click()
    for i in range(3):
        page.locator("[name=domaine]").fill(f"Mas {i}")
        page.get_by_role("button", name="Enregistrer", exact=True).click()
        voir(page.get_by_role("heading", name="Vin ajouté")).to_be_visible()
        if i < 2:
            page.get_by_role("button", name="Un autre vin").click()
    page.get_by_role("button", name="Fermer").click()
    annonce = page.get_by_role("complementary", name="Nouveau")
    voir(annonce.get_by_role("heading", name="Ton code")).to_be_visible()  # la page s'est rechargée seule
    annonce.get_by_role("button", name="C'est noté").click()
    voir(annonce).to_have_count(0)
    page.reload()
    annonce.get_by_role("button", name="Ouvrir").click()
    voir(page.locator(".gestes")).to_be_visible()
    voir(page.get_by_role("link", name="Quoi ouvrir ?")).to_have_count(0)
    page.keyboard.press("Escape")
    page.reload()
    annonce.get_by_role("link", name="Ouvrir").click()
    voir(page).to_have_url(re.compile("/conseil$"))
    voir(page.get_by_role("navigation", name="Pages").get_by_role("link")).to_have_text(["Cave", "Conseil", "Profil"])
