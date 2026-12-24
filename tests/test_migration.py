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


def test_ajout_du_carnet(tmp_path, monkeypatch):
def test_ajout_de_la_carte(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    db.init()
    conn = db.connect()
    conn.execute("DROP TABLE tasting")
    conn.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123')")
    conn.execute("INSERT INTO wine(cellar_id, domaine, quantite) VALUES (1, 'Mas', 4)")
    conn.execute("INSERT INTO movement(cellar_id, wine_id, vin) VALUES (1, 1, 'Mas')")
    db.init()
    db.init()
    assert tuple(conn.execute("SELECT domaine, quantite FROM wine").fetchone()) == ("Mas", 4)
    assert conn.execute("SELECT count(*) FROM movement").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM tasting").fetchone()[0] == 0
    conn.execute("DROP TABLE carte")
    conn.execute("DROP TABLE carte_vin")
    conn.execute("INSERT INTO cellar(name, code) VALUES ('A', 'ABC123')")
    conn.execute("INSERT INTO wine(cellar_id, domaine, quantite) VALUES (1, 'Mas', 4)")
    db.init()
    assert conn.execute("SELECT quantite FROM wine").fetchone()[0] == 4
    assert {"jeton", "decrire"} <= db.columns(conn, "carte") and "cle" in db.columns(conn, "carte_vin")
    conn.close()
