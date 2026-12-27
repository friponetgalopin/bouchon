import pytest
from fastapi.testclient import TestClient

from app import acces, config, db
from app.main import app
from app.web import version_interface


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Base temporaire : chaque test part d'un DATA_DIR vide, au 1er décembre 2026."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(config, "DATE", "2026-12-01")
    db.init()
    acces.init()
    ouverte = db.connect()
    ouverte.execute("UPDATE cellar SET pages = '*'")  # une cave installée ; celle qui débute : test_paliers.py
    ouverte.close()
    return tmp_path


@pytest.fixture
def client(data_dir):
    """Visiteur sans code."""
    with TestClient(app, headers={"X-Interface": version_interface()}) as c:
        yield c


@pytest.fixture
def conn(data_dir):
    c = db.connect()
    yield c
    c.close()


@pytest.fixture
def cave(conn):
    return conn.execute("SELECT id FROM cellar").fetchone()["id"]


@pytest.fixture
def logged(client, conn, cave):
    """Visiteur dont la cave (la première) est ouverte."""
    client.cookies.set("acces", acces.cookie_value(conn, cave))
    return client
