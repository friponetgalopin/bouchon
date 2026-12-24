"""Le conseiller : des accords qu'un caviste ne contesterait pas, les règles autour, la page."""

from datetime import date
from html import unescape

import pytest

from app import conseil, phrase, vins
from tests.cave_type import remplir
from tests.test_cave import HTMX, vin

J = date(2026, 12, 1)


def conseille(conn, cave, texte, journal=()):
    tous, d = vins.tous(conn, cave, J), phrase.comprendre(texte)
    return conseil.classer(tous, d, list(journal), J, conseil.possibles(tous, d))


@pytest.mark.parametrize(
    "texte, permis",
    [
        ("huîtres", {"Muscadet Sèvre et Maine", "Chablis"}),
        ("fromage de chèvre", {"Sancerre", "Chablis"}),
        ("raclette", {"Savoie"}),
        ("comté", {"Arbois"}),
        ("roquefort", {"Sauternes", "Maury"}),
        ("foie gras", {"Sauternes"}),
        ("gâteau au chocolat", {"Maury"}),
        ("curry", {"Alsace Gewurztraminer"}),
        ("magret", {"Madiran"}),
        ("gibier", {"Hermitage", "Pauillac"}),
        ("gigot", {"Terrasses du Larzac", "Saint-Émilion", "Pauillac"}),
        ("coquilles Saint-Jacques", {"Meursault", "Arbois"}),
        ("apéro", {"Champagne"}),
        ("poulet à la crème", {"Arbois", "Meursault"}),
        ("choucroute", {"Alsace Gewurztraminer", "Chablis", "Sancerre"}),
    ],
)
def test_accords(conn, cave, texte, permis):
    remplir(conn, cave)
    premier = conseille(conn, cave, texte)[0]
    assert premier.vin["connue"] in permis and conseil.convaincant(premier, phrase.comprendre(texte))


def test_jamais_de_tanins_avec_les_huitres(conn, cave):
    remplir(conn, cave)
    rouge = conseille(conn, cave, "huîtres avec un rouge")[0]
    assert not conseil.convaincant(rouge, phrase.comprendre("huîtres")) and any("métal" in r for r in rouge.raisons)


def test_ce_qui_est_demande_est_respecte(conn, cave):
    remplir(conn, cave)
    assert all(conseil.prix(n.vin) <= 1500 for n in conseille(conn, cave, "pizza à moins de 15 €"))
    assert {n.vin["couleur"] for n in conseille(conn, cave, "agneau sans rouge")} == {"blanc", "rosé", "bulles", "doux"}
    assert "Bourgogne" not in {n.vin["region"] for n in conseille(conn, cave, "volaille, pas de bourgogne")}


def test_trop_jeune_et_etoile(conn, cave):
    vin(conn, cave, domaine="Jeune", appellation="Pauillac", garde_debut=2032, garde_fin=2045)
    vin(conn, cave, domaine="Etoile", appellation="Pauillac", garde_debut=2018, garde_fin=2030)
    conn.execute("UPDATE wine SET etoile = 1 WHERE domaine = 'Etoile'")
    vin(conn, cave, domaine="Pret", appellation="Médoc", garde_debut=2018, garde_fin=2030)
    assert [n.vin["domaine"] for n in conseille(conn, cave, "gigot")] == ["Pret", "Jeune"]
    assert [n.vin["domaine"] for n in conseille(conn, cave, "gigot, un vin exceptionnel")] == ["Etoile"]


def test_nombre_et_souvenir(conn, cave):
    w = vin(conn, cave, domaine="X", appellation="Médoc", garde_fin=2030, quantite=2)
    raisons = conseille(conn, cave, "gigot pour 8")[0].raisons
    assert "Il en faudrait 3 pour 8, et tu en as 2." in raisons
    m = {"wine_id": w, "date": "2026-03-04", "commentaire": "Avec le gigot"}
    assert "Tu l'as déjà bue avec le gigot, le 04/03/2026." in conseille(conn, cave, "gigot", [m])[0].raisons


def test_page(logged, conn, cave):
    def lire(url):
        r = logged.get(url)
        assert r.status_code == 200, url
        return unescape(r.text)

    assert "Qu'est-ce que tu manges ?" in lire("/conseil")
    r = lire("/conseil?q=huîtres")
    assert "Ta cave est vide" in r and "Muscadet" in r  # rien en cave : quoi acheter
    remplir(conn, cave)
    r = lire("/conseil?q=huîtres")
    assert "Avec les huîtres, ouvre cette bouteille" in r and "Pourquoi pas une autre ?" in r
    premier = conseille(conn, cave, "huîtres")[0].vin
    r2 = lire(f"/conseil?q=huîtres&pas={premier['id']}")
    assert r2 != r and f'hx-post="/vins/{premier["id"]}/boire"' not in r2
    assert "tour de ce qui convenait" in lire("/conseil?q=huîtres&" + "&".join(f"pas={i}" for i in range(1, 40)))
    assert "Il est préparé comment ?" in lire("/conseil?q=poisson")
    assert "De quoi se rapproche-t-il" in lire("/conseil?q=licorne")
    assert "À table avec" in lire("/conseil?q=quand ouvrir le Pradel ?") and "Pas compris" not in lire(
        "/conseil?q=Pradel"
    )
    assert "Aucune bouteille de ta cave ne correspond" in lire("/conseil?q=pizza à moins de 2 €")
    # Retirer un critère, puis en remettre un ; valeurs inventées dans l'URL ignorées.
    assert "2 € au plus" not in lire("/conseil?q=pizza à moins de 2 €&sauf=budget")
    lire("/conseil?q=pizza&sauf=xx&sauf=inconnus&budget=²&couleur=vert&plat=zz&style=q&pas=a")
    assert "&lt;script&gt;" in logged.get("/conseil?q=<script>").text


def test_boire_depuis_le_conseil(logged, conn, cave):
    w = vin(conn, cave, domaine="X", appellation="Médoc", garde_fin=2030)
    assert '"commentaire": "Avec le gigot"' in logged.get("/conseil?q=gigot").text
    entetes = HTMX | {"HX-Target": "fenetre-contenu"}
    assert "Annuler" in logged.post(f"/vins/{w}/boire", data={"commentaire": "Avec le gigot"}, headers=entetes).text
    assert conn.execute("SELECT commentaire FROM movement").fetchone()[0] == "Avec le gigot"


def test_autre_cave_jamais_lue(logged, conn, cave):
    autre = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'ZZZZZZ')").lastrowid
    w = vin(conn, autre, domaine="Secret", appellation="Médoc", garde_fin=2030)
    for url in ("/conseil?q=gigot", "/conseil?q=Secret", f"/conseil?vin={w}"):
        assert "<strong>Secret" not in logged.get(url).text


def test_sans_code_ferme(client):
    assert client.get("/conseil?q=gigot", follow_redirects=False).status_code == 303
