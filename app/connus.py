"""Les vins connus : domaine, cuvée, appellation et type, lus dans app/connus/, un fichier par source.

Sert à remplir la saisie, rien n'est écrit en base. Sources, licences et façon de les refaire : app/connus/SOURCES.md.
"""

import csv
import re
from array import array
from bisect import bisect_right
from functools import cache
from heapq import nsmallest
from pathlib import Path

from app.garde import normaliser

DOSSIER = Path(__file__).resolve().parent / "connus"
CHAMPS = ("domaine", "cuvee", "appellation", "region", "couleur")
TITRES = re.compile(
    r"^((chateau|domaines?|mas|clos|cave|caves|maison|vignobles?|vignerons|cellier|les|le|la|l|de|du|des|d|"
    r"bodegas?|cantinas?|cantine|tenuta|azienda agricola|fattoria|podere|castello|quinta|weingut|the) )+"
)


def cle(texte: str) -> str:
    """« Château d'Agassac » et « chateau d agassac » → la même clé."""
    return " ".join(re.sub(r"[^\w]+", " ", normaliser(texte)).split())


def _ligne(vin: tuple, plier=cle) -> str:
    """Ce qu'on cherche : nom sans « Château », cuvée, puis le reste, séparés par des tabulations."""
    domaine, cuvee, *reste = (plier(c) for c in vin)
    return f"{TITRES.sub('', domaine)}\t{cuvee}\t{domaine} {' '.join(reste)}"


@cache
def tous() -> tuple[str, array, list[str]]:
    """(toutes les lignes cherchées en un seul texte, début de chacune, vins « domaine;cuvée;… » dans le même ordre).

    Un seul texte plutôt que cent mille objets : moitié moins de mémoire, et la recherche va droit aux réponses.
    Un vin présent dans deux sources n'y est qu'une fois.
    """
    plier = cache(cle)  # un domaine et une appellation reviennent souvent
    lignes, vins, vus = [], [], set()
    for fichier in sorted(DOSSIER.glob("*.csv")):
        with fichier.open(encoding="utf-8", newline="") as f:
            for vin in csv.reader(f, delimiter=";"):
                empreinte = hash(_identite(vin, plier))
                if empreinte not in vus and vin != list(CHAMPS):
                    vus.add(empreinte)
                    lignes.append(_ligne(vin, plier))
                    vins.append("\t".join(vin))
    debuts, place = array("L"), 0
    for ligne in lignes:
        debuts.append(place)
        place += len(ligne) + 1
    return "\n".join(lignes) + "\n", debuts, vins


def _identite(vin: tuple, plier=cle) -> tuple:
    """Deux vins qui ne diffèrent que par la région écrite sont le même."""
    domaine, cuvee, appellation, _, couleur = vin
    return plier(domaine), plier(cuvee), plier(appellation), couleur


def _trouver(mots: list[str]) -> list[tuple[str, int]]:
    """(ligne, numéro du vin) de ceux qui contiennent tous les mots."""
    texte, debuts, _ = tous()
    rare = max(mots, key=len)
    trouves, place = [], texte.find(rare)
    while place >= 0:
        i = bisect_right(debuts, place) - 1
        fin = texte.index("\n", place)
        ligne = texte[debuts[i] : fin]
        if all(m in ligne for m in mots):
            trouves.append((ligne, i))
        place = texte.find(rare, fin)
    return trouves


def chercher(q: str, cave: list[dict] = (), n: int = 8) -> tuple[list[dict], int]:
    """Les n vins les plus proches, ceux de la cave d'abord, et combien d'autres répondent aussi."""
    demande = re.sub(r"\b(19|20)\d\d\b", " ", cle(q))
    mots = demande.split()
    if len("".join(mots)) < 3:
        return [], 0
    nom = TITRES.sub("", " ".join(mots) + " ").strip() or " ".join(mots)

    def rang(trouve: tuple) -> tuple:
        domaine, cuvee, _ = trouve[0].split("\t")
        proche = 0 if domaine == nom else 1 if domaine.startswith(nom) else 2 if nom in domaine else 3
        return proche, domaine, cuvee

    siens = {}
    for w in cave:
        vin = tuple(w[c] or "" for c in CHAMPS)
        ligne = _ligne(vin)
        if all(m in ligne for m in mots):
            siens.setdefault(_identite(vin), (ligne, vin))
    miens = {ligne.rsplit("\t", 1)[0] for ligne, _ in siens.values()}
    vins = tous()[2]
    autres = [
        (ligne, i)
        for ligne, i in _trouver(mots)
        if ligne.rsplit("\t", 1)[0] not in miens or _identite(vins[i].split("\t")) not in siens
    ]
    choisis = [vin for _, vin in sorted(siens.values(), key=rang)]
    choisis += [vins[i].split("\t") for _, i in nsmallest(n, autres, key=rang)]
    return [dict(zip(CHAMPS, v, strict=True)) for v in choisis[:n]], max(0, len(siens) + len(autres) - n)
