"""Refait un fichier de app/connus/ à partir de sa source : uv run python scripts/vins_connus.py xwines <fichier.csv>

Ne garde que la France. Ne complète rien : ce que la source ne dit pas reste vide.
"""

import csv
import re
import sys
import unicodedata

from app import appellations, connus

TYPES = {"Red": "rouge", "White": "blanc", "Rosé": "rosé", "Sparkling": "bulles", "Dessert": "doux"}
# Des régions, pas des appellations : la source y range des vins dont elle ne connaît que la provenance.
REGIONS = {
    "Bordeaux": "Bordeaux",
    "Libournais": "Bordeaux",
    "Languedoc": "Languedoc",
    "Languedoc-Roussillon": "",
    "Rhone Valley": "Vallée du Rhône",
    "Southern Rhône": "Vallée du Rhône",
    "Northern Rhône": "Vallée du Rhône",
    "Loire Valley": "Loire",
    "Upper Loire": "Loire",
    "Middle Loire": "Loire",
    "Pays Nantais": "Loire",
    "Provence": "Provence",
    "South West France": "Sud-Ouest",
    "Beaujolais": "Beaujolais",
    "Bourgogne": "Bourgogne",
    "Côte de Beaune": "Bourgogne",
    "Côte de Nuits": "Bourgogne",
    "Côte Chalonnaise": "Bourgogne",
    "Mâconnais": "Bourgogne",
    "Jura": "Jura",
    "Savoie": "Savoie et Bugey",
    "Corsica": "Corse",
}
BANALS = {"", "cuvee", "vin", "grand vin", "grand vin de", "vin de", "le vin", "aoc", "aop", "igp", "dry", "sec"}


def plier(texte: str) -> str:
    """Sans accents ni ponctuation, à longueur égale : une position trouvée ici vaut dans le texte d'origine."""
    lettres = (unicodedata.normalize("NFKD", c)[0].lower() for c in texte)
    return "".join(c if c.isalnum() else " " for c in lettres)


def _motifs() -> list[tuple[re.Pattern, str]]:
    motifs = {}
    for cle, a in appellations._index().items():
        if a.region in FRANCE:
            corps = " +".join({"saint": "(?:saint|st)", "premier": "(?:premier|1er)"}.get(m, m) for m in cle.split())
            motifs[cle] = (re.compile(rf"\b{corps}\b"), a.nom)
    return [motifs[c] for c in sorted(motifs, key=len, reverse=True)]


ETRANGER = {"Italie", "Espagne", "Portugal", "Allemagne, Autriche et Suisse", "Hongrie", "Reste du monde"}
FRANCE = {a.region for a in appellations.toutes()} - ETRANGER
MOTIFS = _motifs()


def lire_nom(nom: str, lieu: str, domaine: str) -> tuple[str, str, str]:
    """« Cuvée Grande Pièce Corbières », « Languedoc-Roussillon » → (Grande Pièce, Corbières, région si besoin)."""
    generique = lieu in REGIONS
    du_lieu = None if generique else appellations.trouver(lieu.replace("'", " "))
    plie = plier(nom).replace("melon de bourgogne", "melon de b        ")  # un cépage
    if len(domaine) > 3:  # dans « Pavillon Rouge du Château Margaux », Margaux est le château
        plie = plie.replace(plier(domaine), "_" * len(domaine))
    for motif, appellation in MOTIFS:
        if m := motif.search(plie):
            citee = appellations.trouver(appellation)
            break
    else:
        m = citee = None
    region = REGIONS.get(lieu, "") if generique else du_lieu.region if du_lieu else ""
    if citee and region and citee.region != region:
        m = citee = None  # « Château Beaune » à Bordeaux : le mot n'y désigne pas l'appellation
    # Le nom l'emporte sur une région, ou sur l'appellation voisine où la source a rangé la maison.
    larges = {"Bordeaux", "Bourgogne", "Languedoc", "Côtes du Rhône", "Alsace", "Champagne", "Beaujolais"}
    gagne = citee if citee and (not du_lieu or citee.nom not in larges) else du_lieu
    if du_lieu and citee and connus.cle(citee.nom) in connus.cle(du_lieu.nom):
        gagne = du_lieu
    if m and re.search(r"\b(de|du|des|d|en|au|aux|la|le|sur) *$", plie[: m.start()]):
        m = None  # « Croix de Margaux » : le lieu fait partie du nom
    cuvee = nom[: m.start()] + " " + nom[m.end() :] if m else nom
    return nettoyer(cuvee, domaine), gagne.nom if gagne else "", "" if gagne else region


def nettoyer(cuvee: str, domaine: str) -> str:
    cuvee = re.sub(r"\([^)]*\b(cru|class)[^)]*\)|\bgrand cru class\S*|\b(19|20)\d\d\b", " ", cuvee, flags=re.I)
    if plier(cuvee + " ").strip(" ").startswith(plier(domaine).strip()) and len(domaine) > 3:
        cuvee = cuvee.strip()[len(domaine.strip()) :]
    cuvee = " ".join(cuvee.split()).strip(" -–,;:.")
    cuvee = re.sub(r"(^|(?<!en) )(rouge|blanc|ros[ée])$", "", cuvee, flags=re.I).strip(" -–,;:.")
    for g, d in ("''", '""', "‘’", "“”"):
        if cuvee.startswith(g) and cuvee.endswith(d) and cuvee.count(g) + cuvee.count(d) in (2, 4):
            cuvee = cuvee[1:-1].strip()
    return "" if connus.cle(cuvee) in BANALS else cuvee


def xwines(chemin: str) -> list[dict]:
    vins = []
    with open(chemin, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["Country"] != "France":
                continue
            domaine = " ".join(r["WineryName"].split())
            cuvee, appellation, region = lire_nom(" ".join(r["WineName"].split()), r["RegionName"], domaine)
            vins.append((domaine, cuvee, appellation, region, TYPES.get(r["Type"], "doux")))
    return vins


def ecrire(source: str, vins: list[tuple]) -> None:
    uniques = {tuple(connus.cle(c) for c in v): v for v in vins if v[0]}
    lignes = [uniques[k] for k in sorted(uniques)]
    with (connus.DOSSIER / f"{source}.csv").open("w", encoding="utf-8", newline="") as f:
        sortie = csv.writer(f, delimiter=";", lineterminator="\n")
        sortie.writerow(connus.CHAMPS)
        sortie.writerows(lignes)
    print(f"{source} : {len(vins)} lignes lues, {len(lignes)} vins gardés, {len({k[0] for k in uniques})} domaines")


if __name__ == "__main__":
    source, chemin = sys.argv[1:]
    ecrire(source, {"xwines": xwines}[source](chemin))
