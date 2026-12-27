"""La prise en main dans un vrai navigateur : le parcours entier, puis tout ce qui en sort. Ignoré sans Chromium."""

import re

from tests.test_hors_ligne_navigateur import entrer, page, serveur, sync_api  # noqa: F401

voir = sync_api.expect


def commencer(page, serveur, conn, cave):  # noqa: F811
    entrer(page, serveur, conn, cave)
    page.get_by_role("button", name="Commencer").click()
    etape(page, "Toucher le bouchon")


def etape(page, titre):  # noqa: F811
    voir(page.locator("#guide li:visible h2")).to_have_text(titre)


def suite(page):  # noqa: F811
    page.locator("#guide").get_by_role("link", name="Continuer").click()


def ouvrir_la_saisie(page):  # noqa: F811
    page.locator(".onglet-bouchon.guide-cible").click()
    etape(page, "Toucher « Ajouter », puis « Nouveau vin »")
    page.locator(".gestes .guide-cible").click()
    page.locator(".fiche-corps > .guide-cible").click()
    etape(page, "Écrire « margaux », puis toucher un vin")


def test_le_parcours_entier(page, serveur, conn, cave):  # noqa: F811
    erreurs = []
    page.on("pageerror", erreurs.append)
    commencer(page, serveur, conn, cave)
    ouvrir_la_saisie(page)
    page.locator("[name=domaine].guide-cible").fill("margaux")
    page.locator("[data-connu]").first.click()
    etape(page, "Écrire 2018, puis enregistrer")
    page.locator("[name=millesime].guide-cible").fill("2018")
    page.get_by_role("button", name="Enregistrer", exact=True).click()
    etape(page, "Toucher « Voir la bouteille »")
    page.locator(".actions .guide-cible").click()
    etape(page, "La fiche s'est écrite seule")
    suite(page)
    etape(page, "Toucher un plat, ou en écrire un")
    page.locator(".guide-cible a").first.click()
    etape(page, "Toucher « Boire »")
    page.locator("button.guide-cible").click()
    etape(page, "Une de moins en cave")
    for titre in ("Les casiers", "La garde", "À toi"):
        suite(page)
        etape(page, titre)
    page.get_by_role("button", name="Aller à ma cave").click()
    voir(page.get_by_role("heading", name="Première bouteille")).to_be_visible()
    voir(page.get_by_role("button", name="Commencer")).to_have_count(0)
    assert not conn.execute("SELECT 1 FROM wine WHERE cellar_id = ?", (cave,)).fetchone() and not erreurs


def test_sortir_du_parcours(page, serveur, conn, cave):  # noqa: F811
    commencer(page, serveur, conn, cave)
    ouvrir_la_saisie(page)
    page.get_by_role("button", name="Fermer sans enregistrer").click()
    etape(page, "Toucher le bouchon")  # la fenêtre refermée, l'étape reprend à son début
    page.get_by_role("link", name="Carnet").click()
    etape(page, "Toucher le bouchon")
    page.locator("#guide").get_by_role("link", name="Reprendre").click()
    ouvrir_la_saisie(page)
    page.reload()
    etape(page, "Toucher le bouchon")
    page.get_by_role("button", name="Continuer sans guide").click()
    voir(page.locator("#guide")).to_have_count(0)
    voir(page.get_by_role("button", name="Revenir à ma cave")).to_be_visible()
    page.get_by_role("link", name="Conseil").click()
    voir(page.locator("#guide")).to_be_hidden()  # arrêté, il ne revient pas
    page.get_by_role("button", name=re.compile("Revenir")).click()
    page.goto(serveur.url + "/horizon")
    page.get_by_role("button", name="Voir cette page remplie").click()
    voir(page.get_by_role("heading", name=re.compile("jusqu'en"))).to_be_visible()
    voir(page.locator("#guide")).to_be_hidden()
