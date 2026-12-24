"""La carte des vins : choix, composition, et surtout ce que les invités ne doivent pas voir."""

import re

import pytest

from app import acces, carte, garde, vins

HTMX = {"HX-Request": "true"}
VIDE = dict.fromkeys(vins.CHAMPS) | {"cuvee": "", "appellation": "", "region": "", "couleur": "", "notes": ""}


def ajouter(conn, cave, domaine, appellation="Pauillac", **champs):
    base = {"domaine": domaine, "appellation": appellation, "millesime": 2015, "quantite": 3}
    return vins.ajouter(conn, cave, VIDE | base | champs)


def lignes(conn, cave):
    return {w["domaine"]: w for w in carte.lignes(conn, cave, garde.today())}


def composee(conn, cave, decrire=True):
    return carte.composer(carte.lignes(conn, cave, garde.today()), decrire)


def partager(conn, cave):
    carte.partager(conn, cave)
    return f"/invite/{carte.reglages(conn, cave)['jeton']}"


def test_choix_automatique(conn, cave):
    ajouter(conn, cave, "Bon")
    ajouter(conn, cave, "Bu", quantite=0)
    ajouter(conn, cave, "Étoilé", etoile=1)
    ajouter(conn, cave, "Jeune", garde_debut=2030, garde_fin=2040)
    ajouter(conn, cave, "Fini", garde_debut=2010, garde_fin=2020)
    ajouter(conn, cave, "Sans garde", appellation="", millesime=None)
    sur = {nom: w["sur"] for nom, w in lignes(conn, cave).items()}
    assert sur == {"Bon": True, "Étoilé": False, "Jeune": False, "Fini": False, "Sans garde": True}
    assert lignes(conn, cave)["Jeune"]["raison"] == "Pas avant 2030"


def test_composition(conn, cave):
    ajouter(conn, cave, "Rouge B", "Chinon", couleur="rouge")
    ajouter(conn, cave, "Rouge A", millesime=2015, quantite=1)
    ajouter(conn, cave, "Rouge A", millesime=2012, quantite=1)
    ajouter(conn, cave, "Bulle", "Champagne", quantite=1)
    ajouter(conn, cave, "Flou", "Arbois")
    sections = composee(conn, cave)
    assert [s["titre"] for s in sections] == ["Bulles", "Rouges", "Autres vins"]
    assert [r["nom"] for r in sections[1]["regions"]] == ["Bordeaux", "Loire"]  # l'ordre d'appellations.txt
    (verticale,) = sections[1]["regions"][0]["vins"]
    assert verticale["annees"] == [2012, 2015] and not verticale["derniere"]
    assert sections[0]["regions"][0]["vins"][0]["derniere"]
    assert verticale["textes"] and not composee(conn, cave, decrire=False)[1]["regions"][0]["vins"][0]["textes"]


def test_mot_remplace_le_gout_et_dit_son_millesime(conn, cave):
    ajouter(conn, cave, "A", millesime=2012)
    ajouter(conn, cave, "A", millesime=2015)
    carte.ecrire_mot(conn, cave, lignes(conn, cave)["A"], "Le préféré de Mamie")
    assert composee(conn, cave)[0]["regions"][0]["vins"][0]["textes"] == ["2015 : Le préféré de Mamie"]


def test_page_et_cave_vide(logged, conn, cave):
    assert "Aucune bouteille en cave" in logged.get("/carte").text
    assert "Aucun vin sur la carte" in logged.get("/carte/apercu").text
    ajouter(conn, cave, "Mas A")
    assert "Mas A" in logged.get("/carte").text and "Mas A" in logged.get("/partials/carte").text
    assert 'href="/carte"' in logged.get("/profil").text


def test_retirer_remettre_et_automatique(logged, conn, cave):
    i = ajouter(conn, cave, "Mas A")
    r = logged.post(f"/carte/vins/{i}", headers=HTMX)  # case décochée : rien n'est envoyé
    assert "Gardé pour toi" in r.text and "0 vin</strong>" in r.text and "carte-maj" in r.headers["hx-trigger"]
    assert "Mas A" not in logged.get("/carte/apercu").text
    logged.post(f"/carte/vins/{i}", data={"sur": "1"})
    assert lignes(conn, cave)["Mas A"]["choix"] == ""
    e = ajouter(conn, cave, "Étoilé", etoile=1)
    logged.post(f"/carte/vins/{e}", data={"sur": "1"})
    assert lignes(conn, cave)["Étoilé"]["sur"]
    logged.post("/carte/automatique")
    assert not lignes(conn, cave)["Étoilé"]["sur"]
    assert logged.post("/carte/vins/999", headers=HTMX).status_code == 404


def test_reglages(logged, conn, cave):
    ajouter(conn, cave, "Mas A")
    assert "Puissant" in logged.get("/carte/apercu").text
    logged.post("/carte/reglages", data={"titre": "  Chez <b>nous</b> ", "sous_titre": "x" * 200})
    texte = logged.get("/carte/apercu").text
    assert "Chez &lt;b&gt;nous&lt;/b&gt;" in texte and "x" * 81 not in texte and "Puissant" not in texte


def test_un_choix_survit_a_un_import(conn, cave):
    ajouter(conn, cave, "Mas A")
    carte.choisir(conn, cave, lignes(conn, cave)["Mas A"], sur=False)
    conn.execute("DELETE FROM wine")
    ajouter(conn, cave, "mas  a")
    assert not lignes(conn, cave)["mas  a"]["sur"]
    carte.choisir(conn, cave, lignes(conn, cave)["mas  a"], sur=True)
    assert lignes(conn, cave)["mas  a"]["sur"]


def test_invite_ne_voit_que_la_carte(client, conn, cave):
    prive = {"notes": "Volée à Paul", "prix_achat": 7777, "valeur": 8888, "quantite": 47}
    i = ajouter(conn, cave, "Mas A", **prive)
    ajouter(conn, cave, "Trésor", etoile=1)
    r = client.get(partager(conn, cave))
    code = conn.execute("SELECT code FROM cellar").fetchone()["code"]
    assert r.status_code == 200 and "Mas A" in r.text and "set-cookie" not in r.headers
    assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    visible = re.sub(r"\?v=\w+", "", r.text)
    for secret in ("Trésor", "Volée", "77,77", "88,88", "€", "47", code, "hx-post", "hx-delete", f"/vins/{i}"):
        assert secret not in visible
    assert client.get("/", follow_redirects=False).status_code == 303
    assert client.get("/carte", follow_redirects=False).status_code == 303
    assert client.post("/carte/partage", follow_redirects=False).status_code == 303


def test_composer_ne_sort_que_ces_champs(conn, cave):
    ajouter(conn, cave, "Mas A")
    vin = composee(conn, cave)[0]["regions"][0]["vins"][0]
    assert set(vin) == {"nom", "cuvee", "appellation", "annees", "textes", "derniere"}


def test_lien_en_lecture_seule_et_coupe(logged, conn, cave):
    ajouter(conn, cave, "Mas A")
    assert 'class="qr"' in logged.post("/carte/partage").text
    lien = partager(conn, cave)
    assert lien == partager(conn, cave)  # déjà donné : le même
    assert lien in logged.get("/carte").text
    for methode in ("POST", "PUT", "DELETE"):
        assert logged.request(methode, lien).status_code == 405
    assert "n'ouvre plus rien" in logged.request("DELETE", "/carte/partage").text
    r = logged.get(lien)
    assert r.status_code == 404 and "Mas A" not in r.text
    assert partager(conn, cave) != lien


@pytest.mark.parametrize("jeton", ["None", "x", "%00", "' OR 1=1"])
def test_mauvais_lien(client, conn, cave, jeton):
    carte.regler(conn, cave, titre="Privé")  # une carte jamais partagée n'a pas de jeton
    r = client.get(f"/invite/{jeton}")
    assert r.status_code == 404 and "Privé" not in r.text


def test_isolement_entre_caves(logged, conn, cave):
    autre = acces.create_cellar(conn, "Autre")
    i = ajouter(conn, autre, "Chez l'autre")
    ajouter(conn, cave, "Chez moi")
    assert logged.post(f"/carte/vins/{i}", headers=HTMX).status_code == 404
    assert logged.post(f"/carte/vins/{i}/mot", data={"mot": "x"}, headers=HTMX).status_code == 404
    texte = logged.get(partager(conn, autre)).text  # la cave vient du lien, pas du cookie
    assert "Chez l&#39;autre" in texte and "Chez moi" not in texte


def test_mot(logged, conn, cave):
    i = ajouter(conn, cave, "Mas A")
    r = logged.post(f"/carte/vins/{i}/mot", data={"mot": "<script>" + "y" * 200})
    assert "&lt;script&gt;" in r.text and len(lignes(conn, cave)["Mas A"]["mot"]) == 140
