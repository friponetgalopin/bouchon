"""Horizon : ordre d'ouverture, creux, pertes, rythme, achats, et ce que la page montre."""

from datetime import date

from app import acces, horizon, vins
from tests.test_cave import J, vin

JANVIER = date(2026, 1, 1)


def lot(debut, fin, nombre, type_="rouge"):
    return horizon.Lot(debut, fin, nombre, type_)


def test_ouvre_d_abord_ce_qui_finit_le_plus_tot():
    tard, tot = lot(2026, 2040, 5), lot(2026, 2027, 5)
    a = horizon.projeter([tard, tot], 4, JANVIER)
    assert a[0].ouvrir == [(tot, 4)] and a[1].ouvrir == [(tot, 1), (tard, 3)]
    assert a[2].ouvrir == [(tard, 2)] and a[2].manque == 2 and not any(x.perdre for x in a)


def test_creux_de_jeunesse_et_pertes():
    lots = [lot(2026, 2027, 10), lot(2029, 2045, 60)]
    a = horizon.projeter(lots, 4, JANVIER)
    assert a[1].perdues == 2 and a[2].manque == 4 and a[2].dorment == 60 and a[3].ouvertes == 4
    assert horizon.titre(a) == "Un creux en 2028"
    # Chaque bouteille est ouverte, perdue ou encore là : jamais comptée deux fois.
    assert sum(x.ouvertes + x.perdues for x in a) == 10 + 12 * 4
    r = horizon.rythme_sans_perte(lots, 4, JANVIER)
    assert r == 5 and not any(x.perdre for x in horizon.projeter(lots, r, JANVIER))
    assert horizon.rythme_sans_perte([lot(2027, 2027, 999)], 4, JANVIER) is None


def test_annee_en_cours_au_prorata():
    assert horizon.projeter([], 120, J)[0].places == 10  # 31 jours sur 365
    assert horizon.projeter([], 1, date(2026, 12, 31))[0].places == 1


def test_ce_qui_reste_a_cote(conn, cave):
    vin(conn, cave, domaine="Étoilé", garde_fin=2030)
    conn.execute("UPDATE wine SET etoile = 1")
    vin(conn, cave, domaine="Passé", garde_fin=2020)
    vin(conn, cave, domaine="Inconnu")
    vin(conn, cave, domaine="Bu", garde_fin=2030, quantite=0)
    vin(conn, cave, domaine="Estimé dépassé", appellation="Morgon", millesime=2000)
    r = horizon.ranger(vins.tous(conn, cave, J), 2026)
    assert [w["domaine"] for k in ("etoiles", "passes", "sans_garde") for w in r[k]] == ["Étoilé", "Passé", "Inconnu"]
    assert [(x.vin["domaine"], x.fin) for x in r["lots"]] == [("Estimé dépassé", 2027)]


def test_rythme_du_journal(conn, cave):
    def sortie(jour, nombre):
        conn.execute(
            "INSERT INTO movement(cellar_id, date, mouvement, vin, nombre) VALUES (?, ?, 'sortie', 'X', ?)",
            (cave, jour, nombre),
        )

    assert horizon.rythme_du_journal(conn, cave, J) is None
    sortie("2026-11-01", 7)
    assert horizon.rythme_du_journal(conn, cave, J) is None  # un mois de journal ne dit pas une année
    sortie("2025-06-01", 50)
    assert horizon.rythme_du_journal(conn, cave, J) == 7


def test_reperes_connus_et_conseils_utiles():
    a = horizon.projeter([], 12, JANVIER)
    for nom in horizon.REPERES:
        assert horizon.acheter(nom, next(iter(horizon.appellations.trouver(nom).profils)), 6, 2026), nom
    conseils = horizon.conseiller(a, [])
    assert len(conseils) == 9 and len({c.achat["nom"] for c in conseils}) == 9
    achats = horizon.remplir([], conseils, 12, JANVIER)
    apres = horizon.projeter(achats, 12, JANVIER)
    assert sum(x.manque for x in apres) < sum(x.manque for x in a) / 4


def test_ronds_bornes():
    a = horizon.projeter([lot(2026, 2027, 5000)], 365, JANVIER)
    un = horizon.unite(a)
    assert un > 1 and all(len(horizon.ronds(x, un)) <= horizon.RONDS_MAX + 3 for x in a)


def test_page(logged, conn, cave):
    assert "Ta cave est vide" in logged.get("/horizon").text
    vin(conn, cave, domaine="Sans garde")
    assert "Aucune bouteille à placer" in logged.get("/horizon").text
    vin(conn, cave, domaine="Domaine <b>", garde_debut=2026, garde_fin=2030, quantite=6)
    r = logged.get("/horizon?rythme=2")
    assert "Ta cave te suffit jusqu&#39;en 2028" in r.text and "Domaine &lt;b&gt;" in r.text
    assert "horizon.css" in r.text and 'href="/horizon"' in logged.get("/profil").text
    assert 'value="2"' in logged.get("/horizon").text  # rythme retenu
    r = logged.get("/partials/horizon?rythme=2&achat=Cahors|rouge|24&achat=")
    assert "<html" not in r.text and "Cahors%7Crouge%7C24" in r.headers["hx-replace-url"] and "À acheter" in r.text
    for q in (
        "rythme=0",
        "rythme=999999",
        "rythme=abc",
        "rythme=²",
        "rythme=2&achat=x|y|z&achat=Cahors|blanc|6&achat=|",
    ):
        r = logged.get(f"/partials/horizon?{q}")
        assert r.status_code == 200 and "À acheter" not in r.text


def test_refus_et_cloison(client, logged, conn, cave):
    vin(conn, cave, domaine="Secret", garde_fin=2030)
    conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'ZZZZZZ')")
    autre = conn.execute("SELECT id FROM cellar WHERE name = 'Autre'").fetchone()["id"]
    client.cookies.set("acces", acces.cookie_value(conn, autre))
    assert "Secret" not in client.get("/horizon").text
    client.cookies.clear()
    assert client.get("/horizon", follow_redirects=False).status_code == 303
    assert "hx-redirect" in client.get("/partials/horizon", headers={"HX-Request": "true"}).headers
