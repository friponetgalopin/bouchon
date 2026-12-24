"""À l'aveugle : des questions défendables, une partie qui survit aux pages périmées, chacun ses parties."""

import re
from datetime import date
from random import Random

import pytest

from app import acces, appellations, aveugle, vins

JOUR = date(2026, 12, 1)
CAVE = [
    ("Mas Bleu", "Rec", "Collioure", "rouge", 2015),
    ("Château Noir", "", "Pauillac", "rouge", 2010),
    ("Domaine Gris", "", "Volnay", "rouge", 2018),
    ("Domaine Vert", "", "Chablis", "blanc", 2021),
    ("Clos Jaune", "", "Vouvray", "", None),  # type inconnu : ne peut pas être deviné
    ("Mas Rose", "", "Tavel", "rosé", 2025),
    ("Domaine Brun", "", "Cornas", "rouge", 2012),
]


def _remplir(conn, cave, lignes=CAVE):
    for domaine, cuvee, appellation, couleur, millesime in lignes:
        ligne = dict.fromkeys(vins.CHAMPS) | {"region": "", "notes": "", "quantite": 2}
        ligne |= {"domaine": domaine, "cuvee": cuvee, "appellation": appellation}
        vins.ajouter(conn, cave, ligne | {"couleur": couleur, "millesime": millesime})


@pytest.fixture
def garnie(conn, cave):
    _remplir(conn, cave)
    return cave


def _fiches(conn, cave):
    return aveugle.fiches(vins.tous(conn, cave, JOUR))


def _donnees(conn, partie_id, cave):
    return aveugle.une(conn, cave, partie_id)


def _repondre(client, conn, cave, partie_id, juste=True, **champs):
    p = _donnees(conn, partie_id, cave)
    joueur, rang = aveugle.tour(p)
    q = aveugle.questions(p)[rang][1]
    choix = q["juste"] if juste else (q["juste"] + 1) % len(q["choix"])
    data = {"joueur": joueur, "rang": rang, "choix": choix} | champs
    return client.post(f"/aveugle/{partie_id}/reponse", data=data, headers={"HX-Request": "true"})


def _nouvelle(client, url="/aveugle", **data):
    r = client.post(url, data=data, follow_redirects=False)
    assert r.status_code == 303, r.text
    return int(r.headers["location"].rsplit("/", 1)[1])


def test_seuls_les_vins_en_stock_et_reconnus_se_devinent(conn, garnie):
    conn.execute("UPDATE wine SET quantite = 0 WHERE domaine = 'Mas Bleu'")
    assert {f["domaine"] for f in _fiches(conn, garnie)} == {
        "Château Noir",
        "Domaine Gris",
        "Domaine Vert",
        "Mas Rose",
        "Domaine Brun",
    }


def test_aucun_mauvais_choix_defendable_pour_toutes_les_appellations():
    """Un cépage ou une région proposés comme faux ne doivent pas aller avec le même goût ailleurs."""
    r = Random(1)
    for nom in appellations.noms():
        a = appellations.trouver(nom)
        for type_, profil in a.profils.items():
            f = {"region": a.region, "type": type_, "gout": profil["gout"], "cepages": aveugle._cepages(profil)}
            memes = [x for x in aveugle._reperes(type_) if x[1] == f["gout"]]
            if q := aveugle._cepage(f, [], 2026, r):
                faux = [c for i, c in enumerate(q["choix"]) if i != q["juste"]]
                assert q["choix"][q["juste"]] == f["cepages"][0]
                assert not set(faux) & {c for *_, cepages in memes for c in cepages}, nom
            if q := aveugle._region(f, [], 2026, r):
                faux = {c for i, c in enumerate(q["choix"]) if i != q["juste"]}
                assert not faux & {reg for reg, _, cep in memes if cep[:1] == f["cepages"][:1]}, nom


def test_deux_noms_d_un_meme_cepage_ne_se_cotoient_pas():
    assert aveugle._confondus("grenache", "grenache noir")
    assert aveugle._confondus("Mourvèdre", "monastrell")
    assert not aveugle._confondus("pinot noir", "pinot gris")


def test_bouteilles_indiscernables_jamais_opposees(conn, cave):
    lignes = [("A", "", "Pauillac", "rouge", 2010), ("B", "", "Margaux", "rouge", 2011)]
    _remplir(conn, cave, lignes)
    f, g = _fiches(conn, cave)
    assert aveugle._bouteille(f, [f, g], 2026, Random(1)) is None


def test_millesime_sans_annee_future_ni_autre_annee_du_meme_vin(conn, cave):
    lignes = [("A", "", "Volnay", "", 2025), ("A", "", "Volnay", "", 2024)]
    _remplir(conn, cave, lignes)
    f = next(x for x in _fiches(conn, cave) if x["millesime"] == 2025)
    for graine in range(30):
        q = aveugle._millesime(f, _fiches(conn, cave), 2026, Random(graine))
        assert q["choix"][q["juste"]] == 2025
        assert 2024 not in q["choix"] and max(q["choix"]) <= 2026
        assert len(set(q["choix"])) == 4


def test_partie_seul_du_debut_a_la_note(logged, conn, garnie):
    partie_id = _nouvelle(logged)
    total = len(aveugle.questions(_donnees(conn, partie_id, garnie)))
    assert len(_donnees(conn, partie_id, garnie)["manches"]) == 5
    r = _repondre(logged, conn, garnie, partie_id, juste=False)
    assert "La réponse :" in r.text and "Continuer" in r.text
    for _ in range(total - 1):
        r = _repondre(logged, conn, garnie, partie_id)
        assert "Bien vu" in r.text
    assert "Voir ma note" in r.text
    page = logged.get(f"/aveugle/{partie_id}").text
    assert f'<span class="bilan-note">{total - 1}</span> sur {total}' in page
    assert "Ce que tu reconnais" in logged.get("/aveugle").text


def test_double_envoi_ou_choix_inconnu_ne_comptent_pas(logged, conn, garnie):
    partie_id = _nouvelle(logged)
    _repondre(logged, conn, garnie, partie_id)
    _repondre(logged, conn, garnie, partie_id, rang=0)
    _repondre(logged, conn, garnie, partie_id, choix=9)
    _repondre(logged, conn, garnie, partie_id, choix=-1)
    assert [len(r) for r in _donnees(conn, partie_id, garnie)["reponses"]] == [1]


def test_seul_ne_revient_pas_sur_une_reponse_corrigee(logged, conn, garnie):
    partie_id = _nouvelle(logged)
    _repondre(logged, conn, garnie, partie_id)
    logged.post(f"/aveugle/{partie_id}/revenir", data={"joueur": 0, "rang": 1})
    assert aveugle.tour(_donnees(conn, partie_id, garnie)) == (0, 1)


def test_a_table_rien_ne_fuit_avant_la_fin(logged, conn, garnie):
    cible = conn.execute("SELECT id FROM wine WHERE domaine = 'Mas Bleu'").fetchone()["id"]
    partie_id = _nouvelle(logged, "/aveugle/table", vin=cible, joueurs="Léa, <b>Karim</b>,")
    url = f"/aveugle/{partie_id}"
    passage = logged.get(url).text
    assert "Passe le téléphone à Léa" in passage and "Mas Bleu" not in passage
    assert "Mas Bleu" not in logged.get(url + "?devoiler=1").text
    assert "Mas Bleu" not in logged.get("/aveugle").text
    total = len(aveugle.questions(_donnees(conn, partie_id, garnie)))
    r = _repondre(logged, conn, garnie, partie_id, juste=False)
    assert "Bien vu" not in r.text and "Raté" not in r.text and "généreux" not in r.text.lower()
    logged.post(url + "/revenir", data={"joueur": 0, "rang": 1})
    for _ in range(total):
        r = _repondre(logged, conn, garnie, partie_id)
    assert "Passe le téléphone à &lt;b&gt;Karim" in r.text
    for _ in range(total):
        r = _repondre(logged, conn, garnie, partie_id, juste=False)
    assert "Dévoiler la bouteille" in r.text and "Mas Bleu" not in r.text
    revele = logged.get(url + "?devoiler=1").text
    assert "Mas Bleu" in revele and f"{total} sur {total}" in revele and f"0 sur {total}" in revele


def test_refus_de_cacher(logged, conn, garnie):
    assert "Choisis une bouteille" in logged.post("/aveugle/table", data={"vin": "abc"}).text
    r = logged.post("/aveugle/table", data={"vin": "1", "joueurs": ",".join("abcdefghi")})
    assert r.status_code == 400 and "8 personnes au plus" in r.text
    assert logged.get("/aveugle/table").headers["cache-control"] == "no-store"


def test_cave_trop_petite(logged, conn, cave):
    assert "Tu en as 0" in logged.get("/aveugle").text
    assert "Aucune bouteille à cacher" in logged.get("/aveugle/table").text
    r = logged.post("/aveugle")
    assert r.status_code == 400 and "Il faut au moins 3 vins" in r.text


def test_bilan_lisible_apres_suppression_du_vin(logged, conn, garnie):
    partie_id = _nouvelle(logged)
    for _ in aveugle.questions(_donnees(conn, partie_id, garnie)):
        _repondre(logged, conn, garnie, partie_id)
    assert re.search(r'href="/vins/\d+"', logged.get(f"/aveugle/{partie_id}").text)
    conn.execute("DELETE FROM wine")
    page = logged.get(f"/aveugle/{partie_id}")
    assert page.status_code == 200 and not re.search(r'href="/vins/\d+"', page.text)


def test_une_partie_reste_dans_sa_cave(logged, client, conn, garnie):
    partie_id = _nouvelle(logged)
    autre = conn.execute("INSERT INTO cellar(name, code) VALUES ('Autre', 'ZZZZZZ')").lastrowid
    client.cookies.set("acces", acces.cookie_value(conn, autre))
    assert client.get(f"/aveugle/{partie_id}").status_code == 404
    assert client.get(f"/partials/aveugle/{partie_id}").status_code == 404
    data = {"joueur": 0, "rang": 0, "choix": 0}
    assert client.post(f"/aveugle/{partie_id}/reponse", data=data).status_code == 404
    assert client.post(f"/aveugle/{partie_id}/revenir", data=data).status_code == 404
    client.post("/aveugle/effacer")
    assert _donnees(conn, partie_id, garnie)


def test_effacer_et_recommencer(logged, conn, garnie):
    premiere = _nouvelle(logged)
    seconde = _nouvelle(logged)
    assert not _donnees(conn, premiere, garnie) and _donnees(conn, seconde, garnie)
    assert logged.post("/aveugle/effacer").headers["hx-redirect"] == "/aveugle"
    assert not _donnees(conn, seconde, garnie)


def test_un_vin_rate_sort_plus_souvent(conn, cave):
    noms = ["Volnay", "Pauillac", "Cornas", "Morgon", "Cahors", "Bandol", "Chinon", "Madiran", "Fitou", "Pomerol"]
    _remplir(conn, cave, [(f"D{i}", "", n, "rouge", 2015) for i, n in enumerate(noms)])
    tous, r = vins.tous(conn, cave, JOUR), Random(3)
    en_cave = aveugle.fiches(tous)
    for f in en_cave:  # tout est su, sauf D0
        m = aveugle.manche(f, en_cave, 2026, r)
        partie_id = aveugle._creer(conn, cave, aveugle.TABLE, JOUR, [m], [""])
        conn.execute("UPDATE partie SET mode = 'seul' WHERE id = ?", (partie_id,))
        for rang, q in enumerate(m["questions"]):
            decalage = f["domaine"] == "D0"
            choix = (q["juste"] + decalage) % len(q["choix"])
            assert aveugle.repondre(conn, _donnees(conn, partie_id, cave), 0, rang, choix)
    vus = {"D0": 0, "D1": 0}
    for _ in range(200):
        p = _donnees(conn, aveugle.jouer_seul(conn, cave, tous, JOUR, r), cave)
        for m in p["manches"]:
            if m["domaine"] in vus:
                vus[m["domaine"]] += 1
    assert vus["D0"] > 1.3 * vus["D1"]


def test_base_existante_recoit_la_table(conn):
    from app import db

    conn.execute("DROP TABLE partie")
    db.init()
    assert "donnees" in db.columns(conn, "partie")
