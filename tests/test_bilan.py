"""Bilan : l'année en bouteilles, la cave en chiffres, le journal."""

from datetime import date

import pytest
from test_cave import vin

from app import bilan, garde, vins

J = date(2026, 12, 1)


def noter(conn, cave, jour, nombre=1, sens=vins.SORTIE, wine_id=None, nom="Mas – Rouge", millesime=2016, mot=""):
    conn.execute(
        "INSERT INTO movement(cellar_id, wine_id, date, mouvement, vin, millesime, nombre, commentaire)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (cave, wine_id, jour, sens, nom, millesime, nombre, mot),
    )


def lire(conn, cave, annee=None, jour=J):
    return bilan.annee(bilan.mouvements(conn, cave, vins.tous(conn, cave, jour)), annee, jour)


def test_annee(conn, cave):
    garde_connue = vin(conn, cave, domaine="Mas", couleur="rouge", valeur=2000, garde_debut=2020, garde_fin=2025)
    noter(conn, cave, "2024-01-10", 2, wine_id=garde_connue)
    noter(conn, cave, "2025-03-02", 4, wine_id=garde_connue)
    noter(conn, cave, "2025-12-24", 9, wine_id=garde_connue)  # après le 1er décembre : hors comparaison
    noter(conn, cave, "2026-03-02", 3, wine_id=garde_connue)
    noter(conn, cave, "2026-05-01", 2, nom="Parti", millesime=1986)
    noter(conn, cave, "2026-05-02", 6, vins.ENTREE)
    noter(conn, cave, None, 5)
    noter(conn, cave, "2026-06-01", None)
    a = lire(conn, cave)
    assert (a["annee"], a["bues"], a["rentrees"], a["ecart"]) == (2026, 5, 6, 1)
    assert (a["valeur"], a["cotees"]) == (6000, 3)
    assert (a["moments"]["tard"], a["jugees"]) == (3, 3)
    assert a["types"] == [(0, "rouge", 3), (5, bilan.INCONNU, 2)]
    assert a["doyenne"][0] == 40 and a["age_moyen"] == 22 and a["tablee"] == ("2026-03-02", 3)
    assert (a["avant"], a["apres"]) == (2025, None)
    assert lire(conn, cave, 2025)["moments"]["bien"] == 13 and lire(conn, cave, 2025)["ecart"] == 11
    assert lire(conn, cave, 2024)["ecart"] is None


def test_une_estimation_ne_juge_pas(conn, cave):
    w = vin(conn, cave, domaine="Vieux", appellation="Muscadet", millesime=1990)
    noter(conn, cave, "2026-01-01", wine_id=w)
    assert lire(conn, cave)["jugees"] == 0


@pytest.mark.parametrize(("nombre", "vaut", "bouchons"), [(24, 1, 24), (25, 2, 13), (10**9, 41_666_667, 24)])
def test_colonnes_bornees(conn, cave, nombre, vaut, bouchons):
    rouge = vin(conn, cave, domaine="R", couleur="rouge")
    noter(conn, cave, "2026-01-01", nombre - 1, wine_id=rouge)
    noter(conn, cave, "2026-01-01", 1)
    a = lire(conn, cave)
    assert a["par_bouchon"] == vaut and len(a["colonnes"][0]["bouchons"]) == bouchons
    assert a["colonnes"][0]["nombre"] == nombre


def test_inventaire(conn, cave):
    vin(conn, cave, domaine="A", quantite=20, valeur=1000, prix_achat=800, garde_fin=2027, millesime=2015)
    vin(conn, cave, domaine="B", quantite=4, region="Loire", garde_fin=2040, garde_debut=2020)
    vin(conn, cave, domaine="Vide", quantite=0, valeur=99999, millesime=1900)
    noter(conn, cave, "2025-10-01", 50)
    noter(conn, cave, "2026-10-01", 12)
    tous = vins.tous(conn, cave, J)
    c = bilan.cave(tous, bilan.mouvements(conn, cave, tous), J)
    assert (c["bouteilles"], c["total"], c["cotees"], c["vaut"] - c["paye"]) == (24, 20000, 20, 4000)
    assert c["regions"] == [("Loire", 4), ("", 20)] and (c["premier"], c["dernier"]) == (2015, 2015)
    assert c["bues"] == 12 and [w["domaine"] for w in c["presses"]] == ["A"] and c["echeance"] == 2027


@pytest.mark.parametrize(("nombre", "ronds", "un"), [(1, 1, 1), (150, 150, 1), (400, 400, 1), (1000, 334, 3)])
def test_pile(nombre, ronds, un):
    p = bilan.pile([("rouge", nombre - 1), ("", 1)] if nombre > 1 else [("rouge", 1)])
    assert abs(len(p["ronds"]) - ronds) <= 1 and p["un"] == un
    assert all(0 < x < 300 and 0 < y < 176 for x, y, _ in p["ronds"])


def test_pages_vides(logged):
    for url in ("/bilan", "/bilan/cave", "/bilan/journal", "/bilan?annee=2020"):
        assert 'class="empty"' in logged.get(url).text


def test_pages(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", valeur=2000, region="Loire & Cher")
    noter(conn, cave, "2026-03-02", 3, wine_id=w, nom="Mas", mot="Gigot <b>")
    r = logged.get("/bilan").text
    assert "3 bouteilles bues, aucune rentrée." in r and garde.euros(6000) in r
    assert "sens=sortie&amp;mois=3&amp;annee=2026" in r
    assert "Aucune bouteille bue, aucune rentrée." in logged.get("/bilan?annee=2020").text
    assert "region=Loire%20%26%20Cher" in logged.get("/bilan/cave").text
    assert "Gigot &lt;b&gt;" in logged.get("/bilan/journal").text
    for vue in ("annee", "cave", "journal"):
        assert "<html" not in logged.get(f"/partials/bilan/{vue}").text


def test_journal_filtre(logged, conn, cave):
    for i in range(1, 121):
        noter(conn, cave, f"2025-{i % 12 + 1:02}-10", nom=f"Vin {i}")
    noter(conn, cave, "2026-03-02", 6, vins.ENTREE, nom="Château Été", mot="Offert par Léa")
    noter(conn, cave, None, None, nom="Ancien")
    r = logged.get("/bilan/journal").text
    assert r.index("Mars 2026") < r.index("Décembre 2025") and "Voir la suite (22)" in r and "Sans date" not in r
    r = logged.get("/partials/bilan/journal?n=200")
    assert "Sans date" in r.text and "nombre inconnu" in r.text and "Voir la suite" not in r.text
    r = logged.get("/partials/bilan/journal?q=ete lea&sens=entrée&annee=2026&mois=3")
    assert r.text.count("<li>") == 1 and r.headers["hx-replace-url"].startswith("/bilan/journal?q=")
    assert logged.get("/partials/bilan/journal?annee=2025&mois=1").text.count("<li>") == 10
    assert "Rien de tel dans le journal" in logged.get("/partials/bilan/journal?sens=entrée&annee=2025").text
    assert logged.get("/bilan/journal?annee=²&mois=99&n=-1&sens=vol").status_code == 200


def test_cloisonnement(client, logged, conn, cave):
    autre = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'ZZZZZZ')").lastrowid
    noter(conn, autre, "2026-03-02", nom="Secret")
    assert "Secret" not in logged.get("/bilan/journal").text and 'class="empty"' in logged.get("/bilan").text
    client.cookies.clear()
    assert client.get("/bilan", follow_redirects=False).status_code == 303
