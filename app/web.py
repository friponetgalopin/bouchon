"""Gabarits Jinja, assets versionnés, filtres d'affichage."""

import hashlib
from datetime import date, datetime
from functools import cache
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import config, garde

APP = Path(__file__).resolve().parent
STATIC = APP / "static"
templates = Jinja2Templates(directory=APP / "templates")

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MOIS_ENTIERS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


@cache
def _version(path: str) -> str:
    return hashlib.md5((STATIC / path).read_bytes()).hexdigest()[:10]


def static(path: str) -> str:
    """URL d'un fichier statique avec empreinte : servi avec Cache-Control immutable (1 an)."""
    return f"/static/{path}?v={_version(path)}"


@cache
def version_interface() -> str:
    """Empreinte des styles et des scripts : une page ouverte avant une mise en ligne en a une autre."""
    fichiers = sorted(p for p in STATIC.rglob("*") if p.suffix in (".css", ".js"))
    return hashlib.md5(b"".join(p.read_bytes() for p in fichiers)).hexdigest()[:10]


def date_fr(value: date | datetime | str) -> str:
    """« Aujourd'hui », « Hier », « Demain », sinon « Lundi 24 nov. »."""
    d = date.fromisoformat(value[:10]) if isinstance(value, str) else value
    d = d.date() if isinstance(d, datetime) else d
    delta = (d - datetime.now(config.TZ).date()).days
    if delta in (-1, 0, 1):
        return {-1: "Hier", 0: "Aujourd'hui", 1: "Demain"}[delta]
    return f"{JOURS[d.weekday()].capitalize()} {d.day} {MOIS[d.month - 1]}"


templates.env.globals.update(static=static, config=config, version_interface=version_interface)
templates.env.filters["date_fr"] = date_fr
templates.env.filters["euros"] = garde.euros
templates.env.filters["mois_annee"] = lambda iso: f"{MOIS_ENTIERS[int(iso[5:7]) - 1]} {iso[:4]}"
templates.env.filters["jjmmaaaa"] = lambda iso: f"{iso[8:]}/{iso[5:7]}/{iso[:4]}"


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def perimee(request: Request) -> bool:
    """Un morceau de page demandé par une page d'avant la mise en ligne : il se mélangerait à l'ancien habillage.

    Les lectures seulement : un envoi doit aboutir. Pas les suggestions de vin : recharger viderait la saisie en cours.
    """
    lecture = is_htmx(request) and request.method == "GET" and request.url.path != "/partials/connus"
    return lecture and request.headers.get("X-Interface") != version_interface()


def render(request: Request, name: str, status_code: int = 200, **ctx):
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
