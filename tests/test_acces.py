"""Verrou par code, et isolement entre les caves."""

import pytest

from app import acces, vins
from tests.test_cave import HTMX, J, vin


def code(conn, cave):
    return conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]


def test_sans_cookie(client):
    r = client.get("/profil", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/code?next=/profil"
    r = client.get("/partials/vins", headers=HTMX)
    assert r.headers["hx-redirect"] == "/code" and not r.text
    assert client.get("/api/x").status_code == 401
    assert client.post("/vins", data={"domaine": "X"}, follow_redirects=False).status_code == 303
    assert client.get("/code").status_code == 200


def test_bon_code_puis_verrouiller(client, conn, cave):
    saisi = f" {code(conn, cave).lower()} "
    r = client.post("/code", data={"code": saisi, "next": "/profil"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/profil"
    assert "HttpOnly" in r.headers["set-cookie"]
    r = client.get("/profil")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    client.post("/verrouiller")
    assert client.get("/profil", follow_redirects=False).status_code == 303


def test_cinq_echecs_bloquent_meme_le_bon_code(client, conn, cave):
    for _ in range(5):
        assert client.post("/code", data={"code": "000000"}).status_code == 400
    r = client.post("/code", data={"code": code(conn, cave)})
    assert r.status_code == 429 and "Réessayer dans 15 min" in r.text
    conn.execute("UPDATE attempt SET at = datetime('now', '-16 minutes')")
    r = client.post("/code", data={"code": code(conn, cave)}, follow_redirects=False)
    assert r.status_code == 303 and not conn.execute("SELECT 1 FROM attempt").fetchone()


@pytest.mark.parametrize("suite", ["//exemple.fr", "https://exemple.fr", "/\\exemple.fr", "/\t/exemple.fr"])
def test_next_externe_ignore(client, conn, cave, suite):
    r = client.post("/code", data={"code": code(conn, cave), "next": suite}, follow_redirects=False)
    assert r.headers["location"] == "/"


def test_nouveau_code_deconnecte(logged, conn):
    assert logged.get("/").status_code == 200
    acces.renew_code(conn, "Ma cave")
    assert logged.get("/", follow_redirects=False).status_code == 303


def test_cookie_falsifie(client, conn, cave):
    autre = acces.create_cellar(conn, "Autre")
    signature = acces.cookie_value(conn, cave).split(".")[1]
    for faux in (f"{autre}.{signature}", f"{autre}.", str(autre), "é.é", "99999999999999999999.x"):
        assert acces.cellar_from_cookie(conn, faux) is None


def test_requete_d_un_autre_site_et_corps_trop_gros(logged):
    assert logged.post("/visite", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert logged.post("/visite", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert logged.post("/vins", data={"notes": "x" * 6_000_000}).status_code == 413


def test_une_cave_ne_voit_ni_ne_touche_une_autre(logged, conn, cave):
    autre = acces.create_cellar(conn, "Autre")
    secret = vin(conn, autre, domaine="Domaine Secret", quantite=4)
    mouvement = vins.mouvement(conn, autre, secret, vins.SORTIE, 1, J)
    vin(conn, cave, domaine="Le mien")
    avant = [tuple(r) for t in ("wine", "movement") for r in conn.execute(f"SELECT * FROM {t} WHERE cellar_id={autre}")]

    for url in (
        "/",
        "/partials/vins",
        "/partials/filtres",
        "/partials/bouchon/boire",
        "/partials/bouchon/ajouter/vins",
        "/partials/vins/nouveau",
        "/profil",
    ):
        assert "Secret" not in logged.get(url).text
    refus = [
        logged.get(f"/partials/vins/{secret}"),
        logged.get(f"/vins/{secret}"),
        logged.get(f"/partials/vins/{secret}/modifier"),
        logged.post(f"/vins/{secret}", data={"domaine": "Volé"}),
        logged.post(f"/vins/{secret}/boire"),
        logged.post(f"/vins/{secret}/etoile", data={"etoile": "1"}),
        logged.post(f"/vins/{secret}/type", data={"couleur": "rouge"}),
        logged.delete(f"/vins/{secret}"),
    ]
    assert [r.status_code for r in refus] == [404] * 8
    assert logged.post(f"/mouvements/{mouvement}/annuler").status_code == 409
    # Un import remplace ma cave, jamais celle des autres.
    fichier = {"fichier": ("c.csv", b"Domaine,Quantite\nNeuf,1\n")}
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier, data={"confirme": "1"}).text
    apres = [tuple(r) for t in ("wine", "movement") for r in conn.execute(f"SELECT * FROM {t} WHERE cellar_id={autre}")]
    assert avant == apres


def test_noms_de_cave(conn):
    with pytest.raises(ValueError):
        acces.create_cellar(conn, "Ma cave")
    with pytest.raises(ValueError):
        acces.renew_code(conn, "Inconnue")


def creer(client, nom="Cave du quai"):
    return client.post("/nouvelle-cave", data={"nom": nom})


def test_creer_sa_cave(client, conn, monkeypatch):
    assert "Créer la cave" in client.get("/nouvelle-cave").text
    r = creer(client, " Cave  du <quai> ")
    nouvelle = conn.execute("SELECT * FROM cellar ORDER BY id DESC").fetchone()
    assert nouvelle["titre"] == "Cave du <quai>" and "Cave du &lt;quai&gt;" in r.text
    assert (
        "Première bouteille" in r.text and nouvelle["code"] in r.text and nouvelle["code"] in client.get("/profil").text
    )
    for vide in ("", "  ", "x" * 41):
        r = creer(client, vide)
        assert r.status_code == 400 and "Nom à indiquer" in r.text
    for _ in range(4):
        creer(client)  # deux caves peuvent porter le même nom
    r = creer(client)
    assert r.status_code == 429 and conn.execute("SELECT count(*) FROM cellar").fetchone()[0] == 6
    # Créer des caves ne bloque pas la saisie d'un code.
    assert client.post("/code", data={"code": nouvelle["code"]}, follow_redirects=False).status_code == 303
    conn.execute("DELETE FROM attempt")
    monkeypatch.setattr(acces, "MAX_CELLARS", 6)
    assert "Plus de place pour une nouvelle cave" in creer(client).text


def test_renommer_sa_cave(logged, conn, cave):
    vin(conn, cave, domaine="Le mien")
    assert "Ma cave" in logged.get("/bilan/cave").text  # une cave d'avant le choix du nom garde le sien
    assert logged.post("/profil/nom", data={"nom": "Chez Paul"}).headers["hx-redirect"] == "/profil"
    assert "Chez Paul" in logged.get("/profil").text and "Chez Paul" in logged.get("/bilan/cave").text
    assert logged.post("/profil/nom", data={"nom": " "}).status_code == 422
    acces.renew_code(conn, "Ma cave")  # l'identifiant de la ligne de commande, lui, ne bouge pas


def test_changer_son_code(logged, conn, cave):
    ancien, cookie = conn.execute("SELECT code FROM cellar").fetchone()["code"], acces.cookie_value(conn, cave)
    r = logged.post("/profil/code")
    nouveau = conn.execute("SELECT code FROM cellar").fetchone()["code"]
    assert nouveau != ancien and nouveau in r.text
    assert acces.cellar_from_cookie(conn, cookie) is None  # les autres appareils sont déconnectés
    logged.cookies.clear()
    logged.cookies.set("acces", acces.cookie_value(conn, cave))
    assert r.cookies["acces"] == acces.cookie_value(conn, cave)
    assert nouveau in logged.get("/profil").text
