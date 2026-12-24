"""Ce que l'appellation dit d'un vin : région, cépages, goût, accords, garde estimée. Lu dans quatre fichiers du dépôt.

Rien n'est écrit en base : corriger appellations.txt, appellations_ajouts.txt, profils.csv ou sources.csv corrige
toutes les caves. sources.csv garde ce qu'une source publiée dit d'une appellation ; absente, elle n'est pas vérifiée.
Colonne etat : « recoupée », deux sources d'accord ; « divergente », l'appli suit garde_retenue ; vide, une source.
"""

import csv
import re
from dataclasses import dataclass, field
from functools import cache, lru_cache
from pathlib import Path

from app.garde import normaliser

ICI = Path(__file__).resolve().parent
TYPES = ("rouge", "blanc", "rosé", "bulles", "doux")
SYNONYMES = {
    "rose": "rosé",
    "effervescent": "bulles",
    "petillant": "bulles",
    "mousseux": "bulles",
    "moelleux": "doux",
    "liquoreux": "doux",
}
SIGLES = re.compile(r"\b(aoc|aop|igp|igt|doc|docg|do|doca|vdp|appellation|controlee|protegee)\b")


@dataclass(frozen=True)
class Appellation:
    nom: str
    region: str
    profils: dict[str, dict] = field(hash=False)  # par type de vin, le plus courant en premier


def lire_type(texte: str) -> str | None:
    """« Rosé », « effervescent », « moelleux »… → un des TYPES, sinon None."""
    mot = normaliser(texte)
    mot = SYNONYMES.get(mot, mot)
    return mot if mot in TYPES else None


def _cle(nom: str) -> str:
    texte = re.sub(r"[-–—'’.,]", " ", normaliser(nom))
    texte = re.sub(r"\b1\s?er\b", "premier", texte)
    texte = re.sub(r"\bst\b", "saint", re.sub(r"\bste\b", "sainte", texte))
    return " ".join(SIGLES.sub(" ", texte).split())


@cache
def profils() -> dict[str, dict]:
    with (ICI / "profils.csv").open(encoding="utf-8") as f:
        return {p["cle"]: p for p in csv.DictReader(f, delimiter=";")}


@cache
def sources() -> dict[tuple[str, str], dict]:
    """(appellation, type de vin) → la ligne de sources.csv."""
    with (ICI / "sources.csv").open(encoding="utf-8") as f:
        return {(s["appellation"], s["type"]): s for s in csv.DictReader(f, delimiter=";")}


def _garde(profil: dict, lue: str) -> dict:
    """La garde du profil, ramenée à celle de la source : « 5-15 », « 10 », « 20+ » (et plus), vide si elle se tait.

    La source dit jusqu'à quand garder, pas quand ouvrir : le début ne bouge que s'il dépasse le bas de sa fourchette.
    """
    if not (m := re.fullmatch(r"(?:(\d+)-)?(\d+)(\+?)", lue)):
        return {}
    debut, fin = int(profil["debut"]), int(m[2])
    if m[3]:
        fin = max(fin, int(profil["fin"]))
    return {"debut": str(min(debut, int(m[1] or debut), fin - 1)), "fin": str(fin)}


@cache
def _index() -> dict[str, Appellation]:
    index, region = {}, ""
    textes = [(ICI / nom).read_text(encoding="utf-8") for nom in ("appellations.txt", "appellations_ajouts.txt")]
    for brute in "\n".join(textes).splitlines():
        ligne = brute.strip()
        if ligne.startswith("=="):
            region = ligne[2:].strip()
        elif ligne and not ligne.startswith("#"):
            noms, *choix = (morceau.strip() for morceau in ligne.split("|"))
            noms = [n.strip() for n in noms.split(",")]
            par_type = {}
            for c in choix:
                cle, _, cepages = c.partition(":")
                profil = profils()[cle.strip()]
                s = sources().get((noms[0], profil["type"]), {"garde": "", "garde_retenue": ""})
                lue = s["garde_retenue"] or s["garde"]
                par_type[profil["type"]] = (
                    profil | {"cepages": cepages.strip() or profil["cepages"]} | _garde(profil, lue)
                )
            for nom in noms:
                index[_cle(nom)] = Appellation(noms[0], region, par_type)
    return index


def toutes() -> list[Appellation]:
    """Dans l'ordre du fichier."""
    return list(dict.fromkeys(_index().values()))


def noms() -> list[str]:
    return sorted((a.nom for a in toutes()), key=normaliser)


@lru_cache(maxsize=2000)
def trouver(texte: str) -> Appellation | None:
    """Le nom exact, sinon le plus long nom connu qui commence le texte (« Volnay 1er Cru Santenots » → Volnay)."""
    mots = _cle(texte).split()
    for n in range(len(mots), 0, -1):
        if a := _index().get(" ".join(mots[:n])):
            return a
    return None


def completer(w: dict) -> dict:
    """Ce que l'appellation ajoute à un vin. Ce que l'utilisateur a saisi passe toujours avant."""
    a = trouver(w["appellation"] or "")
    dit = next((t for mot in re.findall(r"\w+", w["cuvee"] or "") if (t := lire_type(mot))), "")
    type_ = w["couleur"] or dit
    if a and not type_ and len(a.profils) == 1:
        type_ = next(iter(a.profils))
    profil = a.profils.get(type_) if a else None
    ajout = {
        "couleur": type_,
        "region": w["region"] or (a.region if a else ""),
        "connue": a.nom if a else "",
        "types": list(a.profils) if a and not type_ else [],
        "profil": profil,
        "estimee": False,
    }
    if profil and w["millesime"] and w["garde_debut"] is None and w["garde_fin"] is None:
        ajout["garde_debut"] = w["millesime"] + int(profil["debut"])
        ajout["garde_fin"] = w["millesime"] + int(profil["fin"])
        ajout["estimee"] = True
    return ajout
