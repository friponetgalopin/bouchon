"""Page Cave : liste, fiche, formulaire, mouvements."""

import re
from datetime import date

import pytest

from app import casiers, garde, vins

HTMX = {"HX-Request": "true"}
J = date(2026, 12, 1)


def vin(conn, cave, **champs):
    vide = dict.fromkeys(vins.CHAMPS) | {
        "cuvee": "",
        "appellation": "",
        "region": "",
        "couleur": "",
        "notes": "",
        "quantite": 1,
    }
    return vins.ajouter(conn, cave, vide | champs)


def stock(conn, wine_id):
    return conn.execute("SELECT quantite FROM wine WHERE id = ?", (wine_id,)).fetchone()["quantite"]


def test_cave_vide_puis_premiere_bouteille(logged):
    r = logged.get("/").text
    assert "Ma cave" in r and "Ajouter un vin" in r
    for page in ("/horizon", "/bilan/cave", "/repas", "/conseil?q=gigot"):
        assert "data-cave-vide" in logged.get(page).text, page
    r = logged.post("/vins", data={"domaine": "Mas Test", "quantite": "2"})
    assert "Un autre vin" in r.text and "cave-maj" in r.headers["hx-trigger"]
    r = logged.get("/").text
    assert "Mas Test" in r and "data-cave-vide" not in r


def test_liste_filtree(logged, conn, cave):
    for i in range(7):
        vin(conn, cave, domaine=f"Domaine {i}", valeur=1000)
    vin(conn, cave, domaine="Épuisé", quantite=0)
    r = logged.get("/partials/vins", headers=HTMX)
    assert "<html" not in r.text and r.text.count("<li>") == 7 and "Voir le vin épuisé" in r.text
    assert "7 bouteilles" in r.text
    assert (
        garde.euros(4000)
        in logged.get("/partials/vins?domaine=Domaine 1&domaine=Domaine 2&domaine=Domaine 3&domaine=Domaine 4").text
    )
    r = logged.get("/partials/vins?epuises=1&q=epuise")
    assert r.text.count('href="/vins/') == 1 and r.headers["hx-replace-url"] == "/?epuises=1&q=epuise"
    r = logged.get("/partials/vins?q=epuise")
    assert "1 vin épuisé correspond" in r.text and 'href="/?q=epuise&amp;epuises=1"' in r.text
    assert "Rien de tel en cave" in logged.get("/partials/vins?q=zzz").text
    assert "<table>" in logged.get("/?vue=tableau").text
    assert logged.get("/?tri=xx&garde=xx&decennie=²&casier=xx").status_code == 200


def test_groupes_par_urgence(logged, conn, cave):
    for domaine, debut, fin in (
        ("Sans", None, None), ("Jeune", 2030, 2040), ("Point", 2020, 2031), ("Vite", 2020, 2027), ("Passe", 2010, 2020),
    ):  # fmt: skip
        vin(conn, cave, domaine=domaine, garde_debut=debut, garde_fin=fin)
    for i in range(6):
        vin(conn, cave, domaine=f"Autre {i}", garde_fin=2027)
    r = logged.get("/partials/vins").text
    ordre = ["À ouvrir maintenant", "Passe", "Vite", "Prêtes à boire", "Point", "À laisser dormir", "Jeune",
             "Garde à renseigner", "Sans"]  # fmt: skip
    places = [r.index(f">{mot}<") for mot in ordre]
    assert places == sorted(places) and r.count("<li>") == 11  # toute la liste, rien de replié


@pytest.fixture
def rangees(conn, cave):
    """Six vins, dont A réparti entre deux casiers et une bouteille par terre."""
    ids = {}
    for domaine, an, region, couleur, valeur, n in (
        ("A", 2019, "Loire", "rouge", 1000, 4), ("B", 2010, "Bordeaux", "rouge", 5000, 1),
        ("C", None, "", "blanc", None, 1), ("D", 2019, "Loire", "", 2000, 1),
        ("E", 2015, "Alsace", "blanc", 900, 1), ("F", 2020, "Loire", "rouge", 800, 0),
    ):  # fmt: skip
        ids[domaine] = vin(
            conn, cave, domaine=domaine, millesime=an, region=region, couleur=couleur, valeur=valeur, quantite=n
        )
    for nom, n in (("Mur", 2), ("Caisse", 1)):
        rack = casiers.creer(conn, cave, {"nom": nom, "rangees": 1, "colonnes": n, "par_place": 1})
        casiers.ranger(conn, cave, ids["A"], rack, 1, 1, suite=nom == "Mur")
    return ids


def test_trier_toute_la_cave(conn, cave, rangees):
    tous = casiers.situer(conn, cave, vins.tous(conn, cave, J))

    def ordre(tri):
        return [(t, "".join(w["domaine"] for w in g)) for t, g in vins.grouper(tous, tri)]

    vides = [("Épuisées", "F")]
    assert ordre("millesime") == [("2010", "B"), ("2015", "E"), ("2019", "AD"), ("Millésime à renseigner", "C"), *vides]
    assert ordre("region") == [
        ("Alsace", "E"),
        ("Bordeaux", "B"),
        ("Loire", "AD"),
        ("Région à renseigner", "C"),
        *vides,
    ]
    assert ordre("valeur") == [("Valeur de la bouteille", "BDAEC"), *vides]
    assert ordre("domaine") == [("De A à Z", "ABCDE"), *vides]
    assert ordre("casier") == [("Caisse", "A"), ("Mur", "A"), ("À ranger", "ABCDE"), *vides]
    assert [g[0]["quantite"] for _, g in vins.grouper(tous, "casier")][:3] == [1, 2, 1]  # 4 en tout, pas 12
    assert ordre("xyz") == ordre("garde")


def test_filtrer_par_casier_puis_retirer(logged, rangees):
    r = logged.get("/partials/vins?casier=Mur&region=Loire&tri=casier").text
    assert r.count('<li><a href="/vins/') == 3 and ">Mur</h2>" in r  # Caisse, Mur, à ranger
    assert "Retirer : Mur" in r and 'href="/?region=Loire&amp;tri=casier"' in r
    a_ranger = logged.get("/partials/vins", params={"casier": "À ranger", "domaine": "E"}).text
    assert a_ranger.count('<li><a href="/vins/') == 1
    page = logged.get("/?tri=millesime&casier=Mur").text
    assert '<option value="millesime" selected>' in page and 'name="casier" value="Mur" checked' in page


def test_criteres(logged, conn, cave, rangees):
    def trouves(**criteres):
        r = logged.get("/partials/vins", params=criteres).text
        return "".join(re.findall(r"<strong>(\w)</strong>", r))

    assert trouves(decennie="Années 2010") == "ABDE" and trouves(decennie=["Années 2010", "Sans millésime"]) == "ABCDE"
    assert trouves(couleur="blanc", decennie="Années 2010") == "E" and trouves(q="2019") == "AD"
    assert trouves(garde="À ouvrir maintenant") == "" and trouves(garde="Garde à renseigner") == "ABCDE"
    assert trouves(etoile="1") == "" and trouves(domaine="F") == "" and trouves(domaine="F", epuises="1") == "F"
    page = logged.get("/").text
    assert page.index('value="Loire"') < page.index('value="Alsace"')  # la région la plus fournie d'abord
    assert 'value="F"' not in page and 'name="etoile"' not in page  # rien qui mène à une liste vide
    assert "Voir les 8 bouteilles" in page and "Voir la bouteille" in logged.get("/partials/vins?domaine=B").text
    r = logged.get("/partials/vins?couleur=blanc&region=Alsace&tri=valeur").text
    assert 'href="/?tri=valeur">Tout effacer' in r


def test_un_plat_cherche_dans_la_liste_mene_au_conseil(logged, conn, cave):
    for i in range(7):
        vin(conn, cave, domaine=f"Domaine {i}")
    assert 'href="/conseil?q=gigot"' in logged.get("/partials/vins?q=gigot").text
    assert "/conseil" not in logged.get("/partials/vins?q=zzz").text


def test_tri(conn, cave):
    for domaine, fin in (("Béta", 2030), ("alpha", 2028), ("Âlpha", None), ("alpha", 2035)):
        vin(conn, cave, domaine=domaine, garde_fin=fin)
    assert [w["garde_fin"] for w in vins.tous(conn, cave, J)] == [2035, 2028, None, 2030]


def test_ajout(logged, conn, cave):
    r = logged.post(
        "/vins", data={"domaine": " Mas Test ", "quantite": "6", "valeur": "1 106,50 €", "millesime": "2019"}
    )
    assert "Vin ajouté" in r.text and r.headers["hx-trigger"] == "cave-maj"
    w = conn.execute("SELECT * FROM wine").fetchone()
    assert (w["domaine"], w["quantite"], w["valeur"], w["millesime"]) == ("Mas Test", 6, 110650, 2019)
    r = logged.post("/vins", data={"domaine": "Autre"})
    assert "Vin ajouté" in r.text and r.headers["hx-trigger"] == "cave-maj"


def test_ajout_refuse(logged, conn):
    r = logged.post("/vins", data={"domaine": "", "millesime": "abc", "garde_debut": "2030", "garde_fin": "2020"})
    assert (
        "Domaine à indiquer." in r.text and "« abc » n&#39;est pas lisible" in r.text and "à partir de 2030" in r.text
    )
    assert "3 champs à corriger" in r.text
    assert not conn.execute("SELECT 1 FROM wine").fetchone()


def test_verification_en_direct(logged):
    r = logged.post("/partials/vins/verifier", data={"domaine": "X", "garde_fin": "2027"})
    assert "À boire vite" in r.text and "Rien n'est enregistré" not in r.text


def test_doublon(logged, conn, cave):
    a = vin(conn, cave, domaine="Château Alpha", cuvee="Été", millesime=2015)
    saisie = {"domaine": "chateau  ALPHA", "cuvee": "ete", "millesime": "2015"}
    assert "sont déjà en cave" in logged.post("/partials/vins/verifier", data=saisie).text
    assert "sont déjà en cave" not in logged.post(f"/partials/vins/verifier?id={a}", data=saisie).text
    assert "cocher la case" in logged.post("/vins", data=saisie).text
    assert "Vin ajouté" in logged.post("/vins", data=saisie | {"force": "1"}).text


def test_modifier(logged, conn, cave):
    w = vin(conn, cave, domaine="Avant", valeur=1250, prix_achat=1000)
    assert 'value="12,50"' in logged.get(f"/partials/vins/{w}/modifier").text
    r = logged.post(f"/vins/{w}", data={"domaine": "Après", "valeur": "13"})
    assert "fermer-fenetre" in r.headers["hx-trigger"] and not r.text
    r = conn.execute("SELECT * FROM wine").fetchone()
    assert (r["domaine"], r["valeur"], r["prix_achat"], r["quantite"]) == ("Après", 1300, None, 0)
    assert "Domaine à indiquer." in logged.post(f"/vins/{w}", data={}).text


def test_plus_moins_et_annuler(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", cuvee="Rouge", millesime=2019, quantite=1)
    r = logged.post(f"/vins/{w}/boire", data={"commentaire": "Gigot"})
    assert "Une bouteille bue" in r.text and "<html" not in r.text and stock(conn, w) == 0
    m = conn.execute("SELECT * FROM movement").fetchone()
    assert (m["date"], m["mouvement"], m["vin"], m["millesime"], m["nombre"], m["commentaire"], m["wine_id"]) == (
        ("2026-12-01", "sortie", "Mas – Rouge", 2019, 1, "Gigot", w)
    )
    assert "Plus de bouteille de ce vin en cave." in logged.post(f"/vins/{w}/boire").text
    assert conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 1
    assert "Annulé" in logged.post(f"/mouvements/{m['id']}/annuler").text
    assert stock(conn, w) == 1 and not conn.execute("SELECT 1 FROM movement").fetchone()
    assert logged.post(f"/mouvements/{m['id']}/annuler", headers=HTMX).status_code == 409
    assert logged.post(f"/vins/{w}/vol").status_code == 404


def test_mouvement_refuse(conn, cave):
    w = vin(conn, cave, domaine="X", quantite=2)
    with pytest.raises(vins.MouvementRefuse, match="que 2 bouteilles.*en sortir 3"):
        vins.mouvement(conn, cave, w, vins.SORTIE, 3, J)
    with pytest.raises(vins.MouvementRefuse, match="Au moins 1"):
        vins.mouvement(conn, cave, w, vins.ENTREE, 0, J)
    entree = vins.mouvement(conn, cave, w, vins.ENTREE, 6, J)
    vins.mouvement(conn, cave, w, vins.SORTIE, 5, J)
    with pytest.raises(vins.MouvementRefuse, match="déjà ressorties"):
        vins.annuler(conn, cave, entree)
    assert stock(conn, w) == 3


def test_supprimer_garde_le_journal(logged, conn, cave):
    w = vin(conn, cave, domaine="Parti", quantite=2)
    vin(conn, cave, domaine="Reste")
    logged.post(f"/vins/{w}/boire")
    r = logged.delete(f"/vins/{w}")
    assert r.headers["hx-redirect"] == "/" and "toast-suivant" in r.headers["hx-trigger"]
    m = conn.execute("SELECT * FROM movement").fetchone()
    assert m["vin"] == "Parti" and m["wine_id"] is None
    assert logged.delete(f"/vins/{w}").status_code == 404


def test_bouchon(logged, conn, cave):
    choix = logged.get("/partials/bouchon").text
    assert "Boire" in choix and "Ajouter" in choix
    assert "Aucune bouteille en cave" in logged.get("/partials/bouchon/boire").text
    vin(conn, cave, domaine="Tranquille", garde_fin=2050)
    assert "Tranquille" in logged.get("/partials/bouchon/boire").text  # rien d'urgent : toute la cave
    presse = vin(conn, cave, domaine="Presse", garde_fin=2027)
    vin(conn, cave, domaine="Fane", garde_fin=2020)
    vin(conn, cave, domaine="Epuise", garde_fin=2020, quantite=0)
    r = logged.get("/partials/bouchon/boire").text
    assert "À ouvrir en priorité" in r and r.index("Fane") < r.index("Presse")
    assert "Tranquille" not in r and "Epuise" not in r
    assert "Tranquille" in logged.get("/partials/bouchon/boire/vins?q=tranq").text
    assert "Aucun vin en cave" in logged.get("/partials/bouchon/boire/vins?q=epuise").text
    r = logged.get("/partials/bouchon/ajouter").text
    assert "Epuise" in r and "Nouveau vin" in r and f"/vins/{presse}/ajouter" in r
    assert logged.get("/partials/bouchon/vol").status_code == 404
    # Depuis la feuille, la réponse est une confirmation et la liste derrière se rafraîchit.
    r = logged.post(f"/vins/{presse}/boire", headers=HTMX | {"HX-Target": "fenetre-contenu"})
    assert "Une bouteille bue" in r.text and "Annuler" in r.text and r.headers["hx-trigger"] == "cave-maj"


def test_etoile(logged, conn, cave):
    w = vin(conn, cave, domaine="Grand", garde_fin=2026)
    vin(conn, cave, domaine="Petit", garde_fin=2026)
    assert "Vin exceptionnel" not in logged.get(f"/vins/{w}").text
    assert "Vin exceptionnel" in logged.post(f"/vins/{w}/etoile", data={"etoile": "1"}).text
    r = logged.get("/partials/bouchon/boire").text  # jamais proposé, toujours trouvable
    assert "Petit" in r and "Grand" not in r
    assert "Grand" in logged.get("/partials/bouchon/boire/vins?q=grand").text
    logged.post(f"/vins/{w}", data={"domaine": "Grand", "quantite": "1"})  # modifier garde l'étoile
    assert "Vin exceptionnel" in logged.get("/").text
    assert "Vin exceptionnel" not in logged.post(f"/vins/{w}/etoile", data={"etoile": "0"}).text
