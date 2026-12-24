"""Ce que le conseiller comprend d'une phrase, et la cohérence de plats.csv."""

import csv

import pytest

from app import appellations, phrase
from app.phrase import Demande, comprendre


def test_fichiers_coherents():
    with (appellations.ICI / "plats.csv").open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    cles = [k for x in lignes for k in {tuple(phrase.mots(m)) for m in x["mots"].split(",")}]
    assert all(cles) and not {k for k in cles if cles.count(k) > 1}  # une expression = un seul plat
    for p in phrase.plats().values():
        assert 1 <= p.force <= 5 and set(p.couleurs) <= set(appellations.TYPES) and p.couleurs
        assert all(c in phrase.plats() for c in p.preciser) and bool(p.preciser) == bool(p.question)
    for cle, p in appellations.profils().items():
        assert all(phrase.lire_plats(m) for m in p["avec"].split(",")), p["avec"]
        assert all(0 <= int(p[c]) <= 5 for c in ("corps", "tanin", "acidite", "sucre"))
        assert appellations.trouver(p["exemple"]).profils[p["type"]]["cle"] == cle


@pytest.mark.parametrize(
    "texte, attendu",
    [
        (
            "Gigot d'agneau dimanche, on est 8, plutôt un bordeaux à moins de 30 €",
            {"plats": ("gigot",), "personnes": 8, "budget": 3000, "lieu": "Bordeaux"},
        ),
        ("une raclete entre potes", {"plats": ("fondue",), "occasion": "amis"}),
        ("poisson au beurre blanc pour quatre personnes", {"plats": ("poisson-sauce",), "personnes": 4}),
        ("un rouge léger, pas de bourgogne", {"couleurs": ("rouge",), "style": "leger", "sauf_lieu": "Bourgogne"}),
        ("pâtes à la crème sans bulles", {"plats": ("pates-creme",), "couleurs": ("rouge", "blanc", "rosé", "doux")}),
        ("un vin corsé pour une côte de bœuf", {"plats": ("cote-de-boeuf",), "style": "corse"}),
        ("un vin corse", {"lieu": "Corse"}),
        ("dîner en amoureux, magret", {"plats": ("canard",), "personnes": 2, "occasion": "amoureux"}),
        ("huîtres et foie gras pour Noël", {"plats": ("huitres", "foie-gras"), "occasion": "fete"}),
        ("un moelleux", {"couleurs": ("doux",)}),
        ("quelque chose à finir ce soir", {"urgent": True}),
        ("dîner à 20 h", {}),
        ("choisis pour moi", {}),
        ("", {}),
    ],
)
def test_comprendre(texte, attendu):
    assert comprendre(texte) == Demande(**attendu)


def test_dit_ce_qui_n_est_pas_compris():
    assert comprendre("blanquette de licorne").inconnus == ("licorne",)
    assert comprendre("licorne braisée").vide()
