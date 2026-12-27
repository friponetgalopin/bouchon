"""L'export complet, relu dans une cave neuve : rien ne doit manquer."""

from datetime import date

from app import casiers, degustation, export, vins
from app.lecture import lire_xlsx
from tests.test_cave import vin
from tests.test_import import CAVE, xlsx

CASIERS = ["Casier", "Rangées", "Colonnes", "Bouteilles par place", "Place", "Domaine", "Cuvée", "Millésime"]
CARNET = ["Date", "Note", "Domaine", "Millésime", "Reproches"]
SQL = {
    "cave": "SELECT * FROM wine WHERE cellar_id = ? ORDER BY id",
    "journal": "SELECT m.date, mouvement, vin, m.millesime, nombre, commentaire, w.domaine, w.cuvee FROM movement m"
    " LEFT JOIN wine w ON w.id = wine_id WHERE m.cellar_id = ? ORDER BY m.id",
    "carnet": "SELECT t.*, w.domaine AS du_vin FROM tasting t LEFT JOIN wine w ON w.id = wine_id"
    " WHERE t.cellar_id = ? ORDER BY t.id",
    "casiers": "SELECT * FROM rack WHERE cellar_id = ? ORDER BY id",
    "places": "SELECT nom, rangee, colonne, domaine, cuvee, millesime FROM slot JOIN rack ON rack.id = rack_id"
    " JOIN wine w ON w.id = wine_id WHERE slot.cellar_id = ? AND movement_id IS NULL ORDER BY slot.id",
}
J = date(2026, 12, 1)
PROPRES = {"id", "cellar_id", "wine_id", "created_at"}


def etat(conn, cave):
    return {
        nom: [{c: v for c, v in dict(r).items() if c not in PROPRES} for r in conn.execute(sql, (cave,))]
        for nom, sql in SQL.items()
    }


def noter(conn, cave, wine_id, note, **champs):
    fiche = dict.fromkeys(degustation.COPIES, "") | {"millesime": None, "garde_debut": None, "garde_fin": None}
    if wine_id:
        fiche = {c: vins.un(conn, cave, wine_id)[c] for c in degustation.COPIES}
    ligne = {"date": "2026-11-20", "note": note, "reproches": "", "plat": "", "commentaire": ""}
    degustation.ajouter(conn, cave, wine_id, fiche | champs, ligne | champs)


def garnir(conn, cave):
    a = vin(conn, cave, domaine="Clos Lormont", cuvee="Été", millesime=2018, quantite=4, garde_fin=2030)
    b = vin(conn, cave, domaine="Domaine Joly", cuvee="", millesime=None, quantite=2)
    mur = casiers.creer(conn, cave, {"nom": "Mur du fond", "rangees": 3, "colonnes": 12, "par_place": 1})
    caisse = casiers.creer(conn, cave, {"nom": "=Caisse", "rangees": 1, "colonnes": 1, "par_place": 6})
    casiers.creer(conn, cave, {"nom": "Vide", "rangees": 2, "colonnes": 2, "par_place": 1})
    casiers.ranger(conn, cave, b, caisse, 1, 1, suite=True)
    casiers.ranger(conn, cave, a, mur, 2, 11, suite=True)
    vins.mouvement(conn, cave, a, vins.SORTIE, 1, date(2026, 11, 20), "Avec le gigot")
    noter(conn, cave, a, 4, reproches="tannique,jeune", plat="Gigot", commentaire="=Belle\nsurprise")
    noter(conn, cave, None, 0, appellation="Chablis", millesime=2020)
    return a, b


def test_aller_retour_sans_perte_dans_une_cave_neuve(logged, conn, cave):
    autre = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'autre-code')").lastrowid
    garnir(conn, autre)
    octets = export.classeur(conn, autre)
    fichier = {"fichier": ("cave.xlsx", octets)}
    r = logged.post("/donnees/apercu", files=fichier)
    assert "Casiers : 3 casiers, 5 bouteilles rangées" in r.text and "Carnet : 2 notes" in r.text
    assert "à vérifier" not in r.text and "Je remplace" not in r.text and "Trop tannique, Trop jeune" in r.text
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier).text
    avant = etat(conn, autre)
    assert etat(conn, cave) == avant and avant["places"] and avant["carnet"][0]["du_vin"]
    assert etat(conn, autre) == avant


def test_remplacer_demande_confirmation_et_un_vieux_fichier_ne_touche_a_rien(logged, conn, cave):
    garnir(conn, cave)
    fichier = {"fichier": ("cave.xlsx", logged.get("/cave.xlsx").content)}
    avant = etat(conn, cave)
    r = logged.post("/donnees/import", files=fichier)
    assert (
        "le carnet actuel (2 notes), les casiers actuels (3 casiers)" in r.text
        and "Case de confirmation à cocher" in r.text
    )
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier, data={"confirme": "1"}).text
    assert etat(conn, cave) == avant
    sans = {"confirme": "1", "onglet_carnet": "(aucun)", "onglet_casiers": "(aucun)"}
    noter(conn, cave, None, 3, domaine="Bu ailleurs")
    r = logged.post("/donnees/import", files=fichier, data=sans)
    assert "Tableur importé" in r.text and len(etat(conn, cave)["carnet"]) == 3
    r = logged.post("/donnees/import", files=xlsx(Cave=CAVE), data={"confirme": "1"})
    assert "Tableur importé" in r.text and len(etat(conn, cave)["carnet"]) == 3
    assert len(etat(conn, cave)["casiers"]) == 3


def test_vieux_export_avec_carte_et_parties(logged, conn, cave):
    """La carte des vins et le jeu à l'aveugle sont retirés : leurs onglets sont laissés, leurs tables intactes."""
    conn.execute("INSERT INTO partie(cellar_id, mode, date, donnees) VALUES (?, 'seul', '2026-11-20', '{}')", (cave,))
    conn.execute("INSERT INTO carte(cellar_id, titre, jeton) VALUES (?, 'Réveillon', 'secret')", (cave,))
    w = vin(conn, cave, domaine="Clos Lormont")
    conn.execute("INSERT INTO carte_vin(cellar_id, wine_id, cle, choix) VALUES (?, ?, 'x', 'non')", (cave, w))
    fichier = xlsx(
        Cave=CAVE, Carte=[["Titre", "Décrire le goût"], ["Réveillon", "oui"]], Parties=[["Date", "Détail"], [1, "{"]]
    )
    r = logged.post("/donnees/import", files=fichier, data={"confirme": "1"})
    assert "Tableur importé" in r.text
    restent = [conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("partie", "carte", "carte_vin")]
    assert restent == [1, 1, 1]
    assert not {"Carte", "Parties"} & set(lire_xlsx(export.classeur(conn, cave)))
    for url in ("/carte", "/aveugle", "/invite/secret"):
        assert logged.get(url).status_code == 404


def test_un_vin_deja_note_n_est_pas_redemande_apres_un_import(logged, conn, cave):
    a, _ = garnir(conn, cave)

    def deja_notees():
        return all(d["id"] for d in degustation.bues(conn, cave))

    assert deja_notees()
    fichier = {"fichier": ("cave.xlsx", logged.get("/cave.xlsx").content)}
    logged.post("/donnees/import", files=fichier, data={"confirme": "1", "onglet_carnet": "(aucun)"})
    assert deja_notees()


def test_carnet_et_casiers_mal_remplis_sont_signales(logged, conn, cave):
    vin(conn, cave, domaine="Domaine Joly", cuvee="", millesime=2019, quantite=1)
    joly = ["Domaine Joly", None, 2019]
    lignes = [
        CASIERS,
        ["Mur", 2, 2, 1],
        ["mur", 2, 2, 1],
        ["Géant", 99, 2, 1],
        ["Mur", None, None, None, "A1", *joly],
        ["Mur", None, None, None, "A1", *joly],
        ["Mur", None, None, None, "Z9", *joly],
        ["Cellier", None, None, None, "A1", *joly],
        ["Mur", None, None, None, "A2", *joly],
    ]
    notes = [
        CARNET,
        ["20/11/2026", "Très bon", "Domaine Joly", 2019, "Trop acide"],
        ["21/11/2026", 3, "Domaine Joly", 2019, "Trop bleu"],
        ["20/11/2030", 4, "Domaine Joly", 2019],
        ["20/11/2026", "18/20", "Domaine Joly", 2019],
    ]
    fichier = xlsx(Casiers=lignes, Carnet=notes)
    r = logged.post("/donnees/apercu", files=fichier).text
    for attendu in ("Un casier porte déjà ce nom", "Nombre de 1 à 26", "place déjà pleine",
                    "cette place n&#39;existe pas",
                    "casier inconnu « Cellier »", "1 bouteille sans vin", "reproche inconnu « trop bleu »",
                    "jour passé attendu", "note inconnue « 18/20 »"):  # fmt: skip
        assert attendu in r, attendu
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier).text
    e = etat(conn, cave)
    assert [p["colonne"] for p in e["places"]] == [1] and len(e["casiers"]) == 1
    assert [(n["note"], n["reproches"], n["du_vin"]) for n in e["carnet"]] == [
        (4, "acide", "Domaine Joly"),
        (3, "", "Domaine Joly"),
    ]
