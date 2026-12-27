"""Verrou : un code de 6 caractères par cave. Le code ouvre une cave et une seule ; il n'y a pas de compte."""

import hmac
import secrets
import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response

from app import config, db, paliers
from app.web import is_htmx, render

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O ni 1/I
MAX_ATTEMPTS = 5
BLOCK_MINUTES = 15
MAX_NOM = 40
MAX_CELLARS = 50  # raccourci : création ouverte à tous, plafonnée ; à revoir si le public s'élargit
OPEN_PATHS = {"/code", "/nouvelle-cave", "/healthz", "/healthz/lb", "/robots.txt", "/manifest.webmanifest", "/sw.js"}
OPEN_PATHS |= {"/hors-ligne"}  # une page vide : le téléphone la garde d'avance et la remplit avec ses propres données

router = APIRouter()


def _new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(6))


def create_cellar(conn: sqlite3.Connection, name: str) -> int:
    name = name.strip()
    if not name:
        raise ValueError("Donne un nom à la cave.")
    if conn.execute("SELECT 1 FROM cellar WHERE name = ?", (name,)).fetchone():
        raise ValueError(f"Une cave s'appelle déjà « {name} ».")
    return conn.execute("INSERT INTO cellar(name, code) VALUES (?, ?)", (name, _new_code())).lastrowid


def renew_code(conn: sqlite3.Connection, name: str) -> None:
    if not conn.execute("UPDATE cellar SET code = ? WHERE name = ?", (_new_code(), name)).rowcount:
        raise ValueError(f"Aucune cave ne s'appelle « {name} ».")


def nom(conn: sqlite3.Connection, cellar_id: int) -> str:
    return conn.execute("SELECT coalesce(nullif(titre, ''), name) FROM cellar WHERE id = ?", (cellar_id,)).fetchone()[0]


def nommer(conn: sqlite3.Connection, cellar_id: int, titre: str) -> None:
    """Le nom affiché. Deux caves peuvent porter le même : personne n'apprend ainsi le nom de celle d'un autre."""
    titre = " ".join(titre.split())
    if not 1 <= len(titre) <= MAX_NOM:
        raise ValueError(f"Nom à indiquer, {MAX_NOM} caractères au plus.")
    conn.execute("UPDATE cellar SET titre = ? WHERE id = ?", (titre, cellar_id))


def init() -> None:
    """Clé de signature et première cave, créées une seule fois."""
    conn = db.connect()
    try:
        with db.transaction(conn):
            if not db.setting(conn, "secret_key"):
                db.set_setting(conn, "secret_key", secrets.token_hex(32))
            if not conn.execute("SELECT 1 FROM cellar").fetchone():
                create_cellar(conn, "Ma cave")
    finally:
        conn.close()


def _signature(conn: sqlite3.Connection, cellar: sqlite3.Row) -> str:
    key = db.setting(conn, "secret_key").encode()
    return hmac.new(key, f"{cellar['id']}:{cellar['code']}".encode(), "sha256").hexdigest()


def cookie_value(conn: sqlite3.Connection, cellar_id: int) -> str:
    cellar = conn.execute("SELECT id, code FROM cellar WHERE id = ?", (cellar_id,)).fetchone()
    return f"{cellar_id}.{_signature(conn, cellar)}"


def cellar_from_cookie(conn: sqlite3.Connection, value: str) -> int | None:
    """La cave ouverte par ce cookie ; None s'il est absent, falsifié, ou si le code a changé."""
    raw_id, _, signature = value.partition(".")
    if not (raw_id.isascii() and raw_id.isdigit() and len(raw_id) < 10):
        return None
    cellar = conn.execute("SELECT id, code FROM cellar WHERE id = ?", (int(raw_id),)).fetchone()
    if cellar and hmac.compare_digest(_signature(conn, cellar).encode(), signature.encode()):
        return cellar["id"]
    return None


async def gate(request: Request, call_next):
    """Middleware : rien ne passe sans cookie valable, sauf OPEN_PATHS, /static et la carte des invités."""
    path = request.url.path
    if request.method not in ("GET", "HEAD"):
        # Les navigateurs annoncent l'origine : un formulaire posté depuis un autre site est refusé (CSRF).
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return PlainTextResponse("Requête refusée : elle vient d'un autre site.", status_code=403)
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit() or int(length) > config.MAX_BODY:
            return PlainTextResponse("Fichier trop lourd : 5 Mo au maximum.", status_code=413)
    if path in OPEN_PATHS or path.startswith(("/static/", "/invite/")):  # /invite/ : le jeton du lien fait foi
        return await call_next(request)
    conn = db.connect()
    try:
        cellar_id = cellar_from_cookie(conn, request.cookies.get("acces", ""))
        if cellar_id:
            request.state.pages = paliers.etat(conn, cellar_id, path if request.method == "GET" else "")
    finally:
        conn.close()
    if cellar_id is None:
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Code d'accès requis"}, status_code=401)
        if is_htmx(request):
            return Response(headers={"HX-Redirect": "/code"})
        return RedirectResponse(f"/code?next={quote(path)}", status_code=303)
    request.state.cellar_id = cellar_id
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"  # rien à relire avec « Précédent » une fois verrouillé
    return response


def current_cellar(request: Request) -> int:
    """Dépendance : cave=Depends(current_cellar). Seule source du cellar_id, jamais un paramètre d'URL."""
    return request.state.cellar_id


def _safe_next(path: str) -> str:
    ok = path.startswith("/") and not path.startswith("//") and "\\" not in path and path.isprintable()
    return path if ok else "/"


@router.get("/code")
def code_page(request: Request, next: str = "/"):
    return render(request, "code.html", next=_safe_next(next))


@router.post("/code")
def enter_code(request: Request, code: str = Form(""), next: str = Form("/"), conn=Depends(db.get_db)):
    ip = request.client.host if request.client else "?"
    next = _safe_next(next)
    conn.execute("DELETE FROM attempt WHERE at <= datetime('now', ?)", (f"-{BLOCK_MINUTES} minutes",))
    # Fenêtre glissante : l'accès rouvre quand le plus ancien des 5 derniers échecs expire.
    failures = conn.execute(
        "SELECT (julianday(at) - julianday('now')) * 1440 + ? AS wait"
        " FROM attempt WHERE ip = ? ORDER BY at DESC LIMIT ?",
        (BLOCK_MINUTES, ip, MAX_ATTEMPTS),
    ).fetchall()
    if len(failures) >= MAX_ATTEMPTS:
        minutes = max(1, int(failures[-1]["wait"]) + 1)
        error = f"Trop d'essais. Réessayer dans {minutes} min."
        return render(request, "code.html", status_code=429, next=next, error=error)
    cellar = conn.execute("SELECT id FROM cellar WHERE code = ?", ("".join(code.split()).upper(),)).fetchone()
    if not cellar:
        conn.execute("INSERT INTO attempt(ip) VALUES (?)", (ip,))
        left = MAX_ATTEMPTS - len(failures) - 1
        error = "Ce code n'ouvre aucune cave. " + (
            f"Encore {left} essai{'s' if left > 1 else ''}." if left else f"Réessayer dans {BLOCK_MINUTES} min."
        )
        return render(request, "code.html", status_code=400, next=next, error=error)
    conn.execute("DELETE FROM attempt WHERE ip = ?", (ip,))
    return _open(conn, cellar["id"], next)


def _open(conn: sqlite3.Connection, cellar_id: int, path: str) -> Response:
    return set_cookie(conn, cellar_id, RedirectResponse(path, status_code=303))


def set_cookie(conn: sqlite3.Connection, cellar_id: int, response: Response) -> Response:
    response.set_cookie(
        "acces",
        cookie_value(conn, cellar_id),
        max_age=365 * 86400,
        httponly=True,
        samesite="lax",
        secure=config.SECURE,
    )
    return response


@router.post("/nouvelle-cave")
def new_cellar(request: Request, conn=Depends(db.get_db)):
    """Crée une cave vide et l'ouvre ; son nom se change dans Profil."""
    ip = "creation " + (request.client.host if request.client else "?")  # compteur séparé des codes ratés
    with db.transaction(conn):
        conn.execute("DELETE FROM attempt WHERE at <= datetime('now', ?)", (f"-{BLOCK_MINUTES} minutes",))
        recent = conn.execute("SELECT count(*) FROM attempt WHERE ip = ?", (ip,)).fetchone()[0]
        total, last = conn.execute("SELECT count(*), max(id) FROM cellar").fetchone()
        error = ""
        if total >= MAX_CELLARS:
            error = "Plus de place pour une nouvelle cave. La personne qui a donné l'adresse peut en libérer une."
        elif recent >= MAX_ATTEMPTS:
            error = f"{MAX_ATTEMPTS} caves créées à l'instant. Réessayer dans {BLOCK_MINUTES} min."
        if not error:
            conn.execute("INSERT INTO attempt(ip) VALUES (?)", (ip,))
            cellar_id = create_cellar(conn, f"Cave {(last or 0) + 1}")
            nommer(conn, cellar_id, "Ma cave")
    if error:
        return render(request, "code.html", status_code=429, next="/", error=error)
    return _open(conn, cellar_id, "/")


@router.post("/verrouiller")
def lock():
    response = RedirectResponse("/code", status_code=303)
    response.delete_cookie("acces")
    return response
