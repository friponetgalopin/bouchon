"""Ce qui se joue entre les pistes : une bouteille bue d'où que ce soit, puis l'annulation, et les liens."""

import re

import pytest
from cave_type import remplir

from app import casiers, conseil, degustation, garde, vins

HTMX = {"HX-Request": "true", "HX-Target": "fenetre-contenu"}


@pytest.fixture
def rangee(conn, cave):
    """La cave type, avec le Pauillac (3 bouteilles) et le Chablis (6) rangés dans un casier."""
    remplir(conn, cave)
    rack = casiers.creer(conn, cave, {"nom": "Mur", "rangees": 3, "colonnes": 6, "par_place": 1})
    ids = {r["domaine"].split()[-1]: r["id"] for r in conn.execute("SELECT id, domaine FROM wine")}
    casiers.ranger(conn, cave, ids["Pradel"], rack, 1, 1, suite=True)
    casiers.ranger(conn, cave, ids["Collin"], rack, 2, 1, suite=True)
    return ids


def etat(conn, cave, wine_id):
    """(stock, places occupées, lignes de journal)"""
    w = vins.un(conn, cave, wine_id)
    journal = conn.execute("SELECT count(*) FROM movement WHERE wine_id = ?", (wine_id,)).fetchone()[0]
    return w["quantite"], len(casiers.places(conn, cave).get(wine_id, [])), journal


def test_bue_depuis_le_conseil_puis_annulee(logged, conn, cave, rangee):
    pauillac = rangee["Pradel"]
    page = logged.get(f"/conseil?q=gigot&vin={pauillac}").text
    assert "Mur A1, A2, A3" in page  # où aller la chercher
    r = logged.post(f"/vins/{pauillac}/boire", data={"commentaire": "Avec le gigot"}, headers=HTMX)
    assert "Prise en <strong>Mur A3</strong>" in r.text and f"/carnet/noter?vin={pauillac}" in r.text
    assert etat(conn, cave, pauillac) == (2, 2, 1)
    assert 'value="le gigot"' in logged.get(f"/carnet/noter?vin={pauillac}").text  # le plat suit dans le carnet
    assert "Domaine Pradel" in logged.get("/carnet").text and "a-noter" in logged.get("/carnet").text
    logged.post(f"/mouvements/{re.search(r'/mouvements/([0-9]+)/annuler', r.text)[1]}/annuler", headers=HTMX)
    assert etat(conn, cave, pauillac) == (3, 3, 0)
    assert "Domaine Pradel" not in logged.get("/carnet").text


def test_repas_sorti_puis_annule(logged, conn, cave, rangee):
    chablis, pauillac = rangee["Collin"], rangee["Pradel"]
    envoi = {"menu": "Huîtres\nGigot", "convives": "6", "vins": f"{chablis}.{pauillac}"}
    page = logged.get("/repas", params=envoi).text
    assert "Mur B1, B2, B3, B4, B5, B6" in page and "Mur A1, A2, A3" in page
    r = logged.post("/repas/sortir", data=envoi, headers=HTMX)
    assert "Prise en Mur B6" in r.text and "Prises en Mur A2, A3" in r.text
    assert etat(conn, cave, chablis) == (5, 5, 1) and etat(conn, cave, pauillac) == (1, 1, 1)
    mouvements = re.search(r'"mouvements": "([0-9.]+)"', r.text)[1]
    assert logged.post("/repas/annuler", data={"mouvements": mouvements}, headers=HTMX).status_code == 200
    assert etat(conn, cave, chablis) == (6, 6, 0) and etat(conn, cave, pauillac) == (3, 3, 0)


def test_repas_renvoye_apres_une_coupure_ne_compte_qu_une_fois(logged, conn, cave, rangee):
    envoi = {"menu": "Huîtres", "convives": "2", "vins": str(rangee["Collin"])}
    for _ in range(2):
        assert logged.post("/repas/sortir", data=envoi, headers=HTMX | {"X-Geste": "abcdefgh"}).status_code == 200
    assert etat(conn, cave, rangee["Collin"]) == (5, 5, 1)


def test_bue_sans_reseau_puis_annulee(logged, conn, cave, rangee):
    pauillac = rangee["Pradel"]
    copie = {v["id"]: v for v in logged.get("/api/hors-ligne").json()["vins"]}
    assert casiers.dire(copie[pauillac]["places"]) == "Mur A1, A2, A3"
    geste = {"cave": cave, "cle": "cle-hors-ligne", "geste": "boire", "vin": pauillac, "jour": "2026-11-30"}
    for _ in range(2):  # renvoyé : ne libère pas une seconde place
        assert casiers.dire(logged.post("/api/gestes", json=geste).json()["vin"]["places"]) == "Mur A1, A2"
    assert etat(conn, cave, pauillac) == (2, 2, 1)
    assert "le 30 nov." in logged.get("/carnet").text
    rendu = logged.post("/api/gestes", json=geste | {"annule": True}).json()["vin"]
    assert casiers.dire(rendu["places"]) == "Mur A1, A2, A3"
    assert etat(conn, cave, pauillac) == (3, 3, 0)


def test_bue_depuis_les_casiers(logged, conn, cave, rangee):
    pauillac = rangee["Pradel"]
    place = casiers.places(conn, cave)[pauillac][0]["id"]
    r = logged.post(f"/casiers/places/{place}/boire", headers=HTMX)
    assert "Prise en <strong>Mur A1</strong>" in r.text and f"/carnet/noter?vin={pauillac}" in r.text
    assert "Elle était ailleurs" not in r.text  # la place vient d'être touchée du doigt


def test_le_conseil_tient_compte_du_carnet(logged, conn, cave, rangee):
    for appellation, note in (("Morgon", 5), ("Fleurie", 5), ("Pauillac", 1), ("Margaux", 1), ("Pomerol", 1)):
        saisie = {"domaine": f"D {appellation}", "appellation": appellation, "note": note, "date": "2026-11-20"}
        logged.post("/carnet", data=saisie, headers=HTMX)
    tous = {w["id"]: w for w in degustation.juger(conn, cave, vins.tous(conn, cave, garde.today()), 2026)}
    dits = {n: conseil._gouts(tous[rangee[n]]) for n in ("Joly", "Pradel")}
    assert dits["Joly"][0].points > 0 and "Proche de tes meilleures notes" in dits["Joly"][0].dit
    assert dits["Pradel"][0].points < 0 and "Loin de tes meilleures notes" in dits["Pradel"][0].dit
    assert "Proche de tes meilleures notes" in logged.get("/conseil?q=charcuterie").text


def test_chaque_page_dit_ou_elle_est(logged, conn, cave, rangee):
    """L'onglet marqué, et le retour vers lui quand la page n'est pas l'onglet lui-même."""
    pages = {
        "/": ("/casiers", "/autres", "/aveugle", "/horizon", "/bilan/cave"),
        "/conseil": ("/repas",),
        "/carnet": ("/bilan", "/bilan/journal"),
        "/profil": ("/carte",),
    }
    for onglet, autres in pages.items():
        for url in (onglet, *autres):
            texte = logged.get(url).text
            assert re.findall(r'<a href="([^"]+)" aria-current="page"', texte) == [onglet], url
            assert (f'class="vin-nav retour"><a href="{onglet}"' in texte) == (url != onglet), url
    assert 'href="/casiers"' in logged.get("/profil").text


def test_la_carte_des_invites_ne_dit_ni_place_ni_avis(client, conn, cave, rangee):
    from app import carte

    carte.partager(conn, cave)
    texte = client.get(f"/invite/{carte.reglages(conn, cave)['jeton']}").text
    assert "Domaine Pradel" in texte and "Mur" not in texte
    assert "attente.js" not in texte and "hors_ligne.js" not in texte  # rien ne s'installe chez les invités
