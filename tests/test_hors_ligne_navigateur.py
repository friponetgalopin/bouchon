"""Sans réseau, dans un vrai navigateur : on coupe le serveur, on boit, on le relance. Ignoré sans Chromium."""

import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from app import acces, casiers, db
from app.tasks import _free_port
from tests.test_cave import stock, vin

sync_api = pytest.importorskip("playwright.sync_api")
SHOTS = os.environ.get("HORS_LIGNE_SHOTS")


class Serveur:
    def __init__(self, dossier):
        self.port, self.proc = _free_port(), None
        self.url = f"http://localhost:{self.port}"
        self.env = os.environ | {"BOUCHON_DATA_DIR": str(dossier)}

    def lancer(self):
        cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(self.port), "--log-level", "error"]
        self.proc = subprocess.Popen(cmd, env=self.env)
        for _ in range(100):
            try:
                return urllib.request.urlopen(self.url + "/healthz", timeout=1)
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("le serveur ne répond pas")

    def couper(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None


@pytest.fixture
def serveur(data_dir, monkeypatch):
    monkeypatch.setattr(db.config, "DB_PATH", data_dir / "bouchon.sqlite3")
    db.init()
    acces.init()
    s = Serveur(data_dir)
    s.lancer()
    yield s
    s.couper()


@pytest.fixture
def page(serveur):
    chemin = Path("/opt/pw-browsers/chromium")
    with sync_api.sync_playwright() as p:
        try:
            navigateur = p.chromium.launch(executable_path=chemin if chemin.is_file() else None)
        except sync_api.Error:
            pytest.skip("Chromium absent")
        page = navigateur.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.set_default_timeout(15000)
        page.on("pageerror", lambda e: pytest.fail(f"Erreur JS : {e}"))
        yield page
        navigateur.close()


def capture(page, nom):
    if SHOTS:
        page.wait_for_timeout(500)
        page.screenshot(path=f"{SHOTS}/{nom}.png")


def entrer(page, serveur, conn, cave):
    conn.execute("UPDATE cellar SET pages = '*'")  # la base du serveur n'est pas celle de conftest.py
    code = conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]
    page.goto(serveur.url + "/code")
    page.get_by_label("Le code de ta cave").fill(code)
    page.get_by_role("button", name="Ouvrir la cave").click()
    page.wait_for_url(serveur.url + "/")
    page.evaluate("navigator.serviceWorker.ready")
    attendre(page, "Attente.copie().then((c) => Boolean(c))")
    attendre(page, "caches.match('/hors-ligne').then(Boolean)")
    page.reload()  # la page est désormais sous le contrôle du service worker


def attendre(page, promesse):
    for _ in range(100):
        if page.evaluate(promesse):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"jamais vrai : {promesse}")


FILE_VIDE = "Attente.gestes().then((g) => g.length === 0)"


def test_boire_et_rentrer_sans_reseau(page, serveur, conn, cave):
    a = vin(conn, cave, domaine="Mas Jullien", appellation="Terrasses du Larzac", millesime=2019, quantite=3)
    vin(conn, cave, domaine="Château Montrose", appellation="Saint-Estèphe", millesime=2010, quantite=2)
    entrer(page, serveur, conn, cave)
    serveur.couper()

    en_cave = page.locator(".vin dl")
    page.goto(f"{serveur.url}/vins/{a}")  # jamais ouverte avec du réseau
    sync_api.expect(page.get_by_role("heading", name="Mas Jullien")).to_be_visible()
    page.get_by_role("button", name="Boire").click()
    sync_api.expect(en_cave.get_by_text("2 bouteilles")).to_be_visible()
    capture(page, "bouteille")
    page.get_by_role("button", name="Boire").click()
    sync_api.expect(en_cave.get_by_text("1 bouteille")).to_be_visible()
    page.get_by_role("button", name="Annuler").click()
    sync_api.expect(en_cave.get_by_text("2 bouteilles")).to_be_visible()

    page.get_by_role("link", name="Cave").click()
    page.get_by_role("link", name="Nouveau").click()
    page.get_by_role("button", name="Enregistrer").click()
    sync_api.expect(page.get_by_text("Domaine à indiquer.")).to_be_visible()
    page.get_by_label("Domaine (obligatoire)").fill("Domaine Tempier")
    page.get_by_label("Appellation").fill("Bandol")
    page.get_by_label("Bouteilles").fill("6")
    capture(page, "nouveau")
    page.get_by_role("button", name="Enregistrer").click()
    sync_api.expect(page.get_by_text("2 mouvements")).to_be_visible()
    page.get_by_label("Chercher un vin").fill("estephe")
    sync_api.expect(page.get_by_role("link", name=re.compile("Montrose"))).to_be_visible()
    sync_api.expect(page.get_by_role("link", name=re.compile("Jullien"))).to_be_hidden()
    page.get_by_label("Chercher un vin").fill("")
    capture(page, "liste")
    page.reload()  # fermer et rouvrir ne perd rien
    sync_api.expect(page.get_by_text("2 mouvements")).to_be_visible()

    serveur.lancer()
    page.get_by_role("button", name="Réessayer").click()
    sync_api.expect(page.get_by_text("Réseau revenu")).to_be_visible()
    attendre(page, FILE_VIDE)
    assert stock(conn, a) == 2
    assert conn.execute("SELECT quantite FROM wine WHERE domaine = 'Domaine Tempier'").fetchone()[0] == 6
    assert conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 1
    page.get_by_role("link", name="Revenir à la cave").click()
    sync_api.expect(page.get_by_role("link", name=re.compile("Tempier"))).to_be_visible()


def test_reponse_perdue_en_plein_envoi(page, serveur, conn, cave):
    a = vin(conn, cave, domaine="Mas Jullien", quantite=3)
    entrer(page, serveur, conn, cave)

    def perdre(route):  # le serveur a bu la bouteille, le téléphone n'en sait rien
        route.fetch()
        route.abort()

    page.goto(f"{serveur.url}/vins/{a}")
    page.route("**/boire", perdre)
    page.route("**/api/gestes", perdre)
    page.get_by_role("button", name="Boire").click()
    page.wait_for_url("**/hors-ligne#vin-*")
    sync_api.expect(page.get_by_text("Une bouteille bue, à reporter au retour du réseau")).to_be_visible()
    assert stock(conn, a) == 2
    page.unroute("**/api/gestes")  # le service worker, lui, a pu renvoyer le geste tout de suite
    page.evaluate("horsLigne.synchroniser()")
    attendre(page, FILE_VIDE)
    assert stock(conn, a) == 2 and conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 1


def test_refus_reste_a_l_ecran(page, serveur, conn, cave):
    a = vin(conn, cave, domaine="Mas Jullien", quantite=1)
    entrer(page, serveur, conn, cave)
    serveur.couper()
    page.goto(f"{serveur.url}/vins/{a}")
    page.get_by_role("button", name="Boire").click()
    sync_api.expect(page.get_by_role("button", name="Boire")).to_be_disabled()
    conn.execute("UPDATE wine SET quantite = 0")  # bue depuis un autre appareil
    serveur.lancer()
    page.goto(serveur.url + "/")
    sync_api.expect(page.get_by_text("1 mouvement sans réseau à revoir")).to_be_visible()
    capture(page, "bandeau")
    page.get_by_role("link", name="Voir", exact=True).click()
    sync_api.expect(page.get_by_text("Plus de bouteille")).to_be_visible()
    capture(page, "refus")
    page.get_by_role("button", name=re.compile("Retirer")).click()
    attendre(page, FILE_VIDE)


def test_changer_de_cave_ne_montre_ni_n_envoie_l_autre(page, serveur, conn, cave):
    a = vin(conn, cave, domaine="Mas Jullien", quantite=3)
    autre = acces.create_cellar(conn, "Autre")
    vin(conn, autre, domaine="Domaine Tempier", quantite=1)
    entrer(page, serveur, conn, cave)
    page.goto(serveur.url + "/profil")
    sync_api.expect(page.get_by_text("Gardée sur cet appareil")).to_be_visible()
    capture(page, "profil")

    serveur.couper()
    page.get_by_role("button", name="Refermer la cave").click()
    sync_api.expect(page.get_by_text("la cave reste ouverte")).to_be_visible()
    page.goto(f"{serveur.url}/vins/{a}")
    page.get_by_role("button", name="Boire").click()
    sync_api.expect(page.get_by_text("Une bouteille bue")).to_be_visible()
    serveur.lancer()
    # Le code change ailleurs : cet appareil est mis dehors avec un geste encore en attente.
    acces.renew_code(conn, "Ma cave")
    entrer(page, serveur, conn, autre)
    serveur.couper()
    page.goto(serveur.url + "/")
    sync_api.expect(page.get_by_role("link", name=re.compile("Tempier"))).to_be_visible()
    assert "Jullien" not in page.content() and "À reporter" not in page.locator("body").inner_text()
    assert stock(conn, a) == 3
    serveur.lancer()
    entrer(page, serveur, conn, cave)  # de retour dans la première : le geste part enfin
    attendre(page, FILE_VIDE)
    assert stock(conn, a) == 2

    page.goto(serveur.url + "/profil")
    page.get_by_role("button", name="Refermer la cave").click()
    page.wait_for_url("**/code")
    assert page.evaluate("Attente.copie()") is None
    serveur.couper()
    page.goto(serveur.url + "/")
    sync_api.expect(page.get_by_text("Pas de copie de la cave sur cet appareil.")).to_be_visible()
    capture(page, "verrouillee")


def test_choisir_la_bouteille_sans_reseau(page, serveur, conn, cave):
    a = vin(conn, cave, domaine="Mas Jullien", millesime=2019, quantite=4)
    rack = casiers.creer(conn, cave, {"nom": "Mur", "rangees": 2, "colonnes": 6, "par_place": 1})
    casiers.ranger(conn, cave, a, rack, 1, 1)
    casiers.ranger(conn, cave, a, rack, 2, 2)
    casiers.ranger(conn, cave, a, rack, 1, 5)
    entrer(page, serveur, conn, cave)
    serveur.couper()
    page.goto(f"{serveur.url}/vins/{a}")
    choix, fiche, boire = (
        page.get_by_label("Bouteille à boire"),
        page.locator(".vin dl"),
        page.get_by_role("button", name="Boire"),
    )
    sync_api.expect(choix.locator("option")).to_have_text(["Pas rangée", "Mur A1", "Mur A5", "Mur B2"])
    sync_api.expect(choix.locator("option:checked")).to_have_text("Pas rangée")
    choix.select_option(label="Mur A1")
    capture(page, "place")
    boire.click()
    sync_api.expect(page.get_by_text("prise en Mur A1")).to_be_visible()
    sync_api.expect(fiche.get_by_text("Mur A5, B2")).to_be_visible()
    boire.click()  # celle qui n'est pas rangée
    sync_api.expect(page.get_by_text("Une bouteille bue, pas rangée")).to_be_visible()
    sync_api.expect(choix.locator("option:checked")).to_have_text("Mur A5")  # la dernière rangée, comme le serveur
    choix.select_option(label="Mur B2")
    boire.click()
    sync_api.expect(choix).to_be_hidden()  # plus qu'une bouteille : rien à choisir
    page.get_by_role("button", name="Annuler").click()
    sync_api.expect(fiche.get_by_text("Mur A5, B2")).to_be_visible()
    page.reload()
    sync_api.expect(fiche.get_by_text("Mur A5, B2")).to_be_visible()
    serveur.lancer()
    page.get_by_role("button", name="Réessayer").click()
    attendre(page, FILE_VIDE)
    assert stock(conn, a) == 2 and casiers.dire(casiers.places(conn, cave)[a]) == "Mur A5, B2"
    sync_api.expect(fiche.get_by_text("Mur A5, B2")).to_be_visible()
