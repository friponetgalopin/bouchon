"""Calculs : statut, jauge, tri, filtres, validation, formats."""

from datetime import date

import pytest

from app import garde, vins

J = date(2026, 12, 1)


@pytest.mark.parametrize(
    "debut,fin,attendu",
    [
        (2027, 2037, "Trop jeune"),
        (2000, 2025, "Passé"),
        (2000, 2026, "À boire vite"),
        (2000, 2027, "À boire vite"),
        (2000, 2028, "Fin d'apogée"),
        (2000, 2029, "Fin d'apogée"),
        (2000, 2030, "À point"),
        (2000, 2032, "À point"),
        (2026, 2033, "Peut attendre"),
        (None, 2028, "Fin d'apogée"),
        (2020, None, "Garde non renseignée"),
    ],
)
def test_statut(debut, fin, attendu):
    assert garde.statut(debut, fin, 2026) == attendu


@pytest.mark.parametrize(
    "debut,fin,jour,attendu",
    [
        (2025, 2030, J, 3),
        (2027, 2037, J, 0),
        (2000, 2014, J, 10),
        (None, 2030, J, None),
        (2025, None, J, None),
        # 365 jours sur 1 460 : 2,5 crans exactement, que round() ramènerait à 2
        (2001, 2004, date(2002, 1, 1), 3),
    ],
)
def test_jauge(debut, fin, jour, attendu):
    assert garde.jauge(debut, fin, jour) == attendu


def test_garde_texte():
    assert garde.garde_texte(2020, 2025, 2026) == "Garde 2020–2025, terminée depuis 1 an"
    assert garde.garde_texte(None, 2029, 2026) == "Garde jusqu'en 2029, encore 3 ans"
    assert garde.garde_texte(2020, 2026, 2026) == "Garde 2020–2026, dernière année"
    assert garde.garde_texte(2020, None, 2026) == ""


def test_euros():
    assert garde.euros(110600) == "1\u202f106\u00a0€"
    assert garde.euros(1250) == "13\u00a0€"
    assert garde.euros(1250, True) == "12,50\u00a0€"
    assert garde.euros(123456705, True) == "1\u202f234\u202f567,05\u00a0€"
    assert garde.euros(1200, True) == "12\u00a0€" and garde.euros(None) == ""


def ligne(**champs):
    return (
        dict.fromkeys(vins.CHAMPS, "")
        | dict.fromkeys(("millesime", "prix_achat", "valeur", "date_achat", "garde_debut", "garde_fin"))
        | {"id": 1, "quantite": 1}
        | champs
    )


def test_enrichir_et_filtrer():
    v = [
        vins.enrichir(w, J)
        for w in (
            ligne(domaine="Château Bêta", appellation="Médoc", region="Bordeaux", millesime=2010, garde_fin=2014,
                  notes="Cru douteux", quantite=3, valeur=2000),
            ligne(domaine="Mas Gamma", region="Roussillon", millesime=2020, garde_fin=2040, quantite=0),
            ligne(domaine="Mas Delta", region="Roussillon", quantite=3),
        )
    ]  # fmt: skip
    noms = lambda **f: [w["domaine"] for w in vins.filtrer(v, **f)]  # noqa: E731
    assert v[0]["total"] == 6000 and v[2]["total"] == 0 and v[0]["reste"] == -12
    assert noms() == ["Château Bêta", "Mas Delta"] and len(noms(masquer=False)) == 3
    assert noms(q="  BETA douteux ") == ["Château Bêta"] and noms(q="beta gamma") == []
    assert noms(statuts=["Passé", garde.SANS_STATUT]) == ["Château Bêta", "Mas Delta"]
    assert noms(regions=["Roussillon"], de=2015, a=2025, masquer=False) == ["Mas Gamma"]


def test_valider():
    assert vins.valider(ligne(domaine="X", millesime=2027), J) == {}
    e = vins.valider(ligne(millesime=1800, quantite=-1, garde_debut=2030, garde_fin=2020, valeur=-5), J)
    assert set(e) == {"domaine", "millesime", "quantite", "garde_fin", "valeur"}
    assert "millesime" in vins.valider(ligne(domaine="X", millesime=2028), J)
    assert "garde_fin" in vins.valider(ligne(domaine="X", garde_fin=2201), J)
