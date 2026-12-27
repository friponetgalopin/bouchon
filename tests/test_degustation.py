"""Le carnet : les goûts déduits des notes, puis les pages."""

from datetime import date

from app import acces, appellations, degustation, gouts, vins
from tests.test_cave import HTMX, vin

J = date(2026, 12, 1)


def note(appellation, valeur, couleur="", domaine=None, jour="2026-11-01", reproches=(), **champs):
    """Une dégustation telle que degustation.toutes() la rend."""
    d = dict.fromkeys(degustation.COPIES, "") | {"millesime": None, "garde_debut": None, "garde_fin": None}
    d |= {"domaine": domaine or f"{appellation} {valeur}", "appellation": appellation, "couleur": couleur} | champs
    d |= appellations.completer(d)
    return d | {"note": valeur, "date": jour, "reproches": list(reproches)}


def bouteille(appellation, couleur=""):
    return note(appellation, 0, couleur, domaine="Jamais goûté")


LEGERS = [
    note("Morgon", 5), note("Fleurie", 5), note("Beaujolais", 4), note("Pauillac", 1), note("Margaux", 2),
    note("Madiran", 1),
]  # fmt: skip


# ——— calculs ———


def test_chaque_profil_a_une_saveur_reconnue():
    for w in gouts._candidats():
        assert gouts.saveurs(w["profil"]["gout"]), w["appellation"]


def test_gouts_sans_assez_de_vins():
    assert gouts.calculer([]) == gouts.Gouts()
    g = gouts.calculer(LEGERS[:3])
    assert not g.fiable and not gouts.portrait(g) and gouts.affinite(g, bouteille("Brouilly")) is None


def test_gouts_et_affinite():
    g = gouts.calculer(LEGERS)
    assert g.effets["Cépages", "gamay"].ecart > gouts.SEUIL > -gouts.SEUIL > g.effets["Goût", "puissant"].ecart
    texte = " ".join(gouts.portrait(g))
    assert "Gamay." in texte and "Moins bien notés : puissants et tanniques" in texte
    aime, evite = gouts.affinite(g, bouteille("Brouilly")), gouts.affinite(g, bouteille("Pauillac"))
    assert (aime.verdict, evite.verdict) == ("Proche de tes meilleures notes", "Loin de tes meilleures notes")
    assert "Gamay" in aime.pour and "Fruits noirs" in evite.contre and not aime.nouveau
    assert gouts.affinite(g, bouteille("Inconnue")) is None


def test_un_seul_vin_ne_fait_pas_un_gout():
    """Le même vin bu dix fois compte une fois, et un trait vu une fois n'est pas annoncé."""
    memes = [note("Morgon", 5, domaine="Lapierre", jour=f"2026-10-{i:02d}") for i in range(1, 11)]
    g = gouts.calculer(memes)
    assert g.vins == 1 and not g.fiable and not g.effets["Cépages", "gamay"].net


def test_bouteille_abimee_ignoree():
    assert gouts.calculer([*LEGERS, note("Brouilly", 0)]) == gouts.calculer(LEGERS)


def test_tout_noter_pareil_ne_dit_rien():
    trois = [note(a, 3) for a in ("Morgon", "Pauillac", "Chablis", "Sancerre", "Madiran")]
    assert gouts.portrait(gouts.calculer(trois)) == []


def test_reproche_vise_un_trait():
    """Un vin plutôt aimé mais « trop puissant » baisse ce trait, pas la note du vin."""
    sans = gouts.calculer([*LEGERS, note("Cahors", 4)])
    avec = gouts.calculer([*LEGERS, note("Cahors", 4, reproches=["puissant"])])
    puissant = ("Goût", "puissant")
    assert avec.effets[puissant].ecart < sans.effets[puissant].ecart and avec.moyenne == sans.moyenne


def test_maturite():
    assert [gouts.maturite(2020, 2032, a) for a in (2018, 2023, 2026, 2030, 2040)] == [
        "jeune", "jeune", "point", "mur", "mur",
    ]  # fmt: skip
    assert gouts.maturite(None, 2030, 2026) is None


def test_surprise():
    assert "Mieux noté que" in gouts.surprise([*LEGERS, note("Saint-Estèphe", 5)], note("Saint-Estèphe", 5))
    assert gouts.surprise(LEGERS, LEGERS[0]) == ""


def test_appellations_a_essayer():
    g = gouts.calculer(LEGERS)
    essais = gouts.a_essayer(g, {"Morgon", "Fleurie", "Beaujolais", "Brouilly"})
    noms, regions = [w["connue"] for w, _ in essais], [w["region"] for w, _ in essais]
    assert essais and "Brouilly" not in noms and len(set(regions)) == len(regions)


def test_conseils_de_la_cave(conn, cave):
    g = gouts.calculer(LEGERS)
    vin(conn, cave, domaine="Bon", appellation="Brouilly", millesime=2023)
    vin(conn, cave, domaine="Star", appellation="Brouilly", millesime=2023)
    conn.execute("UPDATE wine SET etoile = 1 WHERE domaine = 'Star'")
    vin(conn, cave, domaine="Vide", appellation="Brouilly", millesime=2023, quantite=0)
    vin(conn, cave, domaine="Dur", appellation="Pauillac", millesime=2010)
    vin(conn, cave, domaine="Bébé", appellation="Pauillac", millesime=2025)
    c = gouts.pour_la_cave(g, vins.tous(conn, cave, J), J.year)
    assert [w["domaine"] for w, _ in c["À ton goût"]] == ["Bon"]
    assert [w["domaine"] for w, _ in c["Moins à ton goût"]] == ["Dur"]


# ——— pages ———


def remplir(logged):
    for appellation, valeur in (("Morgon", 5), ("Fleurie", 5), ("Pauillac", 1), ("Margaux", 1), ("Beaujolais", 4)):
        saisie = {"domaine": f"D {appellation}", "appellation": appellation, "note": valeur, "date": "2026-11-20"}
        r = logged.post("/carnet", data=saisie, headers=HTMX)
        assert r.headers["hx-redirect"] == "/carnet" and "toast-suivant" in r.headers["hx-trigger"]


def test_bues_vide_puis_remplie(logged):
    assert "/carnet" in logged.get("/").text
    assert "Les bouteilles bues arrivent ici" in logged.get("/carnet").text
    remplir(logged)
    r = logged.get("/carnet").text
    assert "Novembre 2026" in r and "Mémorable" in r and "bouteilles en 2026" not in r  # bues ailleurs


def test_une_note_rejoint_sa_bouteille(conn, cave):
    w = vin(conn, cave, domaine="Mas", cuvee="Un", millesime=2019, quantite=9)
    for jour in (date(2026, 11, 1), date(2026, 11, 20)):
        vins.mouvement(conn, cave, w, vins.SORTIE, 2, jour, "Avec le gigot")
    vide = dict.fromkeys(degustation.COPIES, "") | {"millesime": None, "garde_debut": None, "garde_fin": None}
    ligne = {"note": 4, "reproches": "", "plat": "", "commentaire": ""}
    mas = vide | {"domaine": "Mas", "cuvee": "Un", "millesime": 2019}
    lendemain = degustation.ajouter(conn, cave, w, mas, ligne | {"date": "2026-11-21"})
    ailleurs = degustation.ajouter(conn, cave, None, vide | {"domaine": "Resto"}, ligne | {"date": "2026-11-10"})
    vues = [(d["date"], d["id"], d["nombre"], d["de_la_cave"]) for d in degustation.bues(conn, cave)]
    assert vues == [
        ("2026-11-20", lendemain, 2, True),
        ("2026-11-10", ailleurs, 1, False),
        ("2026-11-01", None, 2, True),
    ]
    vins.supprimer(conn, cave, w)  # la sortie reste, sous le nom écrit au journal
    vues = degustation.bues(conn, cave)
    assert [d["id"] for d in vues] == [lendemain, ailleurs, None] and vues[2]["domaine"] == "Mas – Un"
    conn.execute("UPDATE movement SET date = NULL, nombre = NULL WHERE date = '2026-11-01'")  # vieux tableur
    assert degustation.bues(conn, cave)[2]["date"] == ""


def test_bouteille_sans_date_affichee(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas", quantite=2)
    logged.post(f"/vins/{w}/boire")
    conn.execute("UPDATE movement SET date = NULL")
    assert "Sans date" in logged.get("/carnet").text


def test_recherche_dans_les_bues(logged):
    remplir(logged)
    r = logged.get("/partials/carnet?q=gamay", headers=HTMX).text
    assert "<html" not in r and "D Morgon" in r and "D Pauillac" not in r
    assert "Aucune bouteille bue ne correspond" in logged.get("/partials/carnet?q=zzz").text


def test_voir_toutes_les_notes(logged):
    for i in range(22):
        logged.post("/carnet", data={"domaine": f"D{i}", "note": "3", "date": "2026-11-20"})
    r = logged.get("/partials/carnet").text
    assert r.count("<li>") == 20 and "Voir les 2 autres" in r
    assert logged.get("/partials/carnet?tout=1").text.count("<li>") == 22


def test_noter_une_bouteille_bue(logged, conn, cave):
    w = vin(conn, cave, domaine="Mas Test", appellation="Terrasses du Larzac", millesime=2019, garde_fin=2030)
    r = logged.post(f"/vins/{w}/boire", headers=HTMX | {"HX-Target": "fenetre-contenu"}).text
    assert f"/carnet/noter?vin={w}" in r
    assert "Noter ce vin" not in logged.post(f"/vins/{w}/ajouter", headers={"HX-Target": "fenetre-contenu"}).text
    assert "a-noter" in logged.get("/carnet").text
    assert "Mas Test" in logged.get(f"/carnet/noter?vin={w}&bu_le=2026-12-01").text
    saisie = {"wine_id": w, "note": "4", "date": "2026-12-01", "reproches": ["boise", "pirate"], "plat": "gigot"}
    logged.post("/carnet", data=saisie)
    t = conn.execute("SELECT * FROM tasting").fetchone()
    assert (t["wine_id"], t["domaine"], t["millesime"], t["garde_fin"], t["reproches"], t["plat"]) == (
        w, "Mas Test", 2019, 2030, "boise", "gigot",
    )  # fmt: skip
    assert "a-noter" not in logged.get("/carnet").text
    avis = logged.get(f"/partials/carnet/vin/{w}").text
    assert "très bon" in avis and "<html" not in avis


def test_affinite_sur_la_page_du_vin(logged, conn, cave):
    w = vin(conn, cave, domaine="Bon", appellation="Brouilly", millesime=2023)
    assert "À ton goût" not in logged.get(f"/partials/carnet/vin/{w}").text
    remplir(logged)
    assert "Proche de tes meilleures notes" in logged.get(f"/partials/carnet/vin/{w}").text


def test_refus_garde_la_saisie(logged, conn):
    r = logged.post("/carnet", data={"plat": "Daube", "millesime": "abc", "date": "2027-01-01", "reproches": "boise"})
    assert r.status_code == 200 and "<html" not in r.text
    for texte in (
        "Un verre à choisir",
        "Domaine ou appellation à indiquer",
        "Année de 1900",
        "ou un jour passé",
        "Rien n",
    ):
        assert texte in r.text
    assert 'value="Daube"' in r.text and 'value="abc"' in r.text and 'value="2027-01-01"' in r.text
    assert 'value="boise" checked' in r.text
    assert not conn.execute("SELECT 1 FROM tasting").fetchone()


def test_modifier_et_supprimer(logged, conn):
    logged.post("/carnet", data={"domaine": "Avant", "appellation": "Morgon", "note": "2", "date": "2026-11-20"})
    t = conn.execute("SELECT id FROM tasting").fetchone()["id"]
    assert 'value="Avant"' in logged.get(f"/carnet/{t}").text
    assert "Un verre à choisir" in logged.post(f"/carnet/{t}", data={"domaine": "Après", "date": "2026-11-20"}).text
    logged.post(f"/carnet/{t}", data={"domaine": "Après", "note": "0", "date": "2026-11-19"})
    r = conn.execute("SELECT * FROM tasting").fetchone()
    assert (r["domaine"], r["note"], r["date"]) == ("Après", 0, "2026-11-19")
    assert logged.delete(f"/carnet/{t}").headers["hx-redirect"] == "/carnet"
    assert not conn.execute("SELECT 1 FROM tasting").fetchone()
    assert logged.delete(f"/carnet/{t}").status_code == 404


def test_la_note_survit_au_vin(logged, conn, cave):
    w = vin(conn, cave, domaine="Parti", appellation="Morgon", millesime=2020)
    logged.post("/carnet", data={"wine_id": w, "note": "5", "date": "2026-12-01"})
    logged.delete(f"/vins/{w}")
    d = degustation.toutes(conn, cave)[0]
    assert (d["domaine"], d["wine_id"], d["note"]) == ("Parti", None, 5)
    revenu = vin(conn, cave, domaine="parti", appellation="Fleurie", millesime=2020)  # import : même vin, autre ligne
    d = degustation.toutes(conn, cave)[0]
    assert (d["wine_id"], d["appellation"]) == (revenu, "Fleurie")


def test_carnet_d_une_autre_cave(logged, conn, cave):
    autre = acces.create_cellar(conn, "Autre")
    w = vin(conn, autre, domaine="Secret")
    copie = dict.fromkeys(degustation.COPIES, "") | {"domaine": "Secret", "millesime": None}
    ligne = {"date": "2026-11-01", "note": 5, "reproches": "", "plat": "", "commentaire": ""}
    t = degustation.ajouter(conn, autre, w, copie, ligne)
    assert "Secret" not in logged.get("/carnet").text
    for r in (
        logged.get(f"/carnet/{t}"),
        logged.post(f"/carnet/{t}", data={"note": "1", "date": "2026-11-01"}),
        logged.delete(f"/carnet/{t}"),
        logged.get(f"/carnet/noter?vin={w}"),
        logged.get(f"/partials/carnet/vin/{w}"),
        logged.post("/carnet", data={"wine_id": w, "note": "1", "date": "2026-11-01"}),
    ):
        assert r.status_code == 404
    assert conn.execute("SELECT count(*), max(note) FROM tasting").fetchone()[:] == (1, 5)


def test_carnet_ferme_sans_code(client):
    for url in ("/carnet", "/carnet/noter", "/partials/carnet"):
        assert client.get(url, follow_redirects=False).status_code == 303
