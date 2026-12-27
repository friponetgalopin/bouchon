"""Import : formats français, en-têtes souples, rapprochement, remplacement."""

import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from app import garde, lecture
from app.lecture import Illisible
from app.rapprochement import rapprocher
from tests.test_cave import vin

J = date(2026, 12, 1)


@pytest.mark.parametrize(
    "brut,attendu",
    [("20,00 €", 2000), ("1 106 €", 110600), ("1\u202f106,50\u00a0€", 110650), ("1.106,50", 110650), ("20.5", 2050),
     (12.5, 1250), (19.99, 1999), (" ", None), ("", None), (None, None)],
)  # fmt: skip
def test_montants(brut, attendu):
    assert lecture.lire_montant(brut) == attendu


@pytest.mark.parametrize(
    "brut,attendu",
    [("30/11/2026", "2026-11-30"), (46354, "2026-11-28"), ("46354", "2026-11-28"),
     (datetime(2026, 1, 2, 5), "2026-01-02"), ("2026-01-02", "2026-01-02"), (" ", None)],
)  # fmt: skip
def test_dates(brut, attendu):
    assert lecture.lire_date(brut) == attendu


@pytest.mark.parametrize("brut", ["vingt", "nan", "inf", float("inf"), "1e30", True])
def test_nombres_illisibles(brut):
    with pytest.raises(Illisible):
        lecture.lire_montant(brut)
    with pytest.raises(Illisible):
        lecture.lire_entier("2019,5")
    with pytest.raises(Illisible):
        lecture.lire_date("hier")


def test_entetes():
    entetes = ["DOMAINE", "Année", "Qté", "garde ( fin )", "Garde début", "Prix d’achat", "Valeur", "Statut", "Bidule"]
    trouves, ignores = lecture.reconnaitre(entetes, "cave")
    assert list(trouves.values()) == [
        "domaine", "millesime", "quantite", "garde_fin", "garde_debut", "prix_achat", "valeur",
    ]  # fmt: skip
    assert ignores == ["Bidule"]
    assert lecture.deviner([entetes]) == "cave"
    assert lecture.deviner([["Date", "Mouvement (entrée/sortie)", "Vin", "Millésime"]]) == "journal"


def test_csv_windows_et_valeurs_refusees():
    octets = "Domaine;Millésime;Quantité;Valeur;Notes\nChâteau É;2010;2;abc; \nB;1700;-3;;\n;;;;\n".encode("cp1252")
    a = lecture.analyser(lecture.lire_csv(octets), "cave", J)
    assert [(x["domaine"], x["millesime"], x["quantite"], x["notes"]) for x in a.lignes] == [
        ("Château É", 2010, 2, ""),
        ("B", None, 0, ""),
    ]
    assert [(n, c) for n, c, _ in a.illisibles] == [(2, "Valeur actuelle"), (3, "Millésime"), (3, "Quantité")]
    assert "Garde (fin)" in a.absentes


def test_exceptionnel_illisible_signale():
    octets = b"Domaine;Exceptionnel\nA;oui\nB;non\nC;Le rouge de tous les jours\nD;\nE;FAUX\n"
    a = lecture.analyser(lecture.lire_csv(octets), "cave", J)
    assert [x["etoile"] for x in a.lignes] == [1, 0, 0, 0, 0]
    assert [(n, c) for n, c, _ in a.illisibles] == [(4, "Exceptionnel")]


def test_rapprochement():
    def w(domaine, cuvee, millesime):
        return {"domaine": domaine, "cuvee": cuvee, "millesime": millesime}

    cave = [w("Château Alpha", "", 2015), w("Bêta", "Les Pierres", 2019), w("Double", "", 2020), w("Double", "", 2020)]
    cave.append(w("Saint - Jean", "", 2018))
    essais = [("CHATEAU  alpha", 2015), ("Beta — les pierres", 2019), ("Beta - Les Pierres", 2019),
              ("Saint - Jean", 2018), ("Double", 2020), ("Alpha", 2015), ("Château Alpha", None)]  # fmt: skip
    liens, sans = rapprocher([{"vin": v, "millesime": m, "numero": 9} for v, m in essais], cave)
    assert liens == [0, 1, 1, 4, None, None, None]
    assert [motif for _, _, motif in sans] == ["ambigu", "introuvable", "introuvable"]


def xlsx(**feuilles):
    wb = Workbook()
    wb.remove(wb.active)
    for nom, lignes in feuilles.items():
        ws = wb.create_sheet(nom)
        for ligne in lignes:
            ws.append(ligne)
    f = io.BytesIO()
    wb.save(f)
    return {"fichier": ("cave.xlsx", f.getvalue())}


CAVE = [
    ["Domaine", "Cuvée", "Millésime", "Quantité", "Valeur actuelle", "Date d'achat", "Statut", None, "Total"],
    ["Château Alpha", None, 2015, 2, 40, datetime(2020, 5, 1), "À point", None, 80],
    ["Bêta", "Les Pierres", 2019, 6, 18, None, None, None, None],
]
JOURNAL = [
    ["Date", "Mouvement (entrée/sortie)", "Vin", "Millésime", "Nombre de bouteilles", "Commentaire"],
    [datetime(2026, 11, 27), "sortie", "Château Alpha", 2015, 1, "Dîner"],
    [46356, "Entrée", "Beta – Les Pierres", 2019, 6, "Achat"],
    [46356, "entrée", "Inconnu", 2019, 6, "Achat"],
]


def test_import_xlsx_complet(logged, conn):
    f = xlsx(Cave=CAVE, JOURNAL=JOURNAL, Synthèse=[["Total"]])
    r = logged.post("/donnees/apercu", files=f)
    assert "Cave : 2 lignes" in r.text and "Journal : 3 mouvements" in r.text and "introuvable" in r.text
    assert "confirme" not in r.text and not conn.execute("SELECT 1 FROM wine").fetchone()
    r = logged.post("/donnees/import", files=f)
    assert "Tableur importé" in r.text and "<dd>8</dd>" in r.text  # les chiffres du profil suivent
    # Le journal est un historique : les quantités restent celles de l'onglet Cave.
    assert [w["quantite"] for w in conn.execute("SELECT * FROM wine")] == [2, 6]
    m = conn.execute("SELECT date, mouvement, wine_id FROM movement ORDER BY id").fetchall()
    assert [tuple(x) for x in m] == [
        ("2026-11-27", "sortie", 1), ("2026-11-30", "entrée", 2), ("2026-11-30", "entrée", None),
    ]  # fmt: skip


def test_remplacer_demande_confirmation(logged, conn, cave):
    w = vin(conn, cave, domaine="Château Alpha", millesime=2015, quantite=3)
    logged.post(f"/vins/{w}/boire")
    f = xlsx(Cave=CAVE)
    assert "la cave actuelle (1 ligne)" in logged.post("/donnees/apercu", files=f).text
    assert "Case de confirmation à cocher" in logged.post("/donnees/import", files=f).text
    assert conn.execute("SELECT count(*) FROM wine").fetchone()[0] == 1
    logged.post("/donnees/import", files=f, data={"confirme": "1"})
    assert conn.execute("SELECT count(*) FROM wine").fetchone()[0] == 2
    lien = conn.execute("SELECT w.domaine FROM movement m JOIN wine w ON w.id = m.wine_id").fetchone()
    assert lien["domaine"] == "Château Alpha"  # journal gardé, lien refait vers la nouvelle ligne


def test_journal_seul(logged, conn, cave):
    vin(conn, cave, domaine="Château Alpha", millesime=2015, quantite=3)
    f = xlsx(Journal=JOURNAL)
    logged.post("/donnees/import", files=f)
    r = logged.post("/donnees/import", files=f, data={"mode": "ajouter"})
    assert "Doublons ignorés : 3." in r.text
    assert "Case de confirmation à cocher" in logged.post("/donnees/import", files=f, data={"mode": "remplacer"}).text
    assert conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 3
    assert conn.execute("SELECT quantite FROM wine").fetchone()[0] == 3


def test_choix_onglet_et_fichiers_illisibles(logged, conn):
    f = xlsx(Feuille1=CAVE, Journal=[["n'importe quoi"]])
    r = logged.post("/donnees/apercu", files=f, data={"onglet_cave": "Feuille1", "onglet_journal": "(aucun)"})
    assert "Cave : 2 lignes" in r.text
    r = logged.post("/donnees/import", files=f)
    assert "Aucune colonne « Vin »" in r.text and 'name="onglet_journal"' in r.text
    for nom, octets in (("x.xlsx", b"pas un tableur"), ("x.csv", b""), ("x.csv", b"\x00\x01\x02")):
        r = logged.post("/donnees/import", files={"fichier": (nom, octets)})
        assert r.status_code == 200 and "bandeau-erreur" in r.text
    assert not conn.execute("SELECT 1 FROM wine").fetchone()


def test_exemple_sans_defaut():
    from app.routes.cave import EXEMPLE

    a = lecture.analyser(lecture.lire_csv(EXEMPLE.read_bytes()), "cave", garde.today())
    assert len(a.lignes) == 3 and not a.illisibles and not a.absentes


def test_export_relu_a_l_identique(logged, conn, cave):
    vin(
        conn,
        cave,
        domaine="=1+1",
        cuvee="Été",
        millesime=2015,
        quantite=3,
        valeur=1250,
        date_achat="2020-05-01",
        etoile=1,
    )
    logged.post("/vins/1/boire", data={"commentaire": "Gigot"})
    r = logged.get("/cave.xlsx")
    assert 'filename="cave-2026-12-01.xlsx"' in r.headers["content-disposition"]
    tables = ("SELECT * FROM wine", "SELECT date, mouvement, vin, millesime, nombre, commentaire FROM movement")
    avant = [[tuple(x)[1:-1] for x in conn.execute(t)] for t in tables]
    r = logged.post("/donnees/import", files={"fichier": ("cave.xlsx", r.content)}, data={"confirme": "1"})
    assert "Tableur importé" in r.text
    assert [[tuple(x)[1:-1] for x in conn.execute(t)] for t in tables] == avant
