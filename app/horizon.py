"""Horizon : la cave jouée année par année sur 15 ans, à un rythme donné. Rien n'est écrit en base.

Chaque année on ouvre d'abord les bouteilles prêtes dont la garde finit le plus tôt : c'est l'ordre qui en perd le
moins. Ce qui dépasse sa garde sans avoir été ouvert est « de trop », ce qui manque pour tenir le rythme est un creux.
"""

import sqlite3
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from app import appellations, vins

ANNEES = 15
RYTHME = 12  # une bouteille par mois, tant que le journal ne couvre pas un an
RYTHME_MAX = 365
LOTS = (3, 6, 12, 24)
RONDS_MAX = 48  # par ligne ; au-delà, un rond vaut plusieurs bouteilles
TYPES_CSS = {"rouge": "rouge", "blanc": "blanc", "rosé": "rose", "bulles": "bulles", "doux": "doux"}
PERIODES = ((0, 3), (4, 8), (9, 14))
AGE_EN_BOUTIQUE = {"rouge": 2, "doux": 2}  # années entre la récolte et la vente ; 1 pour les autres types
# Ce qu'on propose hors des appellations déjà en cave : trouvable chez un caviste, sans les crus hors de prix.
REPERES = (
    "Haut-Médoc", "Saint-Estèphe", "Pessac-Léognan", "Saint-Émilion Grand Cru", "Fronsac", "Côtes de Bourg",
    "Sauternes", "Mercurey", "Pommard", "Santenay", "Saint-Véran", "Meursault", "Chablis", "Chablis Premier Cru",
    "Morgon", "Moulin-à-Vent", "Saint-Joseph", "Cornas", "Crozes-Hermitage", "Gigondas", "Châteauneuf-du-Pape",
    "Côtes du Rhône", "Bandol", "Côtes de Provence", "Pic Saint-Loup", "Terrasses du Larzac", "Faugères", "Collioure",
    "Maury", "Banyuls", "Madiran", "Cahors", "Jurançon", "Chinon", "Sancerre", "Vouvray", "Savennières",
    "Muscadet Sèvre et Maine", "Alsace", "Alsace Grand Cru", "Arbois", "Champagne", "Patrimonio", "Barolo",
    "Chianti Classico", "Rioja", "Priorat", "Porto",
)  # fmt: skip


@dataclass
class Lot:
    """Des bouteilles identiques et les années où les ouvrir. vin est None pour un achat envisagé."""

    debut: int
    fin: int
    nombre: int
    type: str
    vin: dict | None = None
    achat: dict | None = None


@dataclass
class Annee:
    an: int
    places: int  # bouteilles à ouvrir pour tenir le rythme
    ouvrir: list[tuple[Lot, int]] = field(default_factory=list)
    perdre: list[tuple[Lot, int]] = field(default_factory=list)
    arrivent: list[Lot] = field(default_factory=list)
    pretes: int = 0
    dorment: int = 0

    @property
    def ouvertes(self) -> int:
        return sum(n for _, n in self.ouvrir)

    @property
    def perdues(self) -> int:
        return sum(n for _, n in self.perdre)

    @property
    def manque(self) -> int:
        return self.places - self.ouvertes


def ranger(tous: list[dict], annee: int) -> dict:
    """Sépare ce qui entre dans la projection de ce qui reste à côté, avec la raison."""
    r = {"lots": [], "passes": [], "etoiles": [], "sans_garde": []}
    for w in tous:
        if not w["quantite"]:
            continue
        if w["etoile"]:
            r["etoiles"].append(w)  # un vin exceptionnel n'est jamais proposé de lui-même
        elif w["garde_fin"] is None:
            r["sans_garde"].append(w)
        elif w["statut"] == "Passé":
            r["passes"].append(w)
        else:
            # Une garde estimée dépassée vaut « À boire vite », qui couvre cette année et la suivante.
            fin = w["garde_fin"] if w["garde_fin"] >= annee else annee + 1
            debut = annee if w["garde_debut"] is None else w["garde_debut"]
            r["lots"].append(Lot(debut, fin, w["quantite"], w["couleur"], vin=w))
    return r


def projeter(lots: list[Lot], rythme: int, jour: date) -> list[Annee]:
    restes = [lot.nombre for lot in lots]
    ordre = sorted(range(len(lots)), key=lambda i: (lots[i].fin, lots[i].debut))
    jours = (date(jour.year, 12, 31) - jour).days + 1
    annees = []
    for an in range(jour.year, jour.year + ANNEES):
        # L'année en cours ne compte que les jours qui restent.
        a = Annee(an, max(1, round(rythme * jours / 365)) if an == jour.year else rythme)
        a.arrivent = [lot for lot in lots if lot.debut == an and lot.vin]
        a.dorment = sum(n for lot, n in zip(lots, restes, strict=True) if lot.debut > an)
        libres = a.places
        for i in ordre:
            if not restes[i] or not lots[i].debut <= an <= lots[i].fin:
                continue
            a.pretes += restes[i]
            if n := min(libres, restes[i]):
                a.ouvrir.append((lots[i], n))
                restes[i] -= n
                libres -= n
            if restes[i] and lots[i].fin == an:
                a.perdre.append((lots[i], restes[i]))
                restes[i] = 0
        annees.append(a)
    return annees


def rythme_sans_perte(lots: list[Lot], rythme: int, jour: date) -> int | None:
    """Le plus petit rythme qui ouvre tout à temps, l'année en cours mise à part : ses derniers jours fausseraient tout.

    Boire plus ne fait jamais perdre plus : on cherche par moitiés.
    """

    def perd(r: int) -> bool:
        return any(a.perdre for a in projeter(lots, r, jour)[1:])

    bas, haut = rythme, RYTHME_MAX
    if perd(haut):
        return None
    while bas < haut:
        milieu = (bas + haut) // 2
        bas, haut = (milieu + 1, haut) if perd(milieu) else (bas, milieu)
    return bas


def rythme_du_journal(conn: sqlite3.Connection, cellar_id: int, jour: date) -> int | None:
    """Bouteilles sorties sur 12 mois, seulement si le journal remonte assez loin pour que ce chiffre soit complet."""
    il_y_a_un_an = (jour - timedelta(days=365)).isoformat()
    premier, bues = conn.execute(
        "SELECT min(date), sum(CASE WHEN mouvement = ? AND date > ? AND date <= ? THEN nombre END)"
        " FROM movement WHERE cellar_id = ?",
        (vins.SORTIE, il_y_a_un_an, jour.isoformat(), cellar_id),
    ).fetchone()
    return min(bues, RYTHME_MAX) if bues and premier <= il_y_a_un_an else None


# ——— achats ———


def acheter(nom: str, type_: str, nombre: int, annee: int) -> Lot | None:
    """Un achat envisagé aujourd'hui, au millésime qu'on trouve en boutique. None si l'appellation est inconnue."""
    a = appellations.trouver(nom)
    if not a or a.nom != nom or type_ not in a.profils:
        return None
    p, millesime = a.profils[type_], annee - AGE_EN_BOUTIQUE.get(type_, 1)
    debut, fin = millesime + int(p["debut"]), millesime + int(p["fin"])
    achat = {"nom": nom, "type": type_, "millesime": millesime, "region": a.region, "profil": p["cle"]}
    return Lot(debut, fin, nombre, type_, achat=achat)


def periode(lot: Lot, annee: int) -> int:
    """La période où tombe le milieu de la garde."""
    milieu = (lot.debut + lot.fin) / 2 - annee
    return next((i for i, (_, fin) in enumerate(PERIODES) if milieu <= fin), len(PERIODES) - 1)


def manque(annees: list[Annee], p: int) -> int:
    debut, fin = PERIODES[p]
    return sum(a.manque for a in annees[debut : fin + 1])


def _raison(lot: Lot, en_cave: Counter, regions: set) -> str:
    cle = lot.achat["nom"], lot.type
    if en_cave[cle]:
        return f"{en_cave[cle]} en cave"
    if cle in en_cave:
        return "déjà passé en cave"
    return "région déjà en cave" if lot.achat["region"] in regions else "région absente de la cave"


def _note(lot: Lot, creux: dict[int, int], gout: float, en_cave: Counter, regions: set) -> float:
    """D'abord couvrir le creux, garde centrée dessus ; ensuite ressembler à ce que la cave contient."""
    total = sum(creux.values())
    couvre = sum(n for an, n in creux.items() if lot.debut <= an <= lot.fin) / total
    centre = sum(an * n for an, n in creux.items()) / total
    ecart = abs((lot.debut + lot.fin) / 2 - centre) / 10
    return (
        2 * couvre
        - ecart
        + gout
        + 0.3 * ((lot.achat["nom"], lot.type) in en_cave)
        + 0.15 * (lot.achat["region"] in regions)
    )


def conseiller(annees: list[Annee], tous: list[dict]) -> list[Lot]:
    """Jusqu'à trois vins par période creuse : deux d'après la cave, le dernier d'une région qui n'y est pas."""
    regions = {w["region"] for w in tous if w["region"]}
    en_cave, types = Counter(), Counter()
    for w in tous:
        if w["connue"]:
            en_cave[w["connue"], w["couleur"]] += w["quantite"]
        types[w["couleur"]] += w["quantite"]
    bouteilles = sum(types.values()) or 1
    candidats = [
        acheter(nom, t, 0, annees[0].an)
        for nom in dict.fromkeys([*(n for n, _ in en_cave), *REPERES])
        for t in appellations.trouver(nom).profils
    ]
    choisis: list[Lot] = []
    for p, (debut, fin) in enumerate(PERIODES):
        creux = {a.an: a.manque for a in annees[debut : fin + 1] if a.manque}
        ici: list[Lot] = []
        for rang in range(3):
            pris = {c.achat["nom"] for c in choisis}
            profils, vus = {c.achat["profil"] for c in ici}, Counter(c.type for c in ici)
            libres = [
                c
                for c in candidats
                if c.achat["nom"] not in pris
                and c.achat["profil"] not in profils
                and any(c.debut <= an <= c.fin for an in creux)
                and (rang < 2 or c.achat["region"] not in regions)
            ]
            if rang == 2:  # la découverte change aussi de type quand c'est possible
                libres = [c for c in libres if not vus[c.type]] or libres
            if not libres:
                continue
            # Un type déjà conseillé pèse deux fois moins, sinon une cave de rouges ne reçoit que des rouges.
            gouts = {t: types[t] / bouteilles / (1 + vus[t]) for t in appellations.TYPES}
            lot = max(libres, key=lambda c: _note(c, creux, gouts[c.type], en_cave, regions))
            lot.achat |= {"periode": p, "raison": _raison(lot, en_cave, regions)}
            ici.append(lot)
            choisis.append(lot)
    return choisis


def remplir(lots: list[Lot], conseils: list[Lot], rythme: int, jour: date) -> list[Lot]:
    """Des quantités pour les vins conseillés, augmentées par paliers tant qu'il reste un creux dans leur période."""
    essai = [replace(c, nombre=0) for c in conseils]
    for p in range(len(PERIODES)):
        ici = [c for c in essai if c.achat["periode"] == p]
        while ici and manque(projeter([*lots, *essai], rythme, jour), p):
            petit = min(ici, key=lambda c: c.nombre)
            if petit.nombre == LOTS[-1]:
                break
            petit.nombre = next(n for n in LOTS if n > petit.nombre)
    return [c for c in essai if c.nombre]


# ——— ce que l'écran dit ———


def etendue(debut: int, fin: int) -> str:
    return f"en {debut}" if debut == fin else f"de {debut} à {fin}"


def titre(annees: list[Annee]) -> str:
    creux = [i for i, a in enumerate(annees) if a.manque]
    if not creux:
        return f"De quoi boire jusqu'en {annees[-1].an}"
    premier = creux[0]
    if premier + len(creux) == len(annees):  # le creux dure jusqu'au bout
        if premier < 2:
            return f"Il manque des bouteilles dès {annees[premier].an}"
        return f"De quoi boire jusqu'en {annees[premier - 1].an}"
    dernier = premier
    while dernier + 1 in creux:
        dernier += 1
    return f"Un creux {etendue(annees[premier].an, annees[dernier].an)}"


def constats(annees: list[Annee], sans_perte: int | None, rythme: int) -> list[str]:
    """Une phrase par fait qui demande une décision, avec ses chiffres."""
    dits = []
    if total := sum(a.manque for a in annees):
        premier = next(a for a in annees if a.manque)
        dits.append(
            f"À {rythme} bouteille{'s' * (rythme > 1)} par an, {total} à racheter d'ici {annees[-1].an}."
            + (
                f" En {premier.an}, {premier.dorment} autre{'s' * (premier.dorment > 1)}"
                f" {'sont' if premier.dorment > 1 else 'est'} encore trop jeune{'s' * (premier.dorment > 1)}."
                if premier.dorment
                else ""
            )
        )
    if perdues := sum(a.perdues for a in annees):
        pire = max(annees, key=lambda a: a.perdues)
        if perdues > 1:
            quand, surtout = ("", f", surtout en {pire.an}") if pire.perdues < perdues else (f" en {pire.an}", "")
            dits.append(f"{perdues} bouteilles finiront leur garde{quand} sans avoir été bues{surtout}.")
        else:
            dits.append(f"1 bouteille finira sa garde en {pire.an} sans avoir été bue.")
        if sans_perte:
            dits[-1] += f" À partir de {annees[1].an}, {sans_perte} par an suffisent pour les boire à temps."
    if not dits:
        dits.append(f"À {rythme} par an, rien ne manque et rien ne se perd.")
    return dits


def unite(annees: list[Annee]) -> int:
    """Combien de bouteilles vaut un rond, pour que la ligne la plus chargée reste lisible."""
    plus = max(a.places + a.perdues for a in annees)
    return next(u for u in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 10**9) if plus <= u * RONDS_MAX)


def classe(lot: Lot) -> str:
    return f"r-{TYPES_CSS.get(lot.type, 'sans')}" + (" r-achat" if lot.achat else "")


def frise(lots: list[Lot], annees: list[Annee]) -> list[dict]:
    """Une ligne par vin : sa garde en colonnes d'une année, et les années où la projection l'ouvre."""
    debut, fin = annees[0].an, annees[-1].an
    lignes = []
    for lot in sorted(lots, key=lambda x: (x.debut, x.fin)):
        if lot.debut > fin:
            continue
        x = max(lot.debut, debut) - debut
        ouvert = [a.an - debut for a in annees if any(autre is lot for autre, _ in a.ouvrir)]
        lignes.append(
            {"lot": lot, "classe": classe(lot), "x": x, "large": min(lot.fin, fin) - debut - x + 1, "ouvert": ouvert}
        )
    return lignes


def ronds(a: Annee, un: int) -> list[str]:
    """Les classes CSS des ronds d'une ligne : à ouvrir (par type), creux, puis de trop."""
    pleins = [classe(lot) for lot, n in a.ouvrir for _ in range(n)]
    return pleins[::un] + (["r-creux"] * a.manque)[::un] + (["r-trop"] * a.perdues)[::un]
