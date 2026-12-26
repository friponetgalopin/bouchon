"""Vins connus : fichiers cohérents, recherche, remplissage de la saisie."""

import csv
import json
import re
from html import unescape

from app import appellations, connus
from tests.test_cave import vin


def test_fichiers_coherents():
    fichiers = list(connus.DOSSIER.glob("*.csv"))
    sources = (connus.DOSSIER / "SOURCES.md").read_text()
    assert fichiers and all(f.name in sources for f in fichiers)  # pas de données sans source ni licence
    noms = {a.nom for a in appellations._index().values()}
    france = {"xwines.csv", "openfoodfacts.csv", "sirene.csv"}
    for f in fichiers:
        for v in csv.DictReader(f.open(encoding="utf-8"), delimiter=";"):
            assert tuple(v) == connus.CHAMPS and v["domaine"], v
            assert v["appellation"] in noms | {""} if f.name in france else v["region"], v
            assert v["couleur"] in (*appellations.TYPES, "") and "\t" not in "".join(v.values()), v


def test_recherche():
    def noms(q, **k):
        return [(v["domaine"], v["cuvee"]) for v in connus.chercher(q, **k)[0]]

    assert noms("chateau MARGAUX 2015")[0] == noms("margaux")[0] == ("Château Margaux", "")
    assert ("Château Lafite Rothschild", "Carruades de Lafite") in noms("lafite carruades")
    assert noms("") == noms("ch") == noms("2015") == noms("zzzzz") == []
    trouves, autres = connus.chercher("margaux", n=3)
    assert len(trouves) == 3 and autres > 50
    sien = {"domaine": "Ma Margaux", "cuvee": "", "appellation": "", "region": "", "couleur": ""}
    assert noms("margaux", cave=[sien])[0] == ("Ma Margaux", "")  # sa cave d'abord
    connu = connus.chercher("margaux")[0][0]
    assert connus.chercher("margaux", cave=[connu | {"region": "Médoc"}])[1] == connus.chercher("margaux")[1]  # un seul
    assert noms("barolo mascarello") and noms("rioja riscal")


def test_proposes_a_la_saisie(logged, client, conn, cave):
    vin(conn, cave, domaine="Mas <Neuf>", cuvee="L'Été")
    r = logged.get("/partials/connus?domaine=mas+neuf").text
    propose = json.loads(unescape(re.search(r'data-connu="([^"]*)"', r)[1]))
    assert (propose["domaine"], propose["cuvee"]) == ("Mas <Neuf>", "L'Été") and "<Neuf>" not in r
    assert "Rothschild" in logged.get("/partials/connus?domaine=lafite").text
    assert "data-connu" not in logged.get("/partials/connus?domaine=la").text
    for page in ("/partials/vins/nouveau", "/carnet/noter"):
        assert 'hx-get="/partials/connus"' in logged.get(page).text
    client.cookies.clear()
    assert "Rothschild" not in client.get("/partials/connus?domaine=lafite").text
