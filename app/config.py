"""Configuration : uniquement des variables d'environnement BOUCHON_*, avec des défauts pour le dev.

En prod, stack-deploy les pose dans l'unité systemd (DATA_DIR, PORT, BASE_URL) ;
les secrets applicatifs vont dans /home/bouchon/env (voir la référence deploy du skill).
"""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

PREFIX = "BOUCHON_"


def env(name: str, default: str = "") -> str:
    return os.environ.get(PREFIX + name, default)


TITLE = "Bouchon"
DATA_DIR = Path(env("DATA_DIR", "data"))
DB_PATH = DATA_DIR / "bouchon.sqlite3"
HOST = env("HOST", "127.0.0.1")
PORT = int(env("PORT", "8000"))
BASE_URL = env("BASE_URL", f"http://localhost:{PORT}")
SECURE = BASE_URL.startswith("https://")  # cookies Secure + HSTS seulement en HTTPS
TZ = ZoneInfo(env("TZ", "Europe/Paris"))
PUBLIC = env("PUBLIC", "1") == "1"  # 0 = interne : robots Disallow + X-Robots-Tag noindex
DATE = env("DATE")  # AAAA-MM-JJ : force la date du jour, pour une démonstration ou une vérification
MAX_BODY = 5 * 1024 * 1024  # octets : un fichier de cave en fait quelques dizaines de milliers
