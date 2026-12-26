"""Sans réseau, côté serveur : la copie gardée par le téléphone et les gestes envoyés en retard."""

import pytest

from app import acces, casiers, vins
from tests.test_cave import HTMX, J, stock, vin


def envoyer(client, cave, cle="cle-0001", **geste):
    return client.post("/api/gestes", json={"cave": cave, "cle": cle, "geste": "boire", **geste})


def journal(conn):
    return [tuple(m) for m in conn.execute("SELECT date, mouvement, nombre, commentaire FROM movement ORDER BY id")]


def test_copie_sans_prix_et_seulement_la_sienne(logged, conn, cave):
    vin(conn, cave, domaine="Mas Jullien", garde_fin=2027, valeur=4500, prix_achat=3000)
    autre = acces.create_cellar(conn, "Autre")
    vin(conn, autre, domaine="Secret")
    r = logged.get("/api/hors-ligne")
    assert r.json()["cave"] == cave
    assert [(w["domaine"], w["groupe"]) for w in r.json()["vins"]] == [("Mas Jullien", "À ouvrir maintenant")]
    assert "4500" not in r.text and "3000" not in r.text
    for empreinte in (r.headers["etag"], "W/" + r.headers["etag"]):
        assert logged.get("/api/hors-ligne", headers={"If-None-Match": empreinte}).status_code == 304
    vin(conn, cave, domaine="Nouveau")
    assert logged.get("/api/hors-ligne", headers={"If-None-Match": r.headers["etag"]}).status_code == 200


def test_ferme_sans_code(client, cave):
    assert client.get("/api/hors-ligne").status_code == 401
    assert envoyer(client, cave, vin=1).status_code == 401
    assert client.get("/hors-ligne").status_code == 200  # la page de secours, sans donnée


def test_un_geste_renvoye_ne_compte_qu_une_fois(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=3)
    for _ in range(3):
        r = envoyer(logged, cave, vin=w, jour="2026-11-28", commentaire="Bu au fond de la cave")
        assert r.status_code == 200 and r.json()["vin"]["quantite"] == 2
    assert stock(conn, w) == 2
    assert journal(conn) == [("2026-11-28", "sortie", 1, "Bu au fond de la cave")]


def test_geste_en_ligne_dont_la_reponse_s_est_perdue(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=3)
    logged.post(f"/vins/{w}/boire", headers=HTMX | {"X-Geste": "cle-0001"})
    envoyer(logged, cave, vin=w)
    assert stock(conn, w) == 2 and len(journal(conn)) == 1


@pytest.mark.parametrize("jour", ["2031-01-01", "hier", ""])
def test_jour_illisible_ou_futur(logged, conn, cave, jour):
    envoyer(logged, cave, vin=vin(conn, cave, domaine="Mas"), jour=jour)
    assert journal(conn)[0][0] == "2026-12-01"


def test_refus_dit_pourquoi(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=0)
    r = envoyer(logged, cave, vin=w)
    assert r.status_code == 409 and "Il n'y a plus de bouteille" in r.json()["detail"]
    assert "plus dans ta cave" in envoyer(logged, cave, vin=999).json()["detail"]
    assert envoyer(logged, cave, vin=w, geste="jeter").status_code == 409
    assert envoyer(logged, cave, cle="x", vin=w).status_code == 422
    vins.mouvement(conn, cave, w, vins.ENTREE, 1, J)
    assert envoyer(logged, cave, vin=w).status_code == 200  # un refus ne brûle pas la clé


def test_geste_d_une_autre_cave(logged, conn, cave):
    autre = acces.create_cellar(conn, "Autre")
    w = vin(conn, autre, domaine="Mas", quantite=2)
    r = envoyer(logged, autre, vin=w)
    assert r.status_code == 409 and r.json()["autre"] is True
    assert "plus dans ta cave" in envoyer(logged, cave, vin=w).json()["detail"]
    assert stock(conn, w) == 2


def test_annuler_un_geste_arrive_ou_non(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=3)
    envoyer(logged, cave, vin=w)
    for _ in range(2):  # l'annulation aussi peut être renvoyée
        assert envoyer(logged, cave, vin=w, annule=True).status_code == 200
    assert stock(conn, w) == 3 and journal(conn) == []
    # Annulé avant d'arriver : l'envoi en retard ne passe plus.
    envoyer(logged, cave, cle="cle-0002", vin=w, annule=True)
    envoyer(logged, cave, cle="cle-0002", vin=w)
    assert stock(conn, w) == 3


def test_nouveau_vin(logged, conn, cave):
    champs = {"domaine": "Mas Jullien", "appellation": "Terrasses du Larzac", "millesime": "2020", "quantite": "6"}
    for _ in range(2):
        r = envoyer(logged, cave, geste="nouveau", champs=champs)
        assert r.json()["vin"]["quantite"] == 6
    assert conn.execute("SELECT count(*) FROM wine").fetchone()[0] == 1
    # Le même vin rentré une seconde fois : les bouteilles s'ajoutent, avec leur ligne de journal.
    for _ in range(2):
        envoyer(logged, cave, cle="cle-0002", geste="nouveau", champs=champs | {"domaine": "mas jullien"})
    assert [tuple(r) for r in conn.execute("SELECT quantite FROM wine")] == [(12,)]
    assert [m[1:3] for m in journal(conn)] == [("entrée", 6)]
    envoyer(logged, cave, geste="nouveau", champs=champs, annule=True)
    assert conn.execute("SELECT count(*) FROM wine").fetchone()[0] == 0
    r = envoyer(logged, cave, cle="cle-0003", geste="nouveau", champs={"domaine": ""})
    assert r.status_code == 409 and "Indique le domaine" in r.json()["detail"]


def test_place_choisie_sans_reseau(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=4)
    rack = casiers.creer(conn, cave, {"nom": "Mur", "rangees": 2, "colonnes": 6, "par_place": 1})
    a1, a2, a3, _ = casiers.ranger(conn, cave, w, rack, 1, 1, suite=True)

    def ou():
        return casiers.dire(casiers.places(conn, cave).get(w, []))

    r = envoyer(logged, cave, vin=w, place=a1).json()
    assert ou() == "Mur A2, A3, A4" and not r["place_perdue"]
    assert [p["id"] for p in r["vin"]["places"]][:2] == [a2, a3]
    envoyer(logged, cave, vin=w, place=a1)  # renvoyé : rien ne bouge
    assert stock(conn, w) == 3 and ou() == "Mur A2, A3, A4"
    # La place s'est vidée entre-temps : la bouteille est bue quand même, une seule fois, et le téléphone le sait.
    casiers.retirer(conn, cave, [a2])
    assert envoyer(logged, cave, cle="cle-0002", vin=w, place=a2).json()["place_perdue"] is True
    assert stock(conn, w) == 2 and len(journal(conn)) == 2 and ou() == "Mur A3, A4"
    envoyer(logged, cave, vin=w, annule=True)
    assert ou() == "Mur A1, A3, A4"


def test_place_d_un_autre_vin(logged, conn, cave):
    w, autre = vin(conn, cave, domaine="Mas", quantite=1), vin(conn, cave, domaine="Clos", quantite=1)
    rack = casiers.creer(conn, cave, {"nom": "Mur", "rangees": 1, "colonnes": 6, "par_place": 1})
    [pas_a_lui] = casiers.ranger(conn, cave, autre, rack, 1, 1)
    assert envoyer(logged, cave, vin=w, place=pas_a_lui).json()["place_perdue"] is True
    assert stock(conn, w) == 0 and casiers.places(conn, cave)[autre]
