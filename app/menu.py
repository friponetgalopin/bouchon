"""Lire un menu écrit librement : un plat par ligne, ou une phrase. Sans base ni HTTP.

Le vocabulaire est celui du conseiller (phrase.py) ; ici on ne fait que découper et remettre dans l'ordre de service.
"""

import re
from dataclasses import dataclass, field, replace

from app import phrase

MAX_PLATS = 8
APERITIF, ENTREE, POISSON, PLAT, FROMAGE, DESSERT = range(6)
MOMENTS = {  # le premier trouvé en remontant la lignée du plat ; à défaut, c'est un plat principal
    "aperitif": APERITIF,
    "pates-mer": PLAT,
    "bouillabaisse": PLAT,
    "homard": POISSON,
    "fruits-de-mer": ENTREE,
    "saumon-fume": ENTREE,
    "poisson-cru": ENTREE,
    "poisson": POISSON,
    "foie-gras": ENTREE,
    "escargots": ENTREE,
    "charcuterie": ENTREE,
    "asperges": ENTREE,
    "salade": ENTREE,
    "soupe": ENTREE,
    "oeufs": ENTREE,
    "fondue": PLAT,
    "fromages": FROMAGE,
    "desserts": DESSERT,
}
TITRES = {"aperitif": APERITIF, "apero": APERITIF, "entree": ENTREE, "plat": PLAT, "fromage": FROMAGE}
TITRES |= {"dessert": DESSERT, "poisson": POISSON, "viande": PLAT}
GARNITURES = {"legumes", "plats-quotidien"}  # à côté d'une viande, ce ne sont pas elles qui choisissent le vin
TABLE = re.compile(
    rf"\b(?:(?:pour|on est|on sera|nous sommes|nous serons|table de) {phrase.NOMBRE}\b(?! ?(?:h\b|heures|€|euros))"
    rf"(?: (?:personnes?|convives?|invités?|adultes?|amis|potes))?"
    rf"|{phrase.NOMBRE} (?:personnes?|convives?|invités?|adultes?|amis|potes))\b",
    re.I,
)
SUITE = re.compile(r"[;\n]|,(?!\d)|\b(?:et )?(?:puis|ensuite)\b|\bsuivie?s? (?:de |du |des |d')", re.I)
VIN_VOULU = re.compile(r"\bavec (?:un|une|du|le|la|mon|ma|notre)\b(.*)", re.I)


@dataclass(frozen=True)
class Service:
    """Un plat du menu, et ce qui est demandé pour son vin."""

    texte: str
    ligne: int  # sa place dans les lignes du menu
    moment: int
    demande: phrase.Demande
    vin: str = ""  # « avec le Pradel » : ce qui est écrit après « avec »

    @property
    def nom(self) -> str:
        return " et ".join(phrase.plats()[p].nom for p in self.demande.plats)

    @property
    def force(self) -> int:
        return max(phrase.plats()[p].force for p in self.demande.plats)


@dataclass
class Menu:
    lignes: list[str] = field(default_factory=list)  # le menu réécrit, un plat par ligne
    services: list[Service] = field(default_factory=list)
    inconnus: list[int] = field(default_factory=list)  # lignes dont le plat n'est pas reconnu
    convives: int | None = None
    commun: phrase.Demande = field(default_factory=phrase.Demande)  # ce qui vaut pour tout le repas
    reordonne: bool = False
    en_trop: int = 0

    def avec(self, ligne: int, precision: str) -> str:
        """Le même menu, une ligne précisée : « Poisson (poisson grillé) »."""
        return "\n".join(f"{x} ({precision})" if i == ligne else x for i, x in enumerate(self.lignes))


def sans_article(nom: str) -> str:
    return re.sub(r"^(?:les? |la |l')", "", nom)


def _plats(texte: str) -> tuple[str, ...]:
    """Les plats qui décident du vin : ni les garnitures, ni « poisson » quand on a précisé « poisson grillé »."""
    trouves = phrase.comprendre(texte).plats
    lignees = {p: phrase.plats()[p].lignee for p in trouves}
    precis = [p for p in trouves if not any(p in lignees[q][1:] or q in phrase.plats()[p].preciser for q in trouves)]
    return tuple([p for p in precis if not GARNITURES & set(lignees[p])] or precis)


def _moment(plats: tuple[str, ...]) -> int:
    return next((MOMENTS[p] for p in phrase.plats()[plats[0]].lignee if p in MOMENTS), PLAT)


def _couper_et(morceau: str) -> list[str]:
    """« chapon et bûche » sont deux services ; « saumon et asperges », une seule assiette."""
    parts = [p.strip() for p in re.split(r"\bet\b", morceau, flags=re.I)]
    plats = [_plats(p) for p in parts]
    garni = any(GARNITURES & set(phrase.plats()[p[0]].lignee) and p != ("soupe",) for p in plats if p)
    if len(parts) > 1 and all(plats) and not garni and len({_moment(p) for p in plats}) == len(parts):
        return parts
    return [morceau]


def _morceaux(texte: str) -> list[str]:
    lignes = [x for x in texte.splitlines() if x.strip()]
    bruts = lignes if len(lignes) > 1 else SUITE.split(texte)
    propres = [re.sub(r"^[\s\-–•*.,]*(?:\d{1,2}[.)]\s+)?(?:et )?|[\s,.;]+$", "", b, flags=re.I) for b in bruts]
    return [m for p in propres if p for m in _couper_et(p)]


def _fondre(*demandes: phrase.Demande) -> phrase.Demande:
    """Le premier qui dit quelque chose l'emporte, critère par critère."""
    vide = phrase.Demande()
    return phrase.Demande(
        **{c: next((v for d in demandes if (v := getattr(d, c))), getattr(vide, c)) for c in phrase.CRITERES}
    )


def _titre(tete: str) -> int | None:
    return next((TITRES[m] for m in phrase.mots(tete) if m in TITRES), None)


def lire(texte: str) -> Menu:
    menu = Menu()
    partout, communs = [], []
    if m := TABLE.search(texte):
        table = phrase.comprendre(m[0].lower())
        menu.convives = table.personnes
        partout.append(table)
        texte = texte[: m.start()] + texte[m.end() :]

    for morceau in _morceaux(texte):
        tete, deux_points, suite = morceau.partition(":")
        moment = _titre(tete) if deux_points else None
        corps = suite.strip() if deux_points and suite.strip() else morceau
        if phrase.mots(morceau) in (["entree"], ["plat"]):
            continue  # un simple titre de menu
        ligne = len(menu.lignes)
        menu.lignes.append(morceau)
        tout, plats = phrase.comprendre(morceau), _plats(corps)
        partout.append(tout)
        if plats:
            # Le vin voulu se lit après « avec un… » : l'agneau de Pauillac n'est pas un vin de Pauillac.
            vin = m[1] if (m := VIN_VOULU.search(corps)) else ""
            voulu = replace(phrase.comprendre(vin), plats=plats)
            menu.services.append(
                Service(corps[0].upper() + corps[1:], ligne, _moment(plats) if moment is None else moment, voulu, vin)
            )
        elif tout.vide() and tout.inconnus:
            menu.inconnus.append(ligne)
        else:
            communs.append(tout)

    # « Dessert », puis « Bûche » à la ligne suivante : le premier n'était qu'un titre.
    s = menu.services
    menu.services = [
        x
        for i, x in enumerate(s)
        if not (phrase.mots(x.texte)[:1] == phrase.mots(x.texte) and _titre(x.texte) is not None)
        or i + 1 == len(s)
        or s[i + 1].moment != x.moment
    ]
    menu.en_trop = max(0, len(menu.services) - MAX_PLATS)
    menu.services = menu.services[:MAX_PLATS]

    general = _fondre(*partout)
    menu.commun = replace(
        _fondre(*communs), occasion=general.occasion, budget=general.budget, urgent=general.urgent, plats=()
    )
    return menu


def ordonner(menu: Menu) -> None:
    """Du plus léger au plus sucré, comme on sert : apéritif, entrée, poisson, plat, fromage, dessert."""
    ordre = sorted(menu.services, key=lambda s: s.moment)
    menu.reordonne, menu.services = ordre != menu.services, ordre


def principal(services: list[Service]) -> int:
    """Le plat au centre du repas : le plus riche des plats principaux, sinon des poissons, sinon de tous."""
    par_moment = ([i for i, s in enumerate(services) if s.moment == moment] for moment in (PLAT, POISSON))
    plats = next(filter(None, par_moment), range(len(services)))
    return max(plats, key=lambda i: (services[i].force, i))


def demandes(menu: Menu) -> list[phrase.Demande]:
    """Ce qu'on demande au conseiller pour chaque plat. L'exceptionnel est pour le plat principal."""
    centre = principal(menu.services) if menu.services else 0
    resultat = []
    for i, s in enumerate(menu.services):
        d = _fondre(s.demande, menu.commun)
        # Les bouteilles se comptent sur tout le repas (repas.py), pas plat par plat.
        resultat.append(replace(d, personnes=None, etoile=s.demande.etoile or (menu.commun.etoile and i == centre)))
    return resultat
