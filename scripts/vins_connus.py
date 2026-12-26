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
    cuvee = nettoyer(cuvee, domaine)
    if gagne and "Premier Cru" in gagne.nom:
        cuvee = re.sub(r"\b(premier|1er) cru\b", "", cuvee, flags=re.I).strip(" -–,;:.'")
    if gagne and gagne.mere and set(connus.cle(cuvee).split()) <= set(connus.cle(gagne.nom).split()):
        cuvee = ""  # « Lavières » en Savigny-lès-Beaune Premier Cru Les Lavières
    return cuvee, gagne.nom if gagne else "", "" if gagne else region


def nettoyer(cuvee: str, domaine: str) -> str:
    cuvee = re.sub(r"\([^)]*\b(cru|class)[^)]*\)|\bgrand cru class\S*|\b(19|20)\d\d\b", " ", cuvee, flags=re.I)
    if plier(cuvee + " ").strip(" ").startswith(plier(domaine).strip()) and len(domaine) > 3:
        cuvee = cuvee.strip()[len(domaine.strip()) :]
    cuvee = " ".join(cuvee.split()).strip(" -–,;:.")
    cuvee = re.sub(r"(^|(?<!en) )(rouge|blanc|ros[ée])$", "", cuvee, flags=re.I).strip(" -–,;:.")
    for g, d in ("''", '""', "‘’", "“”"):
        if cuvee.startswith(g) and cuvee.endswith(d) and cuvee.count(g) + cuvee.count(d) in (2, 4):
            cuvee = cuvee[1:-1].strip()
    if cuvee.endswith((" '", ' "')):  # le reste d'un « 'Montmains' » parti dans l'appellation
        cuvee = cuvee[:-2].strip()
    return "" if connus.cle(cuvee) in BANALS | {f"du {connus.cle(domaine)}"} else cuvee


def xwines(chemin: str) -> list[tuple]:
    """Les vins de France ; ceux des autres pays sont lus par vins_etranger.py."""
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


def openfoodfacts(chemin: str) -> list[tuple]:
    """Les vins de France dont le domaine et l'appellation sont écrits. Le nom de cuvée, trop mal tenu dans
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
                or not 2 <= len(domaine.split()) <= 7
                or re.search(r"\d| (de|du|des|la|le|les|et|d)$", domaine, re.I)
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
    "bulles": r"sparkling-wines|\bcremant\b|\bblanquette\b|\bchampagne\b",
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


# La région n'est dite que si le département n'en a qu'une : pas le Gard (Languedoc ou Rhône), ni le Rhône et la
# Saône-et-Loire (Bourgogne ou Beaujolais).
VIGNOBLES = {
    "Bordeaux": "33",
    "Languedoc": "11 34",
    "Roussillon": "66",
    "Bourgogne": "21 89",
    "Champagne": "02 10 51",
    "Alsace": "67 68",
    "Lorraine": "54 57",
    "Jura": "39",
    "Savoie et Bugey": "01 73 74",
    "Vallée du Rhône": "07 26 84",
    "Provence": "04 06 13 83",
    "Corse": "20",
    "Sud-Ouest": "09 12 24 31 32 40 46 47 64 65 81 82",
    "Loire": "03 18 36 37 41 44 45 49 53 63 72 79 85 86",
    "Charentes": "16 17",
}
DEPARTEMENTS = {d: region for region, liste in VIGNOBLES.items() for d in liste.split()}
FORMES = re.compile(
    r"^((SCEA|SCEV|EARL|EURL|SARL|SASU|SAS|SA|SNC|SCI|SC|GFA|GFV|GAEC|SCA|SICA|STE|SOCIETE|SOC|CIVILE|EXPLOITATION|"
    r"AGRICOLE|VITICOLE|GROUPEMENT|FONCIER|FONCIERE|DE|DU|DES|D|L|LA|LE|EXPL|EXP|AGR|COOPERATIVE|COOP)[ .']+)+"
)
ENSEIGNE = re.compile(
    r"(CHATEAUX?|DOMAINES?|CHAMPAGNES?|MAISON|MAS|CLOS|ABBAYE|PRIEURE|CAVES?|CELLIERS?|(LES )?VIGNERONS|VIGNOBLES?) \w"
)


NAF = ("01.21Z", "11.02A", "11.02B")  # culture de la vigne, vins effervescents, vinification
API = "https://recherche-entreprises.api.gouv.fr/search?"


def interroger(filtre: dict, page: int) -> dict:
    time.sleep(0.2)  # l'API accepte 7 requêtes par seconde
    fixe = {"etat_administratif": "A", "minimal": "true", "include": "siege,matching_etablissements", "per_page": 25}
    with urllib.request.urlopen(API + urlencode(filtre | fixe | {"page": page}), timeout=60) as r:
        return json.load(r)


def telecharger_sirene(chemin: str) -> None:
    """Les établissements viticoles ouverts de France, une ligne JSON par entreprise. Une demi-heure environ."""
    departements = [f"{i:02}" for i in range(1, 96) if i != 20] + ["2A", "2B"]
    with open(chemin, "w", encoding="utf-8") as f:
        a_lire = [
            {"departement": d, "activite_principale": naf, "est_entrepreneur_individuel": seul}
            for d, naf, seul in product(departements, NAF, ("false", "true"))
        ]
        for filtre in a_lire:  # s'allonge en route
            page, pages, codes = 1, 1, set()
            while page <= pages:
                lu = interroger(filtre, page)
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
                        if m["activite_principale"] in NAF
                    ]
                    codes |= {cp for cp, *_ in lieux if cp}
                    # Le nom d'un entrepreneur individuel est celui d'une personne : il n'est pas gardé.
                    societe = filtre["est_entrepreneur_individuel"] == "false" and x["statut_diffusion"] == "O"
                    f.write(json.dumps([x["nom_raison_sociale"] if societe else "", lieux]) + "\n")
            if lu["total_results"] >= 10_000 and (d := filtre.get("departement")):  # l'API s'arrête là
                reste = {k: v for k, v in filtre.items() if k != "departement"}
                a_lire += [reste | {"code_postal": cp} for cp in sorted(codes) if cp.startswith(d)]


def sirene(chemin: str) -> list[tuple]:
    """Des domaines sans cuvée ni appellation : le registre ne les connaît pas."""
    if not Path(chemin).exists():
        telecharger_sirene(chemin)
    vins = []
    with open(chemin, encoding="utf-8") as f:
        for raison, lieux in map(json.loads, f):
            publics = [(DEPARTEMENTS.get(cp[:2], ""), [*(e or []), nc]) for cp, e, nc, s in lieux if s == "O" and cp]
            regions = {region for region, _ in publics}
            noms = [(raison, regions.pop() if len(regions) == 1 else "")]
            noms += [(n, region) for region, enseignes in publics for n in enseignes]
            for nom, region in noms:
                net = FORMES.sub("", " ".join(plier(nom or "").upper().split()) + " ").strip()
                net = re.sub(r"( (SCEA|SCEV|EARL|EURL|SARL|SAS|GFA|GAEC|SC|SCA))+$", "", net)
                if ENSEIGNE.match(net) and len(net.split()) <= 7 and not re.search(r"\d", net):
                    debut = plier(nom).upper().find(net)  # l'écriture d'origine, avec ses apostrophes et ses traits
                    propre = nom[debut : debut + len(net)].upper() if debut >= 0 else net
                    vins.append((nommer(propre), "", "", region, ""))
    return vins


def ecrire(source: str, vins: list[tuple]) -> None:
    """Un fichier ne répète pas ce que disent ceux qui le précèdent dans SOURCES."""
    deja, domaines = set(), {connus.cle(v[0]) for v in vins if v[1] or v[2]}
    for avant in list(SOURCES)[: list(SOURCES).index(source)]:
        with (connus.DOSSIER / f"{avant}.csv").open(encoding="utf-8", newline="") as f:
            for v in csv.DictReader(f, delimiter=";"):
                deja.add(tuple(connus.cle(v[c]) for c in ("domaine", "cuvee", "appellation")))
                domaines.add(connus.cle(v["domaine"]))
    uniques = {tuple(connus.cle(c) for c in v): v for v in vins if v[0]}
    # Un nom seul n'apprend rien si le domaine est déjà là avec ses vins. X-Wines dit au moins le type.
    lignes = [
        uniques[k] for k in sorted(uniques) if k[:3] not in deja and (any((k[1], k[2], k[4])) or k[0] not in domaines)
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
