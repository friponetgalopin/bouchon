"""Le rayon « Autres bouteilles » : saisie libre, compteur, cloisonnement, export, et rien dans les pages de vin."""

import pytest
from cave_type import remplir

from app import autres, export
from tests.test_import import CAVE, xlsx

RHUM = {"nom": "Rhum d'Ulysse", "genre": "rhum", "quantite": "2", "notes": "=Entamée"}


@pytest.fixture
def rhum(logged, conn, cave):
    logged.post("/autres", data=RHUM)
    return autres.tous(conn, cave)[0]["id"]


def sans_id(conn, cave):
    return [tuple(b[c] for c in autres.CHAMPS) for b in autres.tous(conn, cave)]


def test_ajouter_avec_un_nom_seulement(logged, conn, cave):
    assert "tout ce qui n'est pas du vin" in logged.get("/autres").text
    formulaire = logged.get("/partials/autres/nouvelle").text
    assert "datalist" not in formulaire and "connus" not in formulaire  # rien ne remplit le nom
    r = logged.post("/autres", data={"nom": "Sirop", "quantite": "1"})
    assert "fermer-fenetre" in r.headers["HX-Trigger"]
    assert sans_id(conn, cave) == [("Sirop", "", 1, "")]
    assert "Sirop" in logged.get("/autres").text


def test_saisie_refusee(logged, conn, cave, rhum):
    for url in ("/autres", f"/autres/{rhum}"):
        assert "Nom à indiquer" in logged.post(url, data={"nom": " "}).text
        assert "pas lisible" in logged.post(url, data={"nom": "X", "quantite": "deux"}).text
        assert "Nombre positif" in logged.post(url, data={"nom": "X", "quantite": "-1"}).text
    assert sans_id(conn, cave) == [("Rhum d'Ulysse", "rhum", 2, "=Entamée")]


def test_rangees_par_categorie(logged, conn, cave):
    for nom, genre in (("A", ""), ("B", "poiré"), ("C", "Cidre"), ("D", "rhum"), ("E", "Rhum"), ("F", "Hydromel")):
        autres.ajouter(conn, cave, {"nom": nom, "genre": genre, "quantite": 1, "notes": ""})
    groupes = [(titre, "".join(b["nom"] for b in g)) for titre, g in autres.par_genre(autres.tous(conn, cave))]
    assert groupes == [("Rhum", "DE"), ("Cidre", "C"), ("Hydromel", "F"), ("poiré", "B"), ("Sans catégorie", "A")]
    assert "2 bouteilles" in logged.get("/autres").text
    formulaire = logged.get("/partials/autres/nouvelle").text
    assert all(f"data-genre>{g}</button>" in formulaire for g in autres.GENRES)


def test_modifier_compter_supprimer(logged, conn, cave, rhum):
    assert "=Entamée</textarea>" in logged.get(f"/partials/autres/{rhum}").text
    logged.post(f"/autres/{rhum}", data=RHUM | {"nom": "Rhum vieux", "quantite": "1"})
    for _ in range(2):  # le second ne descend pas sous zéro
        r = logged.post(f"/autres/{rhum}/moins")
    assert "Rhum vieux" in r.text and "epuisee" in r.text and autres.un(conn, cave, rhum)["quantite"] == 0
    logged.post(f"/autres/{rhum}/plus")
    assert autres.un(conn, cave, rhum)["quantite"] == 1
    assert logged.post(f"/autres/{rhum}/ailleurs").status_code == 404
    logged.delete(f"/autres/{rhum}")
    assert not autres.tous(conn, cave)


def test_une_autre_cave_ne_voit_ni_ne_touche_rien(logged, conn, cave):
    voisine = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'autre-code')").lastrowid
    autres.ajouter(conn, voisine, RHUM | {"quantite": 2})
    i = autres.tous(conn, voisine)[0]["id"]
    assert "Ulysse" not in logged.get("/autres").text
    assert logged.get(f"/partials/autres/{i}").status_code == 404
    for url in (f"/autres/{i}", f"/autres/{i}/moins"):
        assert logged.post(url, data=RHUM).status_code == 404
    assert logged.delete(f"/autres/{i}").status_code == 404
    assert sans_id(conn, voisine) == [("Rhum d'Ulysse", "rhum", 2, "=Entamée")]


def test_ferme_sans_code(client):
    assert client.get("/autres", follow_redirects=False).status_code == 303
    assert client.post("/autres", data=RHUM, follow_redirects=False).status_code == 303


def test_absente_de_toutes_les_pages_de_vin(logged, conn, cave):
    remplir(conn, cave)
    pages = ("/casiers", "/horizon", "/bilan", "/bilan/cave", "/bilan/journal", "/profil", "/carnet",
             "/conseil?q=dessert", "/repas?menu=Gigot&convives=4", "/carte", "/aveugle", "/api/hors-ligne",
             "/partials/bouchon/boire/vins?q=rhum")  # fmt: skip
    avant = {url: logged.get(url).text for url in pages}
    logged.post("/autres", data=RHUM)
    for url in pages:
        assert logged.get(url).text == avant[url], url


def test_trouvee_dans_la_liste_en_cave(logged, conn, cave, rhum):
    remplir(conn, cave)
    assert "Rhum d&#39;Ulysse" in logged.get("/").text and "Rhum d&#39;Ulysse" in logged.get("/?q=ulysse").text
    assert "Ulysse" not in logged.get("/?q=corbieres").text and "Ulysse" not in logged.get("/?region=Loire").text
    assert "/partials/autres/nouvelle" in logged.get("/partials/bouchon/ajouter").text


def test_export_et_import(logged, conn, cave, rhum):
    autres.ajouter(conn, cave, {"nom": "Cidre", "genre": "", "quantite": 0, "notes": ""})
    avant = sans_id(conn, cave)
    fichier = {"fichier": ("cave.xlsx", export.classeur(conn, cave))}
    logged.post(f"/autres/{rhum}/moins")
    r = logged.post("/donnees/import", files=fichier)
    assert "les autres bouteilles actuelles (2 lignes)" in r.text and "Case de confirmation à cocher" in r.text
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier, data={"confirme": "1"}).text
    assert sans_id(conn, cave) == avant
    # Un tableur de vin seul laisse le rayon tranquille, même s'il a un onglet « Autres » sans rapport.
    r = logged.post("/donnees/import", files=xlsx(Cave=CAVE, Autres=[["Divers"], ["x"]]), data={"confirme": "1"})
    assert "Tableur importé" in r.text and sans_id(conn, cave) == avant


def test_import_mal_rempli(logged, conn, cave):
    lignes = [["Nom", "Type", "Quantité"], ["Gin", "gin", None], [None, "bière", 6], ["Porter", "bière", -2]]
    fichier = xlsx(**{"Autres bouteilles": lignes})
    r = logged.post("/donnees/apercu", files=fichier).text
    assert "nom vide, ligne non reprise" in r and "quantité refusée « -2 »" in r
    logged.post("/donnees/import", files=fichier)
    assert sans_id(conn, cave) == [("Gin", "gin", 0, "")]
