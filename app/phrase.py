"""Comprendre une demande écrite en français : le plat, le nombre, le budget, l'occasion, les envies. Sans base ni HTTP.

Aucun modèle de langue : des listes de mots (plats.csv, appellations.txt) et quelques expressions régulières.
"""

import csv
import re
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from functools import cache

from app import appellations
from app.garde import normaliser

HERITES = ("force", "traits", "couleurs")
POIDS = (1.0, 0.7, 0.45, 0.3)  # de la couleur la plus indiquée à la moins indiquée
VIDES = set(re.findall(r"\w+", "de du des d la le les l a au aux un une et en avec sur mon ma mes notre nos ce cette"))
# Mots courants d'une demande : les autres, s'ils restent, sont signalés comme non compris.
COURANTS = """
    je j on nous tu il y ai as est sera sont soir midi demain aujourd hui weekend week end lundi mardi mercredi
    jeudi vendredi samedi dimanche noel nouvel an manger mange mangeons prepare fais fait faire cuisine prevois
    prevu veux voudrais aimerais cherche faut faudrait besoin quoi que qu quel quelle vin bouteille cave ouvrir
    ouvre ouvrirais boire bois servir sers choisis choisir conseille conseil propose moi pour chez plutot pas
    tres trop peu bien bon bonne petit petite grand grande quelque chose truc plat repas diner dejeuner
    accompagner accompagne va vont irait aller si peux peut puis comme plus moins mais ou dans qui se sa son par
    surprends idee table maison maman papa pere mere parents frere soeur famille enfants euro personne invite
    invitent plaisir envie merci stp svp bonjour salut quand encore meme juste avant apres tout tous toute rien
    type genre style jour sinon belle beau sans sauf ni
"""
EN_LETTRES = ("deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze")
NOMBRES = {n: i for i, n in enumerate(EN_LETTRES, 2)}
NOMBRE = r"(\d{1,3}|" + "|".join(NOMBRES) + r")"
BUDGET = (
    r"(?:(?:a )?moins de |max(?:imum)? |pas plus de |sous |budget (?:de )?|jusqu a )?"
    r"(\d{1,4}) ?(?:€|euros?|eur|balles)(?: max(?:imum)?)?"
)
TABLEE = r"(?:(?:on est|on sera|nous sommes|nous serons|pour|a|table de) )?"
CONVIVES = r" (?:personnes?|convives?|invites?|adultes?|amis|potes)"
OCCASIONS = {
    "simple": (
        r"quotidien|tous les jours|en semaine|sans chichi|tranquille|simple|a la bonne franquette",
        "Repas simple",
    ),
    "amis": (r"(entre|avec des|avec les|des) (amis|potes|copains|copines)|potes|copains", "Entre amis"),
    "fete": (
        r"anniversaire|noel|reveillon|nouvel an|fete|feter|grande occasion|special|speciale|impressionner|celebrer"
        r"|mariage|belle maman|beaux parents",
        "Grande occasion",
    ),
    "amoureux": (r"amoureux|romantique|saint valentin|tete a tete", "En amoureux"),
}
STYLES = {
    "leger": (r"leger|legere|legers|legeres|pas trop fort|facile a boire|gouleyant", "Léger"),
    "corse": (r"puissant|puissante|costaud|charpente|charnu|qui a du corps", "Corsé"),
    "vif": (r"vif|vive|frais|fraiche|mineral|nerveux|tendu", "Vif"),
    "souple": (r"souple|rond|ronde|peu tannique|sans tanins?|pas tannique|soyeux", "Souple"),
}
URGENCE = r"a finir|urgent|urgence|qui presse|a boire vite|sans tarder|qui attend|vider la cave|en fin de (vie|garde)"
ETOILE = r"exceptionnel|exceptionnelle|exceptionnels|exceptionnelles|etoile|etoiles|reserve"
REFUS = ("pas", "sans", "sauf", "ni")


@dataclass(frozen=True)
class Plat:
    cle: str
    nom: str
    lignee: tuple[str, ...]  # lui-même puis ses parents : le gigot est de l'agneau, donc de la viande rouge
    force: int
    traits: frozenset[str]
    couleurs: dict[str, float] = field(hash=False)
    question: str = ""
    preciser: tuple[str, ...] = ()


@dataclass(frozen=True)
class Demande:
    plats: tuple[str, ...] = ()
    personnes: int | None = None
    budget: int | None = None  # centimes
    occasion: str = ""
    couleurs: tuple[str, ...] = ()
    style: str = ""
    lieu: str = ""
    sauf_lieu: str = ""
    urgent: bool = False
    etoile: bool = False
    inconnus: tuple[str, ...] = ()

    def vide(self) -> bool:
        return self == Demande(inconnus=self.inconnus)


CRITERES = tuple(c for c in Demande.__dataclass_fields__ if c != "inconnus")


def _aplatir(texte: str) -> str:
    texte = normaliser(texte).replace("œ", "oe").replace("æ", "ae")
    return " ".join(re.sub(r"[^\w€|]+", " ", texte).split())


def _radical(mot: str) -> str:
    return mot[:-1] if len(mot) > 3 and mot[-1] in "sx" and mot not in REFUS else mot


def mots(texte: str) -> list[str]:
    """Mots sans pluriel ni petits mots : « gigots d'agneau » → [gigot, agneau]."""
    return [_radical(m) for m in _aplatir(texte).split() if m not in VIDES]


@cache
def _courants() -> set[str]:
    return set(mots(COURANTS))


@cache
def _types() -> dict[str, str]:
    return {_radical(normaliser(m)): appellations.lire_type(m) for m in (*appellations.TYPES, *appellations.SYNONYMES)}


@cache
def plats() -> dict[str, Plat]:
    with (appellations.ICI / "plats.csv").open(encoding="utf-8") as f:
        lignes = {x["cle"]: x for x in csv.DictReader(f, delimiter=";")}

    def lignee(cle: str) -> tuple[str, ...]:
        parent = lignes[cle]["parent"]
        return (cle, *lignee(parent)) if parent else (cle,)

    resultat = {}
    for cle, x in lignes.items():
        parents = lignee(cle)
        v = {c: next((lignes[p][c] for p in parents if lignes[p][c]), "") for c in HERITES}
        resultat[cle] = Plat(
            cle,
            x["nom"],
            parents,
            int(v["force"]),
            frozenset(v["traits"].split()),
            {c.strip(): p for c, p in zip(v["couleurs"].split(">"), POIDS, strict=False)},
            x["question"],
            tuple(p.strip() for p in x["preciser"].split(",") if p.strip()),
        )
    return resultat


@cache
def _index_plats() -> dict[tuple[str, ...], str]:
    index = {}
    with (appellations.ICI / "plats.csv").open(encoding="utf-8") as f:
        for x in csv.DictReader(f, delimiter=";"):
            for mot in x["mots"].split(","):
                index[tuple(mots(mot))] = x["cle"]
    return index


@cache
def _index_lieux() -> dict[tuple[str, ...], str]:
    """Régions et appellations. Une région l'emporte : « un bordeaux » peut être un Pauillac."""
    toutes = appellations.toutes()
    index = {tuple(mots(a.nom)): a.nom for a in toutes}
    for region in {a.region for a in toutes}:
        for nom in {region, region.split()[-1]}:
            index[tuple(mots(nom))] = region
    return index


def _reperer(mots: list[str], index: dict[tuple[str, ...], str]) -> tuple[list[str], list[str]]:
    """(voulus, refusés) : les plus longues expressions connues ; leurs mots sont remplacés par « | »."""
    trouves, refuses, i = [], [], 0
    while i < len(mots):
        for n in range(min(6, len(mots) - i), 0, -1):
            if cle := index.get(tuple(mots[i : i + n])):
                (refuses if i and mots[i - 1] in REFUS else trouves).append(cle)
                mots[i : i + n] = ["|"] * n
                i += n - 1
                break
        i += 1
    return trouves, refuses


def _corriger(mots: list[str]) -> list[str]:
    """Fautes de frappe : « raclete » → raclette. Seulement sur les mots longs, pour ne pas inventer."""
    seuls = {cle[0]: v for cle, v in _index_plats().items() if len(cle) == 1}
    trouves = []
    for i, mot in enumerate(mots):
        if (
            len(mot) >= 5
            and mot not in _courants() | set(_types())
            and (proche := get_close_matches(mot, seuls, 1, 0.84))
        ):
            trouves.append(seuls[proche[0]])
            mots[i] = "|"
    return trouves


def lire_plats(texte: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_reperer(mots(texte), _index_plats())[0]))


def comprendre(texte: str) -> Demande:
    # Une fois les accents perdus, « corsé » se confond avec la Corse.
    reste = _aplatir(re.sub(r"corsée?s?\b|(?<=plus )corse\b", "charpente", texte[:300], flags=re.I))
    d: dict = {}

    def prendre(motif: str):
        nonlocal reste
        m = re.search(rf"(?<!\w)(?:{motif})(?!\w)", reste)
        if m:
            reste = f"{reste[: m.start()]} | {reste[m.end() :]}"
        return m

    if m := prendre(BUDGET):
        d["budget"] = int(m[1]) * 100
    if m := prendre(TABLEE + NOMBRE + CONVIVES) or prendre(TABLEE.rstrip("?") + NOMBRE + r"(?! ?h)"):
        d["personnes"] = int(NOMBRES.get(m[1], m[1]))
        if m[0].endswith(("amis", "potes")):
            d["occasion"] = "amis"
    if not d.get("personnes", 1):
        del d["personnes"]

    # Les plats d'abord : « beurre blanc » n'est pas un vin blanc, « fruits rouges » non plus.
    suite = mots(reste)
    d["plats"], _ = _reperer(suite, _index_plats())
    lieux, sauf_lieux = _reperer(suite, _index_lieux())
    d["lieu"], d["sauf_lieu"] = (lieux or [""])[0], (sauf_lieux or [""])[0]

    suivants = re.findall(rf"(?:{'|'.join(REFUS)}) (?:vin )?(\w+)", " ".join(suite))
    refuses = {_types()[m] for m in suivants if m in _types()}
    voulus = {_types()[m] for m in suite if m in _types()} - refuses
    if refuses and not voulus:
        voulus = set(appellations.TYPES) - refuses
    d["couleurs"] = tuple(t for t in appellations.TYPES if t in voulus)

    for cle, (motif, _) in OCCASIONS.items():
        if prendre(motif) and "occasion" not in d:
            d["occasion"] = cle
    if d.get("occasion") == "amoureux":
        d.setdefault("personnes", 2)
    for cle, (motif, _) in STYLES.items():
        if prendre(motif) and "style" not in d:
            d["style"] = cle
    d["urgent"] = bool(prendre(URGENCE))
    d["etoile"] = bool(prendre(ETOILE))

    restants = set(mots(reste))
    libres = [m for m in suite if m in restants]
    if not d["plats"]:
        d["plats"] = _corriger(libres)
    d["plats"] = tuple(dict.fromkeys(d["plats"]))[:3]
    connus = _courants() | set(_types()) | {"|"}
    inconnus = [m for m in libres if m not in connus and len(m) > 2 and not m.isdigit()]
    return Demande(**d, inconnus=tuple(dict.fromkeys(inconnus))[:4])


def preciser(d: Demande, choix: dict[str, str], sauf: list[str]) -> Demande:
    """Ce qui a été touché à l'écran (dans l'URL) l'emporte sur la phrase ; une valeur inconnue est ignorée."""
    vide = Demande()
    d = replace(d, **{c: getattr(vide, c) for c in sauf if c in CRITERES})
    if choix.get("plat") in plats():
        d = replace(d, plats=(choix["plat"],))
    if choix.get("couleur") in appellations.TYPES:
        d = replace(d, couleurs=(choix["couleur"],))
    if choix.get("style") in STYLES:
        d = replace(d, style=choix["style"])
    if (b := choix.get("budget", "")).isascii() and b.isdigit() and len(b) < 8:
        d = replace(d, budget=int(b))
    return replace(d, etoile=d.etoile or choix.get("etoile") == "1", urgent=d.urgent or choix.get("urgent") == "1")
