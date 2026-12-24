"""Le repas : lecture du menu, choix d'ensemble, page, sortie groupée des bouteilles."""

import re
from datetime import date
from html import unescape
from itertools import product

import pytest

from app import conseil, menu, phrase, repas, vins
from tests.cave_type import remplir
from tests.test_cave import HTMX, vin

J = date(2026, 12, 1)
REVEILLON = "Huîtres, foie gras, chapon, comté, bûche au chocolat"


def lire(texte):
    m = menu.lire(texte)
    menu.ordonner(m)
    return m


def servir(conn, cave, texte, convives=8, **k):
    m = lire(texte)
    return m, *repas.servir(m, vins.tous(conn, cave, J), [], J, m.convives or convives, **k)


def noms(etapes):
    return [e.note and e.note.vin["domaine"].removeprefix("Domaine ") for e in etapes]


@pytest.mark.parametrize(
    "texte, plats",
    [
        ("Huîtres, chapon et bûche pour 8", ["huitres", "volaille-fete", "buche"]),
        ("bûche\nchapon\nhuîtres", ["huitres", "volaille-fete", "buche"]),
        ("saumon et asperges puis comté", ["saumon", "comte"]),
        ("Gigot, gratin dauphinois\nComté", ["gigot", "comte"]),
        ("1. Foie gras\n2. Magret", ["foie-gras", "canard"]),
        ("Entrée\nFoie gras\nPlat\nGigot\nDessert\nTarte tatin", ["foie-gras", "gigot", "desserts-fruits"]),
        ("Plat : quiche; entrée : pizza", ["pizza", "plats-quotidien"]),
        ("poisson (poisson grillé)", ["poisson-grille"]),
    ],
)
def test_lire_un_menu(texte, plats):
    assert [s.demande.plats[0] for s in lire(texte).services] == plats


def test_ce_qui_vaut_pour_tout_le_repas():
    m = lire("agneau de Pauillac avec un rouge, comté, moins de 30 €, pas de bourgogne, pour 4 amis")
    assert (m.convives, m.commun.budget, m.commun.sauf_lieu, m.commun.occasion) == (4, 3000, "Bourgogne", "amis")
    agneau, comte = menu.demandes(m)
    assert agneau.couleurs == ("rouge",) and not agneau.lieu and not comte.couleurs
    assert lire("gigot de sept heures, à 20 h").convives is None
    m = lire("huîtres, gigot, un vin exceptionnel")
    assert [d.etoile for d in menu.demandes(m)] == [False, True]
    assert lire("licorne, gigot").inconnus == [0]


def test_reecrire_le_menu_ne_change_rien():
    for texte in (REVEILLON, "Entrée : soupe et gigot, puis comté pour 6", "plat : quiche, pizza", "gigot"):
        m = menu.lire(texte)
        assert [s.demande for s in menu.lire("\n".join(m.lignes)).services] == [s.demande for s in m.services]


def test_les_reponses_proposees_sont_comprises():
    """Chaque bouton ajoute un nom de plat au menu : il doit se relire comme ce plat."""
    for p in phrase.plats().values():
        for c in p.preciser:
            nom = menu.sans_article(phrase.plats()[c].nom)
            assert lire(f"{menu.sans_article(p.nom)} ({nom})").services[0].demande.plats == (c,), (p.cle, c)


def test_un_vin_par_plat_sans_doublon(conn, cave):
    remplir(conn, cave)
    _, _, etapes = servir(conn, cave, REVEILLON)
    assert None not in noms(etapes) and len(set(noms(etapes))) == 5
    assert etapes[0].note.vin["couleur"] == "blanc" and etapes[4].note.vin["couleur"] == "doux"
    # Le sauternes irait mieux au foie gras, mais un vin sec suit.
    assert noms(etapes)[1] != "Castel" and "un vin sec après un vin doux" in etapes[1].regret


def test_moins_de_vins(conn, cave):
    remplir(conn, cave)
    for nombre in (1, 2, 3):
        _, table, etapes = servir(conn, cave, REVEILLON, nombre=nombre)
        assert len({n for n in noms(etapes) if n}) <= nombre and etapes[table.centre].note


def test_le_plat_principal_passe_en_premier(conn, cave):
    """Même quand un autre vin irait à plus de plats ; et un poisson est bien un plat principal."""
    remplir(conn, cave)
    entrees, plats = ("huîtres", "foie gras", "salade"), ("gigot", "faisan", "magret", "cabillaud")
    for entree, plat, fromage, dessert in product(entrees, plats, ("comté", "roquefort"), ("fraises", "bûche")):
        m, table, etapes = servir(conn, cave, f"{entree}, {plat}, {fromage}, {dessert}", convives=4, nombre=1)
        assert table.centre == 1 and etapes[1].note, m.lignes


def test_aucun_vin_pour_le_plat_principal(logged, conn, cave):
    vin(conn, cave, domaine="Castel", appellation="Sauternes", couleur="doux", millesime=2015, quantite=2)
    page = unescape(logged.get("/repas", params={"menu": "gigot\nroquefort", "convives": 2, "nombre": 1}).text)
    gigot, roquefort = page.split('id="plat-2"')
    assert "Rien dans ta cave pour ce plat. Chez un caviste, demande plutôt" in gigot
    assert "Castel" in roquefort


def test_la_recherche_trouve_le_meilleur_repas(conn, cave):
    """Comparée à toutes les suites possibles, sur les cinq meilleurs vins de chaque plat."""
    remplir(conn, cave)
    m = lire("saumon fumé, foie gras, gigot, chocolat")
    tous = vins.tous(conn, cave, J)
    for nombre in (1, 2, 3, 4):
        table = repas.Table(m.services, 8, nombre, menu.principal(m.services))
        notes = [repas._candidats(tous, s, d, [], J)[:5] for s, d in zip(m.services, menu.demandes(m), strict=True)]
        suites = product(*[[*n, None] for n in notes])
        mieux = max(repas._total(table, s) for s in suites if repas._differents(s) <= nombre)
        assert repas._total(table, repas.composer(table, notes)) == mieux


def test_bouteilles_et_stock(conn, cave):
    w = vin(conn, cave, domaine="X", appellation="Médoc", garde_fin=2030, quantite=2)
    _, table, etapes = servir(conn, cave, "gigot", convives=8)
    assert "Il en faudrait 3 pour 8, et tu en as 2." in etapes[0].raisons
    assert [(v["id"], n) for v, n, _ in repas.sorties(table, etapes)] == [(w, 2)]


def test_vin_nomme_et_impose(conn, cave):
    remplir(conn, cave)
    m, _, etapes = servir(conn, cave, "huîtres, gigot avec le Tissier")
    assert noms(etapes)[1] == "Tissier"
    tous = {w["domaine"]: w["id"] for w in vins.tous(conn, cave, J)}
    imposes = [0, tous["Domaine Joly"]]
    _, etapes = repas.servir(m, list(vins.tous(conn, cave, J)), [], J, 8, imposes=imposes)
    assert noms(etapes) == [None, "Joly"]


def test_page(logged, conn, cave):
    def page(**p):
        r = logged.get("/repas", params=p)
        assert r.status_code == 200, p
        return unescape(r.text)

    assert "Ta cave est vide" in page()
    assert "Chez un caviste" in page(menu="huîtres, gigot")
    remplir(conn, cave)
    assert "Réveillon" in page()
    r = page(menu=REVEILLON + " pour 10")
    assert 'value="10"' in r and "Avant de passer à table" in r and "Combien de vins ?" in r
    assert "c'est beaucoup" in page(menu=REVEILLON, convives="2")
    assert "Je ne connais pas « licorne »" in page(menu="licorne")
    assert "Remis dans l'ordre" in page(menu="bûche, gigot")
    assert "Il est préparé comment ?" in page(menu="poisson, gigot")
    # Valeurs inventées dans l'URL.
    for faux in ("²", "-1", "0", "99999", "a.b", "1.2.3", "9999.9999"):
        page(menu="gigot, comté", convives=faux, nombre=faux, vins=faux, ordre=faux)
    assert "<script>" not in logged.get("/repas", params={"menu": "<script>gigot"}).text.split("<body")[1]


def test_changer_un_verre_garde_les_autres(logged, conn, cave):
    remplir(conn, cave)
    r = unescape(logged.get("/repas", params={"menu": REVEILLON}).text)
    lien = re.search(r'href="(/repas\?[^"]*vins=[^"]*#plat-3)"', r)[1]
    avant = [int(x) for x in re.search(r'"vins": "([\d.]+)"', r)[1].split(".")]
    apres = [int(x) for x in re.search(r'"vins": "([\d.]+)"', unescape(logged.get(lien).text))[1].split(".")]
    assert [i for i in range(5) if avant[i] != apres[i]] == [2]


def test_sortir_puis_annuler(logged, conn, cave):
    remplir(conn, cave)

    def stock():
        return [tuple(r) for r in conn.execute("SELECT id, quantite FROM wine ORDER BY id")]

    avant = stock()
    r = unescape(logged.get("/repas", params={"menu": "huîtres, gigot", "convives": 8}).text)
    envoi = {"menu": "huîtres\ngigot", "convives": 8, "vins": re.search(r'"vins": "([\d.]+)"', r)[1]}
    r = logged.post("/repas/sortir", data=envoi, headers=HTMX)
    assert "5 bouteilles sorties" in r.text and stock() != avant  # 2 pour les huîtres, 3 pour le gigot
    journal = [tuple(m) for m in conn.execute("SELECT nombre, commentaire FROM movement ORDER BY id")]
    assert journal == [(2, "Avec les huîtres"), (3, "Avec le gigot")]
    assert phrase.lire_plats(journal[1][1]) == ("gigot",)  # le conseiller s'en souviendra
    ids = re.search(r'"mouvements": "([\d.]+)"', unescape(r.text))[1]
    assert logged.post("/repas/annuler", data={"mouvements": ids}, headers=HTMX).status_code == 200
    assert stock() == avant and not conn.execute("SELECT 1 FROM movement").fetchone()
    # Un mouvement déjà annulé fait échouer l'ensemble ; un vin parti entre-temps aussi.
    assert logged.post("/repas/annuler", data={"mouvements": ids}, headers=HTMX).status_code == 409
    conn.execute("DELETE FROM wine WHERE id = ?", (int(envoi["vins"].split(".")[0]),))
    assert logged.post("/repas/sortir", data=envoi, headers=HTMX).status_code == 409
    assert not conn.execute("SELECT 1 FROM movement").fetchone()


def test_annulation_tout_ou_rien(logged, conn, cave):
    w = vin(conn, cave, domaine="X", appellation="Médoc", garde_fin=2030, quantite=2)
    m = vins.mouvement(conn, cave, w, vins.SORTIE, 1, J)
    assert logged.post("/repas/annuler", data={"mouvements": f"{m}.999"}, headers=HTMX).status_code == 409
    assert vins.un(conn, cave, w)["quantite"] == 1


def test_autre_cave_jamais_lue(logged, conn, cave):
    autre = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'ZZZZZZ')").lastrowid
    w = vin(conn, autre, domaine="Secret", appellation="Médoc", garde_fin=2030)
    assert "Secret" not in logged.get("/repas", params={"menu": "gigot", "vins": w}).text
    assert logged.post("/repas/sortir", data={"menu": "gigot", "vins": w}, headers=HTMX).status_code == 409
    m = vins.mouvement(conn, autre, w, vins.SORTIE, 1, J)
    assert logged.post("/repas/annuler", data={"mouvements": m}, headers=HTMX).status_code == 409


def test_sans_code_ferme(client):
    assert client.get("/repas", follow_redirects=False).status_code == 303
    assert conseil.PAR_BOUTEILLE * 2 == repas.VERRES  # une bouteille compte autant de verres dans les deux pages
