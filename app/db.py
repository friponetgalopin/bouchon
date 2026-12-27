"""SQLite sans ORM : une connexion par requête, requêtes paramétrées, migrations additives."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Une cave = un code d'accès. Toute donnée porte son cellar_id, et toute requête filtre dessus.
CREATE TABLE IF NOT EXISTS cellar (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    code       TEXT NOT NULL UNIQUE,
    titre      TEXT NOT NULL DEFAULT '',     -- le nom choisi, affiché ; vide = name, qui reste l'identifiant unique
    pages      TEXT NOT NULL DEFAULT '',     -- clés des pages déjà vues (paliers.py) ; « * » = toutes
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Codes ratés, pour le blocage par IP ; effacés après 15 minutes.
CREATE TABLE IF NOT EXISTS attempt (
    ip TEXT NOT NULL,
    at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- À l'aveugle : une partie, ses questions et ses réponses. Le nom des vins y est recopié, elle leur survit.
CREATE TABLE IF NOT EXISTS partie (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    mode      TEXT NOT NULL,  -- seul | table
    date      TEXT NOT NULL,
    finie     INTEGER NOT NULL DEFAULT 0,
    donnees   TEXT NOT NULL   -- JSON : joueurs, manches (vin et questions), reponses
);
CREATE INDEX IF NOT EXISTS partie_cellar ON partie(cellar_id);

CREATE TABLE IF NOT EXISTS wine (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id    INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    domaine      TEXT NOT NULL DEFAULT '',
    cuvee        TEXT NOT NULL DEFAULT '',
    appellation  TEXT NOT NULL DEFAULT '',
    region       TEXT NOT NULL DEFAULT '',
    millesime    INTEGER,
    quantite     INTEGER NOT NULL DEFAULT 0 CHECK (quantite >= 0),
    prix_achat   INTEGER,  -- centimes
    valeur       INTEGER,  -- centimes, par bouteille
    date_achat   TEXT,
    garde_debut  INTEGER,
    garde_fin    INTEGER,
    notes        TEXT NOT NULL DEFAULT '',
    etoile       INTEGER NOT NULL DEFAULT 0,  -- 1 = vin exceptionnel
    couleur      TEXT NOT NULL DEFAULT '',    -- rouge | blanc | rosé | bulles | doux, vide = d'après l'appellation
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS wine_cellar ON wine(cellar_id);

-- Le vin est recopié en toutes lettres : un mouvement survit à la suppression de sa ligne de cave.
CREATE TABLE IF NOT EXISTS movement (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id   INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    wine_id     INTEGER REFERENCES wine(id) ON DELETE SET NULL,
    date        TEXT,
    mouvement   TEXT NOT NULL DEFAULT '',  -- entrée | sortie
    vin         TEXT NOT NULL,             -- « Domaine – Cuvée »
    millesime   INTEGER,
    nombre      INTEGER,
    commentaire TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS movement_cellar ON movement(cellar_id);
CREATE INDEX IF NOT EXISTS movement_wine ON movement(wine_id);

-- Le carnet : un vin goûté, chez soi ou ailleurs. Recopié en toutes lettres, comme dans movement.
CREATE TABLE IF NOT EXISTS tasting (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id   INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    wine_id     INTEGER REFERENCES wine(id) ON DELETE SET NULL,  -- vide : bu ailleurs, ou plus en cave
    domaine     TEXT NOT NULL DEFAULT '',
    cuvee       TEXT NOT NULL DEFAULT '',
    appellation TEXT NOT NULL DEFAULT '',
    region      TEXT NOT NULL DEFAULT '',
    couleur     TEXT NOT NULL DEFAULT '',
    millesime   INTEGER,
    garde_debut INTEGER,
    garde_fin   INTEGER,
    date        TEXT NOT NULL,
    note        INTEGER NOT NULL CHECK (note BETWEEN 0 AND 5),  -- 0 = bouteille abîmée, hors des goûts
    reproches   TEXT NOT NULL DEFAULT '',  -- clés de gouts.REPROCHES, séparées par des virgules
    plat        TEXT NOT NULL DEFAULT '',
    commentaire TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS tasting_cellar ON tasting(cellar_id);
CREATE INDEX IF NOT EXISTS tasting_wine ON tasting(wine_id);

-- Un casier : des rangées (A, B… de haut en bas), des colonnes (1, 2… de gauche à droite), n bouteilles par place.
CREATE TABLE IF NOT EXISTS rack (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id  INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    nom        TEXT NOT NULL,
    rangees    INTEGER NOT NULL,
    colonnes   INTEGER NOT NULL,
    par_place  INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS rack_cellar ON rack(cellar_id);

-- Une ligne = une bouteille rangée. movement_id renseigné = bue, place libre, gardée pour « Annuler ».
CREATE TABLE IF NOT EXISTS slot (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id   INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    rack_id     INTEGER NOT NULL REFERENCES rack(id) ON DELETE CASCADE,
    rangee      INTEGER NOT NULL,
    colonne     INTEGER NOT NULL,
    wine_id     INTEGER NOT NULL REFERENCES wine(id) ON DELETE CASCADE,
    movement_id INTEGER REFERENCES movement(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS slot_cellar ON slot(cellar_id);
CREATE INDEX IF NOT EXISTS slot_rack ON slot(rack_id);
CREATE INDEX IF NOT EXISTS slot_wine ON slot(wine_id);
CREATE INDEX IF NOT EXISTS slot_movement ON slot(movement_id);

-- Une clé tirée par le téléphone pour chaque geste : le même geste renvoyé après une coupure ne compte qu'une fois.
-- Pas de clé étrangère vers movement ni wine : la trace doit survivre à une annulation ou à un import.
CREATE TABLE IF NOT EXISTS geste (
    cellar_id   INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    cle         TEXT NOT NULL,
    movement_id INTEGER,  -- la bouteille bue ou ajoutée
    wine_id     INTEGER,  -- le vin créé
    PRIMARY KEY (cellar_id, cle)
);

-- La carte des vins montrée aux invités. jeton : secret du lien, NULL tant qu'elle n'est pas partagée.
CREATE TABLE IF NOT EXISTS carte (
    cellar_id  INTEGER PRIMARY KEY REFERENCES cellar(id) ON DELETE CASCADE,
    titre      TEXT NOT NULL DEFAULT '',
    sous_titre TEXT NOT NULL DEFAULT '',
    decrire    INTEGER NOT NULL DEFAULT 1,  -- 1 = une ligne de goût sous chaque vin
    jeton      TEXT UNIQUE
);

-- Un vin mis ou retiré à la main, et son mot. La ligne survit au vin : après un import, cle le retrouve,
-- sinon une bouteille gardée pour soi reviendrait sous les yeux des invités.
CREATE TABLE IF NOT EXISTS carte_vin (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    wine_id   INTEGER UNIQUE REFERENCES wine(id) ON DELETE SET NULL,
    cle       TEXT NOT NULL,             -- domaine, cuvée et millésime normalisés
    choix     TEXT NOT NULL DEFAULT '',  -- oui | non, vide = choix automatique
    mot       TEXT NOT NULL DEFAULT ''   -- écrit pour les invités, distinct de wine.notes
);
CREATE INDEX IF NOT EXISTS carte_vin_cellar ON carte_vin(cellar_id);

-- Tout ce qui n'est pas du vin. À part de wine : rien de ce qui parle de vin ne doit le lire.
CREATE TABLE IF NOT EXISTS autre (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    cellar_id  INTEGER NOT NULL REFERENCES cellar(id) ON DELETE CASCADE,
    nom        TEXT NOT NULL,
    genre      TEXT NOT NULL DEFAULT '',  -- texte libre : rhum, bière, sirop…
    quantite   INTEGER NOT NULL DEFAULT 1 CHECK (quantite >= 0),
    notes      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS autre_cellar ON autre(cellar_id);
"""


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    # isolation_level=None : transactions explicites. check_same_thread=False : FastAPI ouvre la connexion dans un
    # fil et l'utilise dans un autre ; c'est sûr, une connexion ne sert qu'à une requête, une étape à la fois.
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Dépendance FastAPI : conn=Depends(db.get_db)."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Plusieurs écritures liées : with db.transaction(conn): ... Dans une transaction déjà ouverte, s'y joint."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn: sqlite3.Connection) -> None:
    """Évolutions du schéma : uniquement ajouter (colonne absente, ligne absente). Jamais DROP ni RENAME.

    Chaque migration a son test dans tests/test_migration.py.
    """
    if "etoile" not in columns(conn, "wine"):
        conn.execute("ALTER TABLE wine ADD COLUMN etoile INTEGER NOT NULL DEFAULT 0")
    if "couleur" not in columns(conn, "wine"):
        conn.execute("ALTER TABLE wine ADD COLUMN couleur TEXT NOT NULL DEFAULT ''")
    if "titre" not in columns(conn, "cellar"):
        conn.execute("ALTER TABLE cellar ADD COLUMN titre TEXT NOT NULL DEFAULT ''")
    if "pages" not in columns(conn, "cellar"):
        conn.execute("ALTER TABLE cellar ADD COLUMN pages TEXT NOT NULL DEFAULT ''")
        # Une cave qui sert déjà garde toutes ses pages.
        for table in ("wine", "autre", "movement", "tasting", "rack"):
            conn.execute(f"UPDATE cellar SET pages = '*' WHERE id IN (SELECT cellar_id FROM {table})")


def init() -> None:
    """Crée ou met à jour la base. Idempotent : lancé à chaque déploiement."""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
    finally:
        conn.close()


def setting(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
