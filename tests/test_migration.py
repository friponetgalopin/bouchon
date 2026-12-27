"""Une migration ne perd jamais de données : on part de l'ancien schéma, on lance init(), on vérifie.
Ajouter un test ici pour chaque évolution de db._migrate()."""

import sqlite3

from app import config, db


def test_init_idempotent_sans_perte(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    old = sqlite3.connect(config.DB_PATH)
    old.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    old.execute("INSERT INTO settings VALUES ('code', 'ABC123')")
    old.commit()
    old.close()

    db.init()
    db.init()

    conn = db.connect()
    assert db.setting(conn, "code") == "ABC123"
    conn.close()


def test_ajout_de_l_etoile_et_du_type(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    db.init()
    conn = db.connect()
    conn.execute("ALTER TABLE wine DROP COLUMN etoile")
    conn.execute("ALTER TABLE wine DROP COLUMN couleur")
    conn.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123')")
    conn.execute("INSERT INTO wine(cellar_id, domaine, quantite) VALUES (1, 'Mas', 4)")
    db.init()
    w = conn.execute("SELECT domaine, quantite, etoile, couleur FROM wine").fetchone()
    assert tuple(w) == ("Mas", 4, 0, "")
    conn.close()


def test_toutes_les_tables_s_ajoutent_ensemble_a_une_cave_existante(tmp_path, monkeypatch):
    """Une cave d'avant le carnet, les casiers, la carte, les gestes et le quiz : tout s'ajoute, rien ne bouge."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    db.init()
    conn = db.connect()
    nouvelles = {"tasting", "slot", "rack", "carte_vin", "carte", "geste", "partie", "autre"}
    for table in ("tasting", "slot", "rack", "carte_vin", "carte", "geste", "partie", "autre"):
        conn.execute(f"DROP TABLE {table}")
    conn.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123')")
    conn.execute("INSERT INTO wine(cellar_id, domaine, quantite, etoile) VALUES (1, 'Mas', 4, 1)")
    conn.execute("INSERT INTO movement(cellar_id, wine_id, vin, nombre) VALUES (1, 1, 'Mas', 2)")
    db.init()
    db.init()
    presentes = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert nouvelles <= presentes
    assert tuple(conn.execute("SELECT domaine, quantite, etoile FROM wine").fetchone()) == ("Mas", 4, 1)
    assert tuple(conn.execute("SELECT wine_id, nombre FROM movement").fetchone()) == (1, 2)
    conn.close()


def test_ajout_du_nom_choisi_et_des_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    db.init()
    conn = db.connect()
    conn.execute("ALTER TABLE cellar DROP COLUMN titre")
    conn.execute("ALTER TABLE cellar DROP COLUMN pages")
    conn.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123'), ('Vide', 'ABC124'), ('Bue', 'ABC125')")
    conn.execute("INSERT INTO wine(cellar_id, domaine) VALUES (1, 'Mas')")
    conn.execute("INSERT INTO movement(cellar_id, vin, nombre) VALUES (3, 'Mas', 1)")
    db.init()
    db.init()
    caves = [tuple(c) for c in conn.execute("SELECT name, code, titre, pages FROM cellar ORDER BY id")]
    assert caves == [("A", "ABC123", "", "*"), ("Vide", "ABC124", "", ""), ("Bue", "ABC125", "", "*")]
    conn.close()
