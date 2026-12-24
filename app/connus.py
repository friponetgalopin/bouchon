"""Les vins connus : domaine, cuvée, appellation et type, lus dans app/connus/, un fichier par source.

Sert à remplir la saisie, rien n'est écrit en base. Sources, licences et façon de les refaire : app/connus/SOURCES.md.
"""

import csv
import re
from functools import cache
from pathlib import Path

from app.garde import normaliser

DOSSIER = Path(__file__).resolve().parent / "connus"
CHAMPS = ("domaine", "cuvee", "appellation", "region", "couleur")
TITRES = re.compile(
    r"^((chateau|domaines?|mas|clos|cave|caves|maison|vignobles?|vignerons|cellier|les|le|la|l|de|du|des|d) )+"
)


def cle(texte: str) -> str:
    """« Château d'Agassac » et « chateau d agassac » → la même clé."""
    return " ".join(re.sub(r"[^\w]+", " ", normaliser(texte)).split())


def _indexer(vin: dict) -> tuple[str, str, str, dict]:
    """(nom sans « Château », cuvée, texte cherché, vin)"""
    return TITRES.sub("", cle(vin["domaine"])), cle(vin["cuvee"]), cle(" ".join(vin[c] for c in CHAMPS)), vin


@cache
def tous() -> list[tuple[str, str, str, dict]]:
    """Un vin présent dans deux sources n'y est qu'une fois."""
    vus = {}
    for fichier in sorted(DOSSIER.glob("*.csv")):
        with fichier.open(encoding="utf-8", newline="") as f:
            for vin in csv.DictReader(f, delimiter=";"):
                vus.setdefault(tuple(cle(vin[c]) for c in CHAMPS if c != "region"), vin)
    return [_indexer(v) for v in vus.values()]


def chercher(q: str, cave: list[dict] = (), n: int = 8) -> tuple[list[dict], int]:
    """Les n vins les plus proches, ceux de la cave d'abord, et combien d'autres répondent aussi."""
    demande = re.sub(r"\b(19|20)\d\d\b", " ", cle(q))
    mots = demande.split()
    if len("".join(mots)) < 3:
        return [], 0
    nom = TITRES.sub("", " ".join(mots) + " ").strip() or " ".join(mots)
    siens = {}
    for w in cave:
        vin = {c: w[c] or "" for c in CHAMPS}
        siens.setdefault(tuple(vin.values()), _indexer(vin))

    def rang(entree: tuple[str, str, str, dict]) -> tuple:
        domaine, cuvee, *_ = entree
        proche = 0 if domaine == nom else 1 if domaine.startswith(nom) else 2 if nom in domaine else 3
        return proche, domaine, cuvee

    trouves = []
    for source in (siens.values(), tous()):
        trouves += sorted((e for e in source if all(m in e[2] for m in mots)), key=rang)
    uniques = list({tuple(cle(v[c]) for c in CHAMPS if c != "region"): v for *_, v in reversed(trouves)}.values())
    return uniques[::-1][:n], max(0, len(uniques) - n)
