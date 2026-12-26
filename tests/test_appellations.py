"""Fichier des appellations : cohérence des données, reconnaissance, estimation jamais enregistrée."""

import re

import pytest

from app import appellations, garde, vins
from tests.test_cave import J, vin


def lignes():
    fichiers = ("appellations.txt", "appellations_ajouts.txt", "appellations_europe.txt")
    texte = "\n".join((appellations.ICI / f).read_text() for f in fichiers)
    return [x for x in texte.splitlines() if x.strip() and not x.startswith(("#", "=="))]


def test_fichier_coherent():
    cles = [c for x in lignes() for c in {appellations._cle(n) for n in x.split("|")[0].split(",")}]
    assert not {c for c in cles if cles.count(c) > 1} and all(cles)
    for x in lignes():
        a = appellations.trouver(x.split("|")[0].split(",")[0])
        assert a.region and (a.mere or len(a.profils) == x.count("|")), x  # un seul profil par type de vin
        for t, p in a.profils.items():
            assert t in appellations.TYPES and int(p["debut"]) < int(p["fin"]) and p["avec"] and p["gout"]


@pytest.mark.parametrize(
    "texte, nom",
    [
        ("PIC SAINT LOUP", "Pic Saint-Loup"),
        ("AOC St-Émilion grand cru", "Saint-Émilion Grand Cru"),
        ("Volnay 1er Cru Santenots", "Volnay Premier Cru Santenots"),
        ("Chablis 1er cru Montmains", "Chablis Premier Cru Montmains"),
        ("Volnay Les Grands Champs", "Volnay"),
        ("Pays d’Oc", "IGP Pays d'Oc"),
        ("Alsace Grand Cru Rangen", "Alsace Grand Cru Rangen"),
        ("Graves de Vayres", "Graves de Vayres"),
        ("Pays d'Hérault Coteaux du Salagou", "IGP Pays d'Hérault Coteaux du Salagou"),
        ("Pomerolle", None),
        ("", None),
    ],
)
def test_reconnaissance(texte, nom):
    a = appellations.trouver(texte)
    assert (a.nom if a else None) == nom


def test_noms_officiels():
    """Un climat a le goût et la garde de son appellation ; un nom étranger peut ne dire que son pays."""
    index = {a.nom: a for a in appellations._index().values()}
    mere, climat = index["Volnay"], index["Volnay Premier Cru Santenots"]
    assert climat.mere == "Volnay" and climat.profils == mere.profils
    assert list(index["Ladoix Premier Cru En Naget"].profils) == ["blanc"]  # l'INAO n'y reconnaît que le blanc
    assert (index["Carmignano"].region, index["Carmignano"].profils) == ("Italie", {})
    assert not {"Volnay Premier Cru Santenots", "Carmignano"} & set(appellations.noms())
    w = {"appellation": "Volnay 1er cru Santenots", "cuvee": "", "couleur": "", "region": "", "millesime": None}
    assert appellations.completer(w)["connue"] == "Volnay"


def test_completer(conn, cave):
    def lu(**champs):
        return vins.enrichir(vins.un(conn, cave, vin(conn, cave, domaine="X", **champs)), J)

    w = lu(appellation="Pauillac", millesime=2018)
    assert (w["couleur"], w["region"], w["garde_debut"], w["garde_fin"], w["estimee"]) == (
        ("rouge", "Bordeaux", 2024, 2038, True)
    )
    assert w["phrase"] == "À boire avant fin 2038, estimation"
    w = lu(appellation="Pauillac", millesime=2018, garde_fin=2030, region="Médoc")  # la saisie passe avant
    assert (w["garde_debut"], w["garde_fin"], w["estimee"], w["region"]) == (None, 2030, False, "Médoc")
    w = lu(appellation="Pauillac", millesime=1970)  # une estimation ne déclare jamais un vin perdu
    assert (w["statut"], w["phrase"]) == ("À boire vite", "À boire sans tarder, estimation")
    w = lu(appellation="Sancerre", millesime=2023)
    assert w["types"] == ["blanc", "rouge", "rosé"] and w["statut"] == garde.SANS_STATUT
    assert lu(appellation="Sancerre", cuvee="Le Rosé")["couleur"] == "rosé"
    assert lu(appellation="Inconnue", millesime=2020)["profil"] is None


def test_du_formulaire_a_la_page(logged, conn, cave):
    saisie = {"domaine": "Mas", "appellation": "Sancerre", "millesime": "2023", "quantite": "1"}
    assert "Choisis le type de vin" in logged.post("/partials/vins/verifier", data=saisie).text
    r = logged.post("/partials/vins/verifier", data=saisie | {"couleur": "blanc"}).text
    assert "après l&#39;appellation" in r and "Sauvignon" in r and "2024 à 2028, estimation" in r
    assert "après l" not in logged.post("/partials/vins/verifier", data=saisie | {"garde_fin": "abc"}).text
    assert "Appellation inconnue" in logged.post("/partials/vins/verifier", data={"appellation": "Zzz"}).text
    logged.post("/vins", data=saisie)
    assert "/vins/1/type" in logged.get("/vins/1").text
    assert "Fromages de chèvre" in logged.post("/vins/1/type", data={"couleur": "blanc"}).text
    assert logged.post("/vins/1/type", data={"couleur": "vert"}).status_code == 422
    # L'estimation se calcule à l'affichage : ni la base ni le formulaire ne la prennent pour une saisie.
    assert conn.execute("SELECT garde_fin, region FROM wine").fetchone()[:] == (None, "")
    assert 'value="2028"' not in logged.get("/partials/vins/1/modifier").text
    assert "Mas" in logged.get("/partials/vins?q=sauvignon+loire").text
    assert "Mas" not in logged.get("/partials/vins?couleur=rouge&q=mas").text.split("Aucun vin")[0]


def test_sources_coherentes():
    assert appellations.sources()
    for (nom, type_), s in appellations.sources().items():
        a = appellations.trouver(nom)
        assert a.nom == nom and type_ in a.profils, s
        assert s["source"].startswith("https://") and re.fullmatch(r"(\d+-)?\d+\+?|jeune|", s["garde"]), s
        p = a.profils[type_]
        assert s["etat"] in ("", "recoupée", "divergente"), s
        assert bool(s["etat"]) == bool(s["source_seconde"]) == bool(s["fin_seconde"]), s
        assert bool(s["garde_retenue"]) == (s["etat"] == "divergente"), s
        # la garde affichée finit à l'année que dit la source
        if m := re.fullmatch(r"(?:\d+-)?(\d+)", s["garde_retenue"] or s["garde"]):
            assert p["fin"] == m[1], s


@pytest.mark.parametrize(
    "lue, attendue",
    [("5-15", ("4", "15")), ("2-6", ("2", "6")), ("1", ("0", "1")), ("20+", ("4", "20")), ("8+", ("4", "12"))],
)
def test_garde_de_la_source(lue, attendue):
    profil = {"debut": "4", "fin": "12"}
    assert tuple((profil | appellations._garde(profil, lue)).values()) == attendue
    assert appellations._garde(profil, "") == appellations._garde(profil, "jeune") == {}
