"""Le plan des casiers : ranger, déplacer, et rester juste quand le stock change ailleurs."""

import sqlite3

import pytest
from test_cave import HTMX, vin

from app import acces, casiers, config, db, vins
from app.lecture import COLONNES
from app.routes.donnees import enregistrer

MUR = {"nom": "Mur", "rangees": 3, "colonnes": 4, "par_place": 1}
FEUILLE = HTMX | {"HX-Target": "fenetre-contenu"}


@pytest.fixture
def mur(conn, cave):
    return casiers.creer(conn, cave, MUR)


def ou(conn, cave, wine_id):
    return casiers.dire(casiers.places(conn, cave).get(wine_id, []))


def dernier(conn):
    return conn.execute("SELECT max(id) FROM movement").fetchone()[0]


def test_ranger_a_la_suite(conn, cave, mur):
    a, b = vin(conn, cave, domaine="A", quantite=1), vin(conn, cave, domaine="B", quantite=9)
    casiers.ranger(conn, cave, a, mur, 2, 4)
    casiers.ranger(conn, cave, b, mur, 2, 3)
    assert len(casiers.ranger(conn, cave, b, mur, 2, 1, suite=True)) == 6  # B1, B2, puis C1 à C4
    assert ou(conn, cave, b) == "Mur B1, B2, B3, C1, C2, C3, C4"
    with pytest.raises(casiers.RangementRefuse, match="plus de place ici"):
        casiers.ranger(conn, cave, b, mur, 2, 4)
    with pytest.raises(casiers.RangementRefuse, match="déjà rangées"):
        casiers.ranger(conn, cave, a, mur, 1, 1)
    with pytest.raises(casiers.RangementRefuse, match="n'existe plus"):
        casiers.ranger(conn, cave, b, mur, 4, 1)


def test_compartiments_et_caisse(conn, cave):
    r = casiers.creer(conn, cave, {"nom": "Caisse", "rangees": 1, "colonnes": 1, "par_place": 6})
    w, x = vin(conn, cave, domaine="A", quantite=8), vin(conn, cave, domaine="B", quantite=1)
    assert len(casiers.ranger(conn, cave, w, r, 1, 1, suite=True)) == 6
    assert ou(conn, cave, w) == "Caisse (6)"
    mur = casiers.creer(conn, cave, MUR)
    [slot] = casiers.ranger(conn, cave, x, mur, 1, 1)
    with pytest.raises(casiers.RangementRefuse, match="plus de place"):  # pas d'échange avec un lot
        casiers.deplacer(conn, cave, slot, r, 1, 1)


def test_deplacer_echange_et_revient(conn, cave, mur):
    a, b = vin(conn, cave, domaine="A"), vin(conn, cave, domaine="B")
    [s] = casiers.ranger(conn, cave, a, mur, 1, 1)
    casiers.ranger(conn, cave, b, mur, 1, 2)
    fait = casiers.deplacer(conn, cave, s, mur, 1, 2)
    assert fait["echange"] and (ou(conn, cave, a), ou(conn, cave, b)) == ("Mur A2", "Mur A1")
    casiers.deplacer(conn, cave, s, *fait["avant"])
    assert (ou(conn, cave, a), ou(conn, cave, b)) == ("Mur A1", "Mur A2")


def test_boire_ailleurs_libere_puis_annuler_rend(logged, conn, cave, mur):
    w = vin(conn, cave, domaine="A", quantite=3)
    casiers.ranger(conn, cave, w, mur, 1, 1)
    casiers.ranger(conn, cave, w, mur, 1, 2)
    r = logged.post(f"/vins/{w}/boire")  # la troisième, pas rangée, part la première
    assert "Prise parmi les bouteilles à ranger" in r.text and ou(conn, cave, w) == "Mur A1, A2"
    r = logged.post(f"/vins/{w}/boire")
    assert "Prise en <strong>Mur A2" in r.text and ou(conn, cave, w) == "Mur A1"
    r = logged.post(f"/casiers/sorties/{dernier(conn)}", data={"place": casiers.places(conn, cave)[w][0]["id"]})
    assert "Prise en <strong>Mur A1" in r.text and ou(conn, cave, w) == "Mur A2"
    logged.post(f"/vins/{w}/boire")
    assert ou(conn, cave, w) == ""
    logged.post(f"/mouvements/{dernier(conn)}/annuler")
    assert ou(conn, cave, w) == "Mur A2"
    logged.post(f"/mouvements/{dernier(conn)}/annuler")
    assert ou(conn, cave, w) == "Mur A1, A2"


def test_annuler_quand_la_place_est_reprise(conn, cave, mur):
    a, b = vin(conn, cave, domaine="A"), vin(conn, cave, domaine="B")
    casiers.ranger(conn, cave, a, mur, 1, 1)
    m = vins.mouvement(conn, cave, a, vins.SORTIE, 1, casiers.garde.today())
    casiers.ranger(conn, cave, b, mur, 1, 1)
    vins.annuler(conn, cave, m)
    assert ou(conn, cave, b) == "Mur A1" and ou(conn, cave, a) == ""


def test_racheter_ne_ressuscite_pas_une_place(conn, cave, mur):
    a = vin(conn, cave, domaine="A")
    casiers.ranger(conn, cave, a, mur, 1, 1)
    vins.mouvement(conn, cave, a, vins.SORTIE, 1, casiers.garde.today())
    achat = vins.mouvement(conn, cave, a, vins.ENTREE, 2, casiers.garde.today())
    assert ou(conn, cave, a) == ""
    casiers.ranger(conn, cave, a, mur, 1, 1, suite=True)
    vins.annuler(conn, cave, achat)  # les bouteilles n'ont jamais existé, leurs places non plus
    assert ou(conn, cave, a) == ""


def test_corriger_vers_pas_rangee(conn, cave, mur):
    w = vin(conn, cave, domaine="A", quantite=2)
    [s] = casiers.ranger(conn, cave, w, mur, 1, 1)
    m = vins.mouvement(conn, cave, w, vins.SORTIE, 1, casiers.garde.today(), place=s)
    assert ou(conn, cave, w) == "" and casiers.quittee(conn, cave, m) == "Mur A1"
    casiers.designer(conn, cave, m, None)
    assert ou(conn, cave, w) == "Mur A1" and casiers.quittee(conn, cave, m) == ""
    m = vins.mouvement(conn, cave, w, vins.SORTIE, 1, casiers.garde.today())
    with pytest.raises(casiers.RangementRefuse, match="choisis une place"):
        casiers.designer(conn, cave, m, None)
    assert casiers.quittee(conn, cave, m) == "Mur A1"  # refus : rien n'a bougé


def test_modifier_et_supprimer_un_vin(logged, conn, cave, mur):
    w = vin(conn, cave, domaine="A", quantite=3)
    casiers.ranger(conn, cave, w, mur, 1, 1, suite=True)
    logged.post(f"/vins/{w}", data={"domaine": "A", "quantite": "1"})
    assert ou(conn, cave, w) == "Mur A1"
    logged.delete(f"/vins/{w}")
    assert not conn.execute("SELECT 1 FROM slot").fetchone()


def test_import_garde_le_plan(conn, cave, mur):
    a, b = vin(conn, cave, domaine="Château A", millesime=2015, quantite=2), vin(conn, cave, domaine="B")
    casiers.ranger(conn, cave, a, mur, 1, 1, suite=True)
    casiers.ranger(conn, cave, b, mur, 3, 1)

    class Table:
        lignes = [dict(conn.execute("SELECT * FROM wine WHERE id = ?", (a,)).fetchone()) | {"quantite": 1}]

    enregistrer(conn, cave, dict.fromkeys(COLONNES) | {"cave": Table}, "ajouter")
    neuf = conn.execute("SELECT id FROM wine").fetchone()["id"]
    assert neuf != a and {k: casiers.dire(v) for k, v in casiers.places(conn, cave).items()} == {neuf: "Mur A1"}


def test_retrecir_un_casier(logged, conn, cave, mur):
    w = vin(conn, cave, domaine="A")
    casiers.ranger(conn, cave, w, mur, 3, 4)
    r = logged.post(f"/casiers/{mur}", data=MUR | {"colonnes": "2"})
    assert "Trop petit" in r.text and "Mur C4" in r.text
    assert casiers.un(conn, cave, mur)["colonnes"] == 4
    assert "Casier modifi" in logged.post(f"/casiers/{mur}", data=MUR | {"nom": "Est"}).headers["hx-trigger"]
    logged.delete(f"/casiers/{mur}")
    assert not conn.execute("SELECT 1 FROM slot").fetchone() and vins.un(conn, cave, w)["quantite"] == 1


def test_parcours(logged, conn, cave):
    assert "Aucun casier pour l'instant" in logged.get("/casiers").text
    r = logged.post("/casiers", data={"nom": "", "rangees": "x", "colonnes": "99", "par_place": "1"})
    assert "Donne un nom" in r.text and "de 1 à 26" in r.text and "de 1 à 30" in r.text
    assert logged.post("/casiers", data=MUR).headers["hx-retarget"] == "#plan"  # sinon la feuille se rouvre
    assert "déjà un casier de ce nom" in logged.post("/casiers", data=MUR | {"nom": "mur"}).text
    mur = casiers.tous(conn, cave)[0]["id"]
    w = vin(conn, cave, domaine="Mas d'Été", millesime=2019, quantite=3)
    assert "3 bouteilles à ranger" in logged.get("/casiers").text
    assert "Ranger ici Mas" in logged.get(f"/partials/casiers/{mur}/1/1").text
    r = logged.post(f"/casiers/{mur}/1/1/ranger", data={"vin": w})
    assert "Rangée en Mur A1" in r.text and "Encore 2 bouteilles" in r.text
    assert r.headers["hx-replace-url"] == f"/casiers?ranger={w}"
    r = logged.post(f"/casiers/{mur}/1/2/ranger", data={"vin": w, "suite": "1"})
    assert "2 bouteilles rangées" in r.text and r.headers["hx-replace-url"] == "/casiers"
    assert "Mur A1, A2, A3" in logged.get("/partials/casiers?q=ete").text
    assert "Mur A1, A2, A3" in logged.get("/partials/bouchon/boire").text
    s = casiers.places(conn, cave)[w][1]["id"]
    assert "Touche la nouvelle place" in logged.get(f"/casiers?deplacer={s}").text
    r = logged.post(f"/casiers/places/{s}/boire", headers=FEUILLE)
    assert "Une bouteille bue" in r.text and "Mur A2" in r.text and r.headers["hx-trigger"] == "cave-maj"
    assert logged.post(f"/casiers/places/{s}/boire", headers=FEUILLE).status_code == 409  # double toucher
    assert vins.un(conn, cave, w)["quantite"] == 2 and ou(conn, cave, w) == "Mur A1, A3"


def test_chaque_cave_ses_casiers(logged, conn, cave, mur):
    autre = acces.create_cellar(conn, "Autre")
    w = vin(conn, autre, domaine="Secret")
    r = casiers.creer(conn, autre, MUR)
    [s] = casiers.ranger(conn, autre, w, r, 1, 1)
    assert "Secret" not in logged.get("/casiers").text
    assert logged.get(f"/partials/casiers/{r}/1/1").status_code == 404
    assert logged.get(f"/partials/casiers/{r}/modifier").status_code == 404
    assert logged.delete(f"/casiers/{r}").status_code == 404
    for url, data in (
        (f"/casiers/{mur}/1/1/ranger", {"vin": w}), (f"/casiers/{r}/1/2/ranger", {"vin": w}),
        (f"/casiers/{mur}/1/1/deplacer", {"place": s}), ("/casiers/retirer", {"place": s}),
        (f"/casiers/places/{s}/boire", {}),
    ):  # fmt: skip
        assert logged.post(url, data=data, headers=HTMX).status_code == 409, url
    assert ou(conn, autre, w) == "Mur A1"


def test_cave_existante_sans_perte(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    monkeypatch.setattr(db, "SCHEMA", db.SCHEMA[: db.SCHEMA.index("-- Un casier")])
    db.init()
    old = sqlite3.connect(config.DB_PATH)
    old.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123')")
    old.execute("INSERT INTO wine(cellar_id, domaine, quantite) VALUES (1, 'Mas', 4)")
    old.commit()
    old.close()
    monkeypatch.undo()
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    db.init()
    db.init()
    conn = db.connect()
    assert tuple(conn.execute("SELECT domaine, quantite FROM wine").fetchone()) == ("Mas", 4)
    assert casiers.tous(conn, 1) == [] and casiers.situer(conn, 1, [dict(vins.un(conn, 1, 1))])[0]["a_ranger"] == 0
    conn.close()
