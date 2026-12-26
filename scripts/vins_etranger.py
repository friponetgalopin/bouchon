"""Vins et domaines d'autres pays : uv run python scripts/vins_etranger.py xwines_etranger <fichier>

Mêmes règles que vins_connus.py, qui écrit les fichiers. Sources et ordre : app/connus/SOURCES.md.
"""

import csv
import json
import re
import sys
from pathlib import Path

from vins_connus import SOURCES, TYPES, ecrire, nettoyer, plier

from app import appellations, connus

# Les groupes sont ceux d'appellations.txt ; un pays rangé dans « Reste du monde » garde son nom.
GERMANIQUES = "Allemagne, Autriche et Suisse"
PAYS = {
    "Italy": "Italie", "Spain": "Espagne", "Portugal": "Portugal", "Hungary": "Hongrie",
    "Germany": GERMANIQUES, "Austria": GERMANIQUES, "Switzerland": GERMANIQUES,
    "United States": "États-Unis", "Australia": "Australie", "Chile": "Chili", "Argentina": "Argentine",
    "South Africa": "Afrique du Sud", "Brazil": "Brésil", "New Zealand": "Nouvelle-Zélande", "Canada": "Canada",
    "Greece": "Grèce", "Romania": "Roumanie", "Uruguay": "Uruguay", "Mexico": "Mexique", "Israel": "Israël",
    "Georgia": "Géorgie", "Czech Republic": "Tchéquie", "Bulgaria": "Bulgarie", "Russia": "Russie",
    "Croatia": "Croatie", "Moldova": "Moldavie", "Slovenia": "Slovénie", "Ukraine": "Ukraine",
    "United Kingdom": "Royaume-Uni", "Lebanon": "Liban", "Malta": "Malte", "Turkey": "Turquie", "Japan": "Japon",
    "Slovakia": "Slovaquie", "Luxembourg": "Luxembourg", "Belgium": "Belgique", "North Macedonia": "Macédoine du Nord",
    "Serbia": "Serbie", "Peru": "Pérou", "Poland": "Pologne", "India": "Inde", "Morocco": "Maroc",
    "Montenegro": "Monténégro", "Netherlands": "Pays-Bas", "Cyprus": "Chypre", "Armenia": "Arménie",
    "Bolivia": "Bolivie", "China": "Chine", "Denmark": "Danemark", "Azerbaijan": "Azerbaïdjan",
    "Belarus": "Biélorussie", "Tunisia": "Tunisie", "San Marino": "Saint-Marin", "Myanmar": "Birmanie",
    "Sweden": "Suède", "Syria": "Syrie", "Liechtenstein": "Liechtenstein", "Thailand": "Thaïlande",
    "Albania": "Albanie", "Jordan": "Jordanie", "Colombia": "Colombie",
}  # fmt: skip
GROUPES = {"Italie", "Espagne", "Portugal", "Hongrie", GERMANIQUES}
# Des régions entières : si le nom du vin cite une appellation, c'est elle qui compte.
LARGES = {
    "toscana", "veneto", "piemonte", "puglia", "sicilia", "terre siciliane", "abruzzo", "campania", "umbria", "marche",
    "lombardia", "emilia romagna", "trentino alto adige", "friuli venezia giulia", "lazio", "sardegna", "calabria",
    "basilicata", "liguria", "molise", "salento", "galicia", "andalucia", "aragon", "castilla y leon", "castilla",
    "madrid", "murcia", "catalunya", "alentejano", "lisboa", "tejo", "minho", "beiras", "ribatejo", "duriense",
}  # fmt: skip
VAGUES = {
    "",
    "german wine",
    "vinho de portugal",
    "vino de espana",
    "vino d italia",
    "american",
    "osterreichischer wein",
}


def citer(nom: str, regions: set[str]) -> tuple[appellations.Appellation, int, int] | None:
    """La plus longue appellation de ces régions citée dans le nom, et sa place."""
    mots = list(re.finditer(r"\w+", plier(nom)))
    for n in range(min(7, len(mots)), 0, -1):
        for i in range(len(mots) - n + 1):
            a = appellations._index().get(" ".join(m[0] for m in mots[i : i + n]))
            if a and a.region in regions:
                return a, mots[i].start(), mots[i + n - 1].end()
    return None


def lire_nom(nom: str, lieu: str, domaine: str, pays: str) -> tuple[str, str]:
    """« Riserva Chianti Classico », « Toscana », Italie → (Riserva, Chianti Classico). Un lieu inconnu reste écrit."""
    regions = {pays} if pays in GROUPES else {pays, "Reste du monde"}
    du_lieu = appellations._index().get(appellations._cle(lieu))
    du_lieu = du_lieu if du_lieu and du_lieu.region in regions else None
    masque = nom.replace(domaine, "_" * len(domaine)) if len(domaine) > 3 else nom
    cite = citer(masque, regions)
    appellation = du_lieu.nom if du_lieu else "" if connus.cle(lieu) in VAGUES or not lieu.strip(" ?") else lieu
    if cite and (not appellation or (connus.cle(lieu) in LARGES and connus.cle(cite[0].nom) not in LARGES)):
        appellation = cite[0].nom
    cuvee = nom
    if cite and cite[0].nom == appellation:
        avant, apres = nom[: cite[1]], nom[cite[2] :]
        # « Terre di Chianti », « Barolo's » : le lieu fait partie du nom
        if not re.search(r"\b(di|de|del|della|delle|dei|do|da|d|von|vom|of|the|la|el|il) *$", plier(avant)):
            cuvee = f"{avant} {apres}"
    return nettoyer(cuvee, domaine), appellation


def xwines_etranger(chemin: str) -> list[tuple]:
    vins = []
    with open(chemin, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["Country"] != "France":
                domaine, pays = " ".join(r["WineryName"].split()), PAYS[r["Country"]]
                nom, lieu = (" ".join(r[c].split()) for c in ("WineName", "RegionName"))
                vins.append((domaine, *lire_nom(nom, lieu, domaine, pays), pays, TYPES.get(r["Type"], "doux")))
    return vins


VINS_ESPAGNE = {"tinto": "rouge", "blanco": "blanc", "rosado": "rosé", "espumoso": "bulles", "dulce": "doux"}


def bodegas(chemin: str) -> list[tuple]:
    """Dossier data/ de bodegas-espana : ses vins, puis les bodegas dont il n'a pas les vins."""
    dossier = Path(chemin)
    zones = {z["id"]: z for z in json.loads((dossier / "zonas.json").read_text(encoding="utf-8"))}
    noms = {
        b["id"]: b["nombre"]
        for f in sorted((dossier / "bodegas").glob("*.json"))
        for b in json.loads(f.read_text(encoding="utf-8"))
    }
    vins = []
    for f in sorted((dossier / "vinos").glob("*.json")):
        for v in json.loads(f.read_text(encoding="utf-8")):
            zone = zones.get(v["zona"] or "", {})
            zone = zones.get(zone.get("zona_padre") or "", zone)
            if v["bodega"] in noms:
                lieu = zone.get("nombre", "").split(" / ")[0]
                a = appellations._index().get(appellations._cle(lieu))
                lieu = a.nom if a and a.region == "Espagne" else lieu
                domaine = noms[v["bodega"]]
                couleur = VINS_ESPAGNE.get(v["tipo"], "")
                vins.append((domaine, nettoyer(v["nombre"], domaine), lieu, "Espagne", couleur))
    return vins + [(nom, "", "", "Espagne", "") for nom in noms.values()]


VIN_AMERICAIN = re.compile(r"\b(winery|wineries|vineyards?|cellars?|wines?|chateau|domaine|vintners|winegrowers)\b")
PAS_DU_VIN = re.compile(r"\b(mead\w*|cider\w*|brew\w*|beer|distill\w*|spirits|sake|fruit|import\w*|storage|custom)\b")


def ttb(chemin: str) -> list[tuple]:
    """Producteurs américains autorisés : l'enseigne seulement, le titulaire du permis peut être une personne."""
    vins = []
    with open(chemin, encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            nom = re.sub(r"[, ]+(l\.?l\.?c|inc|corp|ltd|l\.?p|co)\b\.?", "", r["Operating_Name"] or "", flags=re.I)
            nom = " ".join(nom.split()).strip(" ,.-")
            plie = plier(nom)
            if VIN_AMERICAIN.search(plie) and not PAS_DU_VIN.search(plie) and 2 <= len(nom.split()) <= 7:
                if nom in (nom.upper(), nom.lower()):
                    nom = re.sub(r"[^\W\d_]+(['’]s\b)?", lambda m: m[0].capitalize(), nom.lower())
                vins.append((nom, "", "", "États-Unis", ""))
    return vins


SOURCES |= {"xwines_etranger": xwines_etranger, "bodegas": bodegas, "ttb": ttb}

if __name__ == "__main__":
    source, chemin = sys.argv[1:]
    ecrire(source, SOURCES[source](chemin))
