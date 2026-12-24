"""Retrouver les vins de la cave d'après leur nom dans un fichier importé. N'écrit rien en base."""

import re
from collections import Counter

from app import garde


def decouper_vin(vin: str) -> list[tuple[str, str]]:
    """Lectures possibles de « Domaine – Cuvée ». Le nom entier d'abord : un domaine peut contenir un tiret."""
    lectures = [(vin, "")]
    for m in re.finditer(r"\s+[–—-]\s+|–|—", vin):
        lectures.append((vin[: m.start()], vin[m.end() :]))
    return lectures


def rapprocher(lignes: list[dict], cave: list[dict]) -> tuple[list[int | None], list[tuple[int, str, str]]]:
    """Pour chaque mouvement, la position de son vin dans `cave`, ou None avec le motif."""
    index: dict[tuple, list[int]] = {}
    for i, w in enumerate(cave):
        index.setdefault(garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"]), []).append(i)
    liens, sans_lien = [], []
    for n, ligne in enumerate(lignes):
        cles = {garde.cle_vin(d, c, ligne["millesime"]) for d, c in decouper_vin(ligne["vin"])}
        trouves = {i for cle in cles for i in index.get(cle, [])}
        liens.append(trouves.pop() if len(trouves) == 1 else None)
        if liens[-1] is None:
            nom = f"{ligne['vin']} {ligne['millesime'] or ''}".strip()
            sans_lien.append((ligne.get("numero", n), nom, "ambigu" if trouves else "introuvable"))
    return liens, sans_lien


def bouteilles_sans_vin(lignes: list[dict], cave: list[dict]) -> list[tuple[int, str, str]]:
    """Les bouteilles rangées dans le fichier que la cave n'a pas, ou plus en assez grand nombre."""
    stock, sans_vin = Counter(), []
    for w in cave:
        stock[garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"])] += w["quantite"]
    for ligne in (x for x in lignes if x["place"]):
        cle = garde.cle_vin(ligne["domaine"], ligne["cuvee"], ligne["millesime"])
        if not stock[cle]:
            nom = " ".join(str(v) for v in (ligne["domaine"], ligne["cuvee"], ligne["millesime"]) if v)
            sans_vin.append((ligne["numero"], nom, "pas ou plus assez de bouteilles en cave"))
        else:
            stock[cle] -= 1
    return sans_vin
