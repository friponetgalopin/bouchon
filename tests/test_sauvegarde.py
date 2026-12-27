"""L'export complet, relu dans une cave neuve : rien ne doit manquer."""

import json
from datetime import date
from random import Random

import pytest

from app import aveugle, carte, casiers, degustation, export, parties, vins
from app.lecture import lire_xlsx
from tests.test_aveugle import _remplir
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


def jouer(conn, cave, a, b):
    """Une partie finie et une en cours à table, puis une seul ; la carte réglée, partagée, et des choix à la main."""
    _remplir(conn, cave)
    tous, r = vins.tous(conn, cave, J), Random(3)
    joli = next(w["id"] for w in tous if w["domaine"] not in ("Clos Lormont", "Domaine Joly"))
    for finir in (True, False):
        p = aveugle.une(conn, cave, aveugle.jouer_a_table(conn, cave, tous, J, joli, "Ana, =Bo", r))
        while finir and (t := aveugle.tour(p)):
            aveugle.repondre(conn, p, *t, 0)
    aveugle.repondre(conn, aveugle.une(conn, cave, aveugle.jouer_seul(conn, cave, tous, J, r)), 0, 0, 1)
    carte.regler(conn, cave, titre="=Réveillon", sous_titre="Chez nous", decrire=0, jeton=f"secret-{cave}")
    par_id = {w["id"]: w for w in carte.lignes(conn, cave, J)}
    carte.choisir(conn, cave, par_id[a], False)
    carte.ecrire_mot(conn, cave, par_id[b], "Avec le | gigot")
    conn.execute("INSERT INTO carte_vin(cellar_id, cle, choix) VALUES (?, 'parti|cuvee|2001', 'non')", (cave,))


def ouvertes(conn, cave):
    """La carte telle qu'on la voit, et les parties avec le nom du vin que chaque bouteille retrouve."""
    noms = {w["id"]: w["domaine"] for w in vins.tous(conn, cave, J)}
    jeux = []
    for r in conn.execute("SELECT * FROM partie WHERE cellar_id = ? ORDER BY id", (cave,)):
        d = json.loads(r["donnees"])
        d["manches"] = [m | {"wine_id": noms.get(m["wine_id"])} for m in d["manches"]]
        jeux.append((r["mode"], r["date"], r["finie"], d))
    reglages = {c: v for c, v in carte.reglages(conn, cave).items() if c not in ("jeton", "cellar_id")}
    choix = [(w["domaine"], w["choix"], w["mot"], w["sur"]) for w in carte.lignes(conn, cave, J)]
    cles = [tuple(v) for v in conn.execute("SELECT cle, choix, mot FROM carte_vin WHERE cellar_id = ?", (cave,))]
    return jeux, reglages, choix, sorted(cles)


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
    jouer(conn, autre, *garnir(conn, autre))
    octets = export.classeur(conn, autre)
    fichier = {"fichier": ("cave.xlsx", octets)}
    r = logged.post("/donnees/apercu", files=fichier)
    assert "Casiers : 3 casiers, 5 bouteilles rangées" in r.text and "Carnet : 2 notes" in r.text
    assert "à vérifier" not in r.text and "Je remplace" not in r.text and "Trop tannique, Trop jeune" in r.text
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier).text
    avant = etat(conn, autre)
    assert etat(conn, cave) == avant and avant["places"] and avant["carnet"][0]["du_vin"]
    assert ouvertes(conn, cave) == ouvertes(conn, autre) and len(ouvertes(conn, cave)[0]) == 3
    assert carte.reglages(conn, cave)["jeton"] is None  # le lien des invités reste un secret de sa cave
    assert "secret-" not in str(lire_xlsx(octets)) and etat(conn, autre) == avant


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


def test_remplacer_la_carte_garde_le_lien_des_invites(logged, conn, cave):
    jouer(conn, cave, *garnir(conn, cave))
    fichier = {"fichier": ("cave.xlsx", logged.get("/cave.xlsx").content)}
    avant = ouvertes(conn, cave)
    r = logged.post("/donnees/import", files=fichier)
    assert "la carte des vins actuelle (3 vins)" in r.text and "aveugle actuelles (3 parties)" in r.text
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier, data={"confirme": "1"}).text
    assert ouvertes(conn, cave) == avant and carte.reglages(conn, cave)["jeton"] == f"secret-{cave}"
    # Un vieux fichier, sans ces onglets : les choix et les parties suivent les vins restants.
    a = conn.execute("SELECT id FROM wine WHERE domaine = 'Clos Lormont'").fetchone()["id"]
    conn.execute("UPDATE wine SET domaine = 'Renommé' WHERE id = ?", (a,))
    assert not next(w for w in carte.lignes(conn, cave, J) if w["id"] == a)["sur"]
    logged.post("/donnees/import", files=xlsx(Cave=CAVE), data={"confirme": "1"})
    assert ouvertes(conn, cave)[1] == avant[1] and len(ouvertes(conn, cave)[0]) == 3


def test_parties_et_carte_trafiquees(logged, conn, cave):
    garnir(conn, cave)
    _remplir(conn, cave)
    aveugle.jouer_seul(conn, cave, vins.tous(conn, cave, J), J, Random(1))
    bonne = parties.lignes(conn, cave)[0]["detail"]
    p = json.loads(bonne)
    trop = p | {"reponses": [[99]]}
    sans = p | {"manches": []}
    juste = json.loads(bonne)
    juste["manches"][0]["questions"][0]["juste"] = 9
    for mauvais in (trop, sans, juste, p | {"joueurs": []}, p | {"mode": "autre"}, p | {"en_plus": 1}, [], "texte"):
        with pytest.raises(ValueError):
            parties.lire(json.dumps(mauvais))
    feuille = [["Date", "Détail"], ["20/11/2026", bonne], ["20/11/2026", json.dumps(trop)], [None, bonne]]
    cartes = [
        ["Décrire le goût", "Domaine", "Sur la carte", "Mot pour les invités"],
        ["non"],
        [None, "X", "bof", "m" * 200],
    ]
    fichier = xlsx(Parties=feuille, Carte=cartes)
    r = logged.post("/donnees/apercu", files=fichier).text
    for attendu in ("partie illisible, non reprise", "date absente", "« oui » ou « non » attendu", "coupé à 140"):
        assert attendu in r, attendu
    assert "Tableur importé" in logged.post("/donnees/import", files=fichier, data={"confirme": "1"}).text
    jeux, reglages, _, cles = ouvertes(conn, cave)
    assert len(jeux) == 1 and reglages["decrire"] == 0 and cles == [("x||", "", "m" * 140)]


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
