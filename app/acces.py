"""Verrou : un code de 6 caractères par cave. Le code ouvre une cave et une seule ; il n'y a pas de compte."""

import hmac
import secrets
import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response

from app import config, db, garde, visite
from app.web import is_htmx, render

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O ni 1/I
MAX_ATTEMPTS = 5
BLOCK_MINUTES = 15
MAX_NOM = 40
MAX_VISITES = 20  # caves de visite gardées à la fois ; au-delà, la plus ancienne s'efface
MAX_CELLARS = 50  # raccourci : création ouverte à tous, plafonnée ; à revoir si le public s'élargit
OPEN_PATHS = {"/code", "/nouvelle-cave", "/healthz", "/healthz/lb", "/robots.txt", "/manifest.webmanifest", "/sw.js"}
OPEN_PATHS |= {"/visite", "/visite/quitter"}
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


def cellar_from_cookie(conn: sqlite3.Connection, value: str, visite: bool = False) -> int | None:
    """La cave ouverte par ce cookie ; None s'il est absent, falsifié, ou si le code a changé."""
    raw_id, _, signature = value.partition(".")
    if not (raw_id.isascii() and raw_id.isdigit() and len(raw_id) < 10):
        return None
    cellar = conn.execute("SELECT id, code FROM cellar WHERE id = ? AND visite = ?", (int(raw_id), visite)).fetchone()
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
        sienne = cellar_from_cookie(conn, request.cookies.get("acces", ""))
        # /api/ : ce que le téléphone garde et renvoie concerne sa vraie cave, jamais celle qu'il visite.
        visitee = None if path.startswith("/api/") else _visitee(conn, request)
    finally:
        conn.close()
    cellar_id = visitee or sienne
    if cellar_id is None:
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Code d'accès requis"}, status_code=401)
        if is_htmx(request):
            return Response(headers={"HX-Redirect": "/code"})
        return RedirectResponse(f"/code?next={quote(path)}", status_code=303)
    request.state.cellar_id, request.state.visite, request.state.a_sa_cave = cellar_id, bool(visitee), bool(sienne)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"  # rien à relire avec « Précédent » une fois verrouillé
    return response


def current_cellar(request: Request) -> int:
    """Dépendance : cave=Depends(current_cellar). Seule source du cellar_id, jamais un paramètre d'URL."""
    return request.state.cellar_id


def sa_cave(request: Request) -> int:
    """current_cellar, pour ce qui n'a pas de sens dans une cave de visite : son code, son nom, un import."""
    if request.state.visite:
        raise HTTPException(409, "Impossible pendant la visite.")
    return request.state.cellar_id


def _visitee(conn: sqlite3.Connection, request: Request) -> int | None:
    return cellar_from_cookie(conn, request.cookies.get("visite", ""), visite=True)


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
    response = set_cookie(conn, cellar_id, RedirectResponse(path, status_code=303))
    response.delete_cookie("visite")
    return response


def set_cookie(conn: sqlite3.Connection, cellar_id: int, response: Response, nom="acces", jours=365) -> Response:
    response.set_cookie(
        nom,
        cookie_value(conn, cellar_id),
        max_age=jours * 86400,
        httponly=True,
        samesite="lax",
        secure=config.SECURE,
    )
    return response


def _trop_de_creations(conn: sqlite3.Connection, request: Request, quoi: str) -> bool:
    """Compte une création de plus, à part des codes ratés ; vrai au-delà de MAX_ATTEMPTS en BLOCK_MINUTES."""
    cle = f"{quoi} {request.client.host if request.client else '?'}"
    conn.execute("DELETE FROM attempt WHERE at <= datetime('now', ?)", (f"-{BLOCK_MINUTES} minutes",))
    if conn.execute("SELECT count(*) FROM attempt WHERE ip = ?", (cle,)).fetchone()[0] >= MAX_ATTEMPTS:
        return True
    conn.execute("INSERT INTO attempt(ip) VALUES (?)", (cle,))
    return False


@router.get("/nouvelle-cave")
def new_cellar_page(request: Request):
    return render(request, "nouvelle_cave.html", nom="Ma cave", max_nom=MAX_NOM)


@router.post("/nouvelle-cave")
def new_cellar(request: Request, nom: str = Form(""), conn=Depends(db.get_db)):
    """Crée une cave vide et l'ouvre ; l'écran d'accueil affiche son code."""
    error, status = "", 429
    try:
        with db.transaction(conn):
            last = conn.execute("SELECT max(id) FROM cellar").fetchone()[0] or 0
            if conn.execute("SELECT count(*) FROM cellar WHERE NOT visite").fetchone()[0] >= MAX_CELLARS:
                error = "Plus de place pour une nouvelle cave. La personne qui a donné l'adresse peut en libérer une."
            elif _trop_de_creations(conn, request, "creation"):
                error = f"{MAX_ATTEMPTS} caves créées à l'instant. Réessayer dans {BLOCK_MINUTES} min."
            else:
                cellar_id = create_cellar(conn, f"Cave {last + 1}")
                nommer(conn, cellar_id, nom)
    except ValueError as e:  # la transaction défait la cave sans nom, et ne la compte pas
        error, status = str(e), 400
    if error:
        return render(request, "nouvelle_cave.html", status_code=status, nom=nom, max_nom=MAX_NOM, error=error)
    return _open(conn, cellar_id, "/")


@router.post("/visite")
def visit(request: Request, next: str = Form("/"), guide: bool = Form(False), conn=Depends(db.get_db)):
    """Ouvre une cave garnie, propre à ce visiteur : il peut tout y toucher. La sienne reste ouverte derrière.

    guide : commence la prise en main (guide.js) ; sinon la visite s'ouvre sur la page next.
    """
    cellar_id = _visitee(conn, request)
    if not cellar_id:
        with db.transaction(conn):
            if _trop_de_creations(conn, request, "visite"):
                error = f"{MAX_ATTEMPTS} visites à l'instant. Réessayer dans {BLOCK_MINUTES} min."
                return render(request, "code.html", status_code=429, next="/", error=error)
            conn.execute(
                "DELETE FROM cellar WHERE visite AND (created_at <= datetime('now', '-1 day') OR id NOT IN"
                " (SELECT id FROM cellar WHERE visite ORDER BY id DESC LIMIT ?))",
                (MAX_VISITES - 1,),
            )
            # En minuscules : un code saisi passe en majuscules, aucun ne peut donc ouvrir une visite.
            cle = "visite-" + secrets.token_hex(16)
            sql = "INSERT INTO cellar(name, code, titre, visite) VALUES (?, ?, 'La cave garnie', 1)"
            cellar_id = conn.execute(sql, (cle, cle)).lastrowid
            visite.remplir(conn, cellar_id, garde.today())
    response = RedirectResponse("/" if guide else _safe_next(next), status_code=303)
    if guide:
        response.set_cookie("guide", "0", max_age=365 * 86400, samesite="lax", secure=config.SECURE)  # lu par guide.js
    elif request.cookies.get("guide") != "fait":
        response.delete_cookie("guide")
    return set_cookie(conn, cellar_id, response, nom="visite", jours=1)


@router.post("/visite/quitter")
def leave():
    """Retour à sa cave si elle est ouverte sur cet appareil, sinon à la porte."""
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("visite")
    return response


@router.post("/verrouiller")
def lock():
    response = RedirectResponse("/code", status_code=303)
    response.delete_cookie("acces")
    return response
