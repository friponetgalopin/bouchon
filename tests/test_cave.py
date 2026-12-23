"""Page Cave : liste, fiche, formulaire, mouvements."""

from datetime import date

import pytest

from app import garde, vins

HTMX = {"HX-Request": "true"}
J = date(2026, 12, 1)


def vin(conn, cave, **champs):
    vide = dict.fromkeys(vins.CHAMPS) | {"cuvee": "", "appellation": "", "region": "", "notes": "", "quantite": 1}
    return vins.ajouter(conn, cave, vide | champs)


def stock(conn, wine_id):
    return conn.execute("SELECT quantite FROM wine WHERE id = ?", (wine_id,)).fetchone()["quantite"]


def test_accueil_puis_exemple(logged, conn):
    assert "Ta cave est vide" in logged.get("/").text
    r = logged.post("/exemple")
    assert "Château Exemple" in r.text and "Passé" in r.text
    logged.post("/exemple")  # sans effet dans une cave déjà remplie
    assert conn.execute("SELECT count(*) FROM wine").fetchone()[0] == 3


def test_liste_filtree_et_paquets(logged, conn, cave):
    for i in range(35):
        vin(conn, cave, domaine=f"Domaine {i:02}", valeur=1000)
    vin(conn, cave, domaine="Épuisé", quantite=0)
    r = logged.get("/partials/vins", headers=HTMX)
    assert "<html" not in r.text and r.text.count('class="carte"') == 30 and "Afficher plus (5 restants)" in r.text
    assert garde.euros(35000) in r.text
    assert logged.get("/partials/vins?n=60").text.count('class="carte"') == 35
    r = logged.get("/partials/vins?f=1&q=epuise")  # case « Masquer » décochée
    assert r.text.count('class="carte"') == 1 and r.headers["hx-replace-url"] == "/?f=1&q=epuise"
    r = logged.get("/partials/vins?q=epuise")
    assert "1 ligne à 0 bouteille correspond" in r.text and 'href="/?f=1&amp;q=epuise"' in r.text
    assert "Aucun vin ne correspond" in logged.get("/partials/vins?q=zzz").text
    assert "<table>" in logged.get("/?vue=tableau").text
    assert logged.get("/?n=abc&de=xx&a=²").status_code == 200


def test_tri(conn, cave):
    for domaine, fin in (("Béta", 2030), ("alpha", 2028), ("Âlpha", None), ("alpha", 2035)):
        vin(conn, cave, domaine=domaine, garde_fin=fin)
    assert [w["garde_fin"] for w in vins.tous(conn, cave, J)] == [2035, 2028, None, 2030]


def test_ajout(logged, conn, cave):
    r = logged.post(
        "/vins", data={"domaine": " Mas Test ", "quantite": "6", "valeur": "1 106,50 €", "millesime": "2019"}
    )
    assert r.headers["hx-redirect"] == "/"
    w = conn.execute("SELECT * FROM wine").fetchone()
    assert (w["domaine"], w["quantite"], w["valeur"], w["millesime"]) == ("Mas Test", 6, 110650, 2019)
    r = logged.post("/vins", data={"domaine": "Autre"})
    assert "Vin ajouté." in r.text and r.headers["hx-trigger"] == "cave-maj"


def test_ajout_refuse(logged, conn):
    r = logged.post("/vins", data={"domaine": "", "millesime": "abc", "garde_debut": "2030", "garde_fin": "2020"})
    assert (
        "Indique le domaine." in r.text and "« abc » n&#39;est pas lisible" in r.text and "en 2030 ou après" in r.text
    )
    assert "corrige les 3 champs" in r.text
    assert not conn.execute("SELECT 1 FROM wine").fetchone()


def test_verification_en_direct(logged):
    r = logged.post("/partials/vins/verifier", data={"domaine": "X", "garde_fin": "2027"})
    assert "À boire vite" in r.text and "Rien n'est enregistré" not in r.text


def test_doublon(logged, conn, cave):
    a = vin(conn, cave, domaine="Château Alpha", cuvee="Été", millesime=2015)
    saisie = {"domaine": "chateau  ALPHA", "cuvee": "ete", "millesime": "2015"}
    assert "déjà une ligne" in logged.post("/partials/vins/verifier", data=saisie).text
    assert "déjà une ligne" not in logged.post(f"/partials/vins/verifier?id={a}", data=saisie).text
    assert "coche la case" in logged.post("/vins", data=saisie).text
    assert "Vin ajouté." in logged.post("/vins", data=saisie | {"force": "1"}).text


def test_modifier(logged, conn, cave):
    w = vin(conn, cave, domaine="Avant", valeur=1250, prix_achat=1000)
    assert 'value="12,50"' in logged.get(f"/partials/vins/{w}/modifier").text
    assert "Vin modifié." in logged.post(f"/vins/{w}", data={"domaine": "Après", "valeur": "13"}).text
    r = conn.execute("SELECT * FROM wine").fetchone()
    assert (r["domaine"], r["valeur"], r["prix_achat"], r["quantite"]) == ("Après", 1300, None, 0)
    assert "Indique le domaine." in logged.post(f"/vins/{w}", data={}).text


def test_plus_moins_et_annuler(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", cuvee="Rouge", millesime=2019, quantite=1)
    r = logged.post(f"/vins/{w}/sortie", data={"commentaire": "Gigot"})
    assert "Sortie enregistrée dans le journal." in r.text and stock(conn, w) == 0
    m = conn.execute("SELECT * FROM movement").fetchone()
    assert (m["date"], m["mouvement"], m["vin"], m["millesime"], m["nombre"], m["commentaire"], m["wine_id"]) == (
        ("2026-12-01", "sortie", "Mas – Rouge", 2019, 1, "Gigot", w)
    )
    assert "Stock insuffisant : 0 bouteille(s) en cave, sortie de 1 refusée." in logged.post(f"/vins/{w}/sortie").text
    assert conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 1
    assert "stock rétabli" in logged.post(f"/mouvements/{m['id']}/annuler").text
    assert stock(conn, w) == 1 and not conn.execute("SELECT 1 FROM movement").fetchone()
    assert logged.post(f"/mouvements/{m['id']}/annuler", headers=HTMX).status_code == 409
    assert logged.post(f"/vins/{w}/vol").status_code == 404


def test_mouvement_refuse(conn, cave):
    w = vin(conn, cave, domaine="X", quantite=2)
    with pytest.raises(vins.MouvementRefuse, match="2 bouteille.*sortie de 3 refusée"):
        vins.mouvement(conn, cave, w, vins.SORTIE, 3, J)
    with pytest.raises(vins.MouvementRefuse, match="au moins 1"):
        vins.mouvement(conn, cave, w, vins.ENTREE, 0, J)
    entree = vins.mouvement(conn, cave, w, vins.ENTREE, 6, J)
    vins.mouvement(conn, cave, w, vins.SORTIE, 5, J)
    with pytest.raises(vins.MouvementRefuse, match="déjà ressorties"):
        vins.annuler(conn, cave, entree)
    assert stock(conn, w) == 3


def test_supprimer_garde_le_journal(logged, conn, cave):
    w = vin(conn, cave, domaine="Parti", quantite=2)
    vin(conn, cave, domaine="Reste")
    logged.post(f"/vins/{w}/sortie")
    r = logged.delete(f"/vins/{w}")
    assert r.status_code == 200 and "fermer-fenetre" in r.headers["hx-trigger"]
    m = conn.execute("SELECT * FROM movement").fetchone()
    assert m["vin"] == "Parti" and m["wine_id"] is None
    assert logged.delete(f"/vins/{w}").status_code == 404


def test_boire_ou_ranger(logged, conn, cave):
    assert "Aucune bouteille en cave" in logged.get("/partials/bouteille").text
    vin(conn, cave, domaine="Tranquille", garde_fin=2050)
    assert "Tranquille" in logged.get("/partials/bouteille").text  # rien d'urgent : toute la cave
    presse = vin(conn, cave, domaine="Presse", garde_fin=2027)
    vin(conn, cave, domaine="Fane", garde_fin=2020)
    vin(conn, cave, domaine="Epuise", garde_fin=2020, quantite=0)
    r = logged.get("/partials/bouteille").text
    assert "À ouvrir en priorité" in r and r.index("Fane") < r.index("Presse")
    assert "Tranquille" not in r and "Epuise" not in r
    assert "Tranquille" in logged.get("/partials/bouteille/vins?q=tranq").text
    assert "Aucun vin en stock" in logged.get("/partials/bouteille/vins?q=epuise").text
    r = logged.get("/partials/bouteille/vins?sens=entree").text
    assert "Epuise" in r and "Ajouter un nouveau vin" in r and f"/vins/{presse}/entree" in r
