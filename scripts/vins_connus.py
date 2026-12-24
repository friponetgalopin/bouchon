"""Refait un fichier de app/connus/ à partir de sa source : uv run python scripts/vins_connus.py xwines <fichier>

Sources et ordre : app/connus/SOURCES.md.

Ne complète rien : ce que la source ne dit pas reste vide.
"""

import csv
import gzip
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
from collections import Counter
from functools import cache
from itertools import product
from pathlib import Path
from urllib.parse import urlencode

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


def xwines(chemin: str) -> list[tuple]:
    vins = []
    with open(chemin, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["Country"] != "France":
                continue
            domaine = " ".join(r["WineryName"].split())
            cuvee, appellation, region = lire_nom(" ".join(r["WineName"].split()), r["RegionName"], domaine)
            vins.append((domaine, cuvee, appellation, region, TYPES.get(r["Type"], "doux")))
    return vins


DOMAINE = re.compile(r"(ch[aâ]teau|domaine|mas|clos|abbaye|prieur[ée]|vignobles?) \w", re.I)
TROIS_REGIONS = ("Bordeaux", "Languedoc", "Roussillon")


def openfoodfacts(chemin: str) -> list[tuple]:
    """Les vins des trois régions dont le domaine et l'appellation sont écrits. Le nom de cuvée, trop mal tenu dans
    cette source, n'est gardé que s'il est court et propre."""
    ouvrir = gzip.open if chemin.endswith(".gz") else open
    csv.field_size_limit(10**8)
    vins = []
    with ouvrir(chemin, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            categories = r["categories_tags"] or ""
            if "wines" not in categories or "vinegar" in categories:
                continue
            nom = html.unescape(r["product_name"] or "").split(",")[0]
            marques = [m.strip() for m in html.unescape(r["brands"] or "").split(",")]
            plie = plier(f"{nom} | {r['generic_name'] or ''}")
            etiquettes = plier(" | ".join(c[3:] for c in categories.split(",") if c.startswith("fr:")))
            m = next((x for motif, _ in MOTIFS if (x := motif.search(plie))), None)
            m = m or next((x for motif, _ in MOTIFS if (x := motif.search(etiquettes))), None)
            a = appellations.trouver(m[0]) if m else None
            domaine = next((x for x in marques if DOMAINE.match(x)), "")
            if not domaine and DOMAINE.match(nom):
                fin = m.start() if m and m.string is plie and 0 < m.start() < len(nom) else len(nom)
                domaine = re.split(r" (?:19|20)\d\d| - | rouge| blanc| ros[ée]|\(", nom[:fin])[0]
            domaine = nommer(domaine)
            if (
                not a
                or a.region not in TROIS_REGIONS
                or not 2 <= len(domaine.split()) <= 7
                or re.search(r"\d", domaine)
            ):
                continue
            cuvee = lire_nom(nom, "", domaine)[0]
            propre = re.fullmatch(r"(cuvée |la |le |les |l')?[A-ZÀ-Ý][\w' -]{2,30}", cuvee, re.I)
            if not propre or re.search(
                r"\d|\b(vin|bouteille|cl|igp|aoc|aop|bio|bordeaux|ch[aâ]teau|domaine)\b", cuvee, re.I
            ):
                cuvee = ""
            texte = plier(f"{nom} {r['generic_name'] or ''}") + " " + categories
            couleurs = [c for c, x in COULEURS.items() if re.search(x, texte)]
            couleur = couleurs[0] if len(couleurs) == 1 else ""
            vins.append((domaine, cuvee, a.nom, "", couleur if couleur in a.profils else ""))
    return vins


COULEURS = {
    "rouge": r"\brouge\b|red-wines",
    "blanc": r"\bblanc\b|white-wines",
    "rosé": r"\brose\b|rose-wines",
    "bulles": r"sparkling-wines|\bcremant\b|\bblanquette\b",
}
PETITS = {"de", "du", "des", "la", "le", "les", "et", "d", "l", "en", "au", "aux", "sur", "à", "a", "lès", "sous"}


@cache
def graphies() -> dict[str, str]:
    """« EMILION » → « Émilion » : l'écriture la plus courante de chaque mot dans X-Wines, si elle est sans rivale."""
    comptes = {}
    with (connus.DOSSIER / "xwines.csv").open(encoding="utf-8", newline="") as f:
        for v in csv.DictReader(f, delimiter=";"):
            for mot in re.findall(r"\w+", f"{v['domaine']} {v['cuvee']} {v['appellation']}"):
                comptes.setdefault(plier(mot), Counter())[mot.lower()] += 1
    gagnants = {k: c.most_common(1)[0] for k, c in comptes.items()}
    return {k: mot for k, (mot, n) in gagnants.items() if n >= 0.8 * comptes[k].total()}


def nommer(texte: str) -> str:
    """« CHATEAU LA TOUR D'AURON » → « Château La Tour d'Auron ». Les majuscules déjà posées sont gardées."""
    texte = " ".join(texte.replace("’", "'").split()).strip(" -–,;:.")
    crie = texte == texte.upper()

    def mot(m: re.Match) -> str:
        if not crie and m[0] != m[0].lower() and plier(m[0]) not in ("chateau", "chateaux"):
            return m[0]
        bas = "châteaux" if plier(m[0]) == "chateaux" else graphies().get(plier(m[0]), m[0].lower())
        return bas if m.start() and (bas in PETITS - {"la", "le", "les"}) else bas[:1].upper() + bas[1:]

    return re.sub(r"\w+", mot, texte)


DEPARTEMENTS = {"33": "Bordeaux", "11": "Languedoc", "34": "Languedoc", "66": "Roussillon", "30": ""}  # Gard : ou Rhône
FORMES = re.compile(
    r"^((SCEA|SCEV|EARL|EURL|SARL|SASU|SAS|SA|SNC|SCI|SC|GFA|GFV|GAEC|SCA|SICA|STE|SOCIETE|SOC|CIVILE|EXPLOITATION|"
    r"AGRICOLE|VITICOLE|GROUPEMENT|FONCIER|FONCIERE|DE|DU|DES|D|L|LA|LE|EXPL|EXP|AGR|COOPERATIVE|COOP)[ .']+)+"
)
ENSEIGNE = re.compile(
    r"(CHATEAUX?|DOMAINES?|MAS|CLOS|ABBAYE|PRIEURE|CAVES?|CELLIERS?|VIGNERONS|VIGNOBLES?|LES VIGNERONS) \w"
)


def telecharger_sirene(chemin: str) -> None:
    """Les établissements viticoles ouverts des cinq départements, une ligne JSON chacun. Une dizaine de minutes."""
    # raccourci : l'API s'arrête à 10 000 réponses, atteintes par les exploitants de l'Hérault ; relus par code_postal
    url = "https://recherche-entreprises.api.gouv.fr/search?"
    with open(chemin, "w", encoding="utf-8") as f:
        for departement, naf, seul in product(DEPARTEMENTS, ("01.21Z", "11.02B"), ("false", "true")):
            p = {"departement": departement, "activite_principale": naf, "est_entrepreneur_individuel": seul}
            p |= {"etat_administratif": "A", "minimal": "true", "include": "siege,matching_etablissements"}
            page = pages = 1
            while page <= pages:
                with urllib.request.urlopen(url + urlencode(p | {"per_page": 25, "page": page}), timeout=60) as r:
                    lu = json.load(r)
                pages, page = lu["total_pages"], page + 1
                for x in lu["results"]:
                    lieux = [
                        (
                            m["code_postal"],
                            m["liste_enseignes"],
                            m["nom_commercial"],
                            m["statut_diffusion_etablissement"],
                        )
                        for m in (x["siege"], *x["matching_etablissements"])
                        if m["activite_principale"] in ("01.21Z", "11.02B")
                    ]
                    # Le nom d'un entrepreneur individuel est celui d'une personne : il n'est pas gardé.
                    raison = x["nom_raison_sociale"] if seul == "false" and x["statut_diffusion"] == "O" else ""
                    f.write(json.dumps([departement, raison, lieux]) + "\n")
                time.sleep(0.2)  # l'API accepte 7 requêtes par seconde


def sirene(chemin: str) -> list[tuple]:
    """Des domaines sans cuvée ni appellation : le registre ne les connaît pas."""
    if not Path(chemin).exists():
        telecharger_sirene(chemin)
    vins = []
    with open(chemin, encoding="utf-8") as f:
        for departement, raison, lieux in map(json.loads, f):
            noms = [raison] + [
                n for cp, e, nc, s in lieux if s == "O" and cp[:2] == departement for n in [*(e or []), nc]
            ]
            for nom in noms:
                net = FORMES.sub("", " ".join(plier(nom or "").upper().split()) + " ").strip()
                net = re.sub(r"( (SCEA|SCEV|EARL|EURL|SARL|SAS|GFA|GAEC|SC|SCA))+$", "", net)
                if ENSEIGNE.match(net) and len(net.split()) <= 7 and not re.search(r"\d", net):
                    debut = plier(nom).upper().find(net)  # l'écriture d'origine, avec ses apostrophes et ses traits
                    propre = nom[debut : debut + len(net)].upper() if debut >= 0 else net
                    vins.append((nommer(propre), "", "", DEPARTEMENTS[departement], ""))
    return vins


def ecrire(source: str, vins: list[tuple]) -> None:
    """Un fichier ne répète pas ce que disent ceux qui le précèdent : xwines, openfoodfacts, puis sirene."""
    deja, domaines = set(), set()
    for avant in list(SOURCES)[: list(SOURCES).index(source)]:
        with (connus.DOSSIER / f"{avant}.csv").open(encoding="utf-8", newline="") as f:
            for v in csv.DictReader(f, delimiter=";"):
                deja.add(tuple(connus.cle(v[c]) for c in ("domaine", "cuvee", "appellation")))
                domaines.add(connus.cle(v["domaine"]))
    uniques = {tuple(connus.cle(c) for c in v): v for v in vins if v[0]}
    lignes = [
        uniques[k]
        for k in sorted(uniques)
        if k[:3] not in deja and (k[1] or k[2] or source != "sirene" or k[0] not in domaines)
    ]
    with (connus.DOSSIER / f"{source}.csv").open("w", encoding="utf-8", newline="") as f:
        sortie = csv.writer(f, delimiter=";", lineterminator="\n")
        sortie.writerow(connus.CHAMPS)
        sortie.writerows(lignes)
    print(f"{source} : {len(vins)} lignes lues, {len(uniques)} différentes, {len(lignes)} gardées")


SOURCES = {"xwines": xwines, "openfoodfacts": openfoodfacts, "sirene": sirene}

if __name__ == "__main__":
    source, chemin = sys.argv[1:]
    ecrire(source, SOURCES[source](chemin))
