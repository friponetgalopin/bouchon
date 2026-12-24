"""Le sommelier du repas : choisit les vins ensemble, pas plat par plat. Des règles, aucun hasard.

Chaque vin garde sa note du conseiller ; s'y ajoute ce qui se joue entre les verres : l'ordre, les doublons, le stock.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date

from app import conseil, menu
from app.conseil import Avis, Note

CANDIDATS = 25  # par plat
FAISCEAU = 120  # raccourci : débuts de repas gardés à chaque plat ; à élargir si une grande cave donne un choix étrange
VERRES, VERRES_DOUX = 6, 8  # par bouteille ; un vin doux se sert en plus petit
BEAUCOUP = 8  # verres ouverts par personne au-delà desquels on propose moins de vins


@dataclass
class Etape:
    service: menu.Service
    candidats: list[Note]
    note: Note | None = None
    avis: list[Avis] = field(default_factory=list)  # ce qui se joue avec les autres verres
    regret: str = ""
    autres: list[Note] = field(default_factory=list)

    @property
    def raisons(self) -> list[str]:
        """Les deux meilleures raisons, puis toutes les réserves."""
        dits = [a for a in self.note.accord + self.note.autour + self.avis if a.dit]
        pour = sorted((a for a in dits if a.points > 0), key=lambda a: -a.points)[:2]
        return list(dict.fromkeys(a.dit for a in pour + [a for a in dits if a.points <= 0]))


@dataclass
class Table:
    """Ce qui ne change pas pendant la recherche."""

    services: list[menu.Service]
    convives: int
    nombre: int  # vins différents, au plus
    centre: int

    def verres(self, i: int) -> int:
        return self.convives * (2 if i == self.centre else 1)


def nom_court(w: dict) -> str:
    return " ".join(str(x) for x in (w["domaine"] or w["appellation"], w["millesime"]) if x)


def a_ouvrir(w: dict, verres: int) -> int:
    return math.ceil(verres / (VERRES_DOUX if w["couleur"] == "doux" else VERRES))


def _suite(avant: dict, apres: dict, moment: int) -> list[Avis]:
    """Un verre après l'autre : ce que le premier fait au second."""
    (force_av, _, _, sucre_av), (force_ap, _, _, sucre_ap) = conseil.structure(avant), conseil.structure(apres)
    avis = []
    if sucre_ap >= 3:
        return avis  # un vin doux peut suivre n'importe quoi
    if sucre_av >= 3:
        dit = "Elle vient après un vin doux : prévois de l'eau et du pain entre les deux."
        return [Avis(-15, "ça ferait un vin sec après un vin doux", dit)]
    if avant["couleur"] == "rouge" and apres["couleur"] != "rouge":
        au_fromage = moment == menu.FROMAGE  # un blanc au fromage après le rouge du plat, c'est courant
        dit = "" if au_fromage else "Elle vient après un rouge : un verre propre et un peu d'eau avant."
        nom = {"bulles": "des bulles"}.get(apres["couleur"], f"un {apres['couleur']}")
        return [Avis(-3 if au_fromage else -12, f"ça ferait {nom} après un rouge", dit)]
    if force_ap < force_av:
        ecart = force_av - force_ap
        dit = "Elle paraîtra légère après la précédente." if ecart >= 2 else ""
        avis.append(Avis(-4 * ecart, "ça ferait un vin plus léger après un plus puissant", dit))
    if avant["couleur"] == apres["couleur"] and (apres["millesime"] or 0) - (avant["millesime"] or 9999) > 5:
        avis.append(Avis(-4, "ça ferait un vin jeune après un vieux"))
    return avis


def _placer(table: Table, choix: tuple[Note | None, ...], n: Note) -> list[Avis]:
    """Ce que coûte ce vin au rang suivant, vu ce qui est déjà servi."""
    i, w = len(choix), n.vin
    servis = [(j, c.vin) for j, c in enumerate(choix) if c]
    rangs = [j for j, v in servis if v["id"] == w["id"]]
    avis = []
    if servis and servis[-1][1]["id"] != w["id"]:
        avis += _suite(servis[-1][1], w, table.services[i].moment)
    if rangs:
        # Un vin par plat demandé : on ne ressert le même que si rien d'autre ne va.
        cout = -25 if table.nombre >= len(table.services) else -5
        dit = f"C'est le vin déjà servi avec {table.services[rangs[-1]].nom}."
        avis.append(Avis(cout, "ça ferait deux fois le même vin", dit))
    elif w["profil"] and any(v["connue"] == w["connue"] for _, v in servis):
        avis.append(Avis(-8, "ça ferait deux fois la même appellation"))
    besoin = a_ouvrir(w, table.verres(i) + sum(table.verres(j) for j in rangs))
    if besoin > w["quantite"]:
        dit = f"Il en faudrait {besoin} pour {table.convives}, et tu en as {w['quantite']}."
        avis.append(Avis(-12 * min(3, besoin - w["quantite"]), f"il en faudrait {besoin}", dit))
    return avis


def _differents(choix: tuple[Note | None, ...]) -> int:
    return len({n.vin["id"] for n in choix if n})


def _sans_vin(table: Table, i: int) -> float:
    """Ce que coûte un plat sans verre. Le plat principal passe avant tout : aucun autre accord ne vaut 1000 points."""
    if i == table.centre:
        return -1000
    return 0 if table.nombre >= len(table.services) else -30


def _gain(table: Table, choix: tuple[Note | None, ...], n: Note | None) -> float:
    if n:
        return n.points + sum(a.points for a in _placer(table, choix, n))
    return _sans_vin(table, len(choix))


def _total(table: Table, choix: tuple[Note | None, ...]) -> float:
    return sum(_gain(table, choix[:i], n) for i, n in enumerate(choix))


def _espoir(table: Table, bareme: list[dict[int, float]], rang: int, ouverts: frozenset) -> float:
    """Ce que les plats restants peuvent encore rapporter avec les vins ouverts, plus un plat par vin à ouvrir."""
    total, gains = 0.0, []
    for i in range(rang, len(bareme)):
        ouvert = max((bareme[i][v] for v in ouverts if v in bareme[i]), default=_sans_vin(table, i))
        total += ouvert
        gains.append(max(bareme[i].values(), default=ouvert) - ouvert)
    return total + sum(sorted(gains, reverse=True)[: table.nombre - len(ouverts)])


def composer(table: Table, candidats: list[list[Note]]) -> tuple[Note | None, ...]:
    """La meilleure suite de vins, plat après plat, en gardant à chaque pas les débuts de repas les plus prometteurs."""
    candidats = [notes[:CANDIDATS] for notes in candidats]
    bareme = [{n.vin["id"]: n.points for n in notes} for notes in candidats]
    debuts: list[tuple[float, tuple]] = [(0, ())]
    for rang, notes in enumerate(candidats, 1):
        # Un seul début par (vins ouverts, dernier servi) : la suite du repas ne dépend presque que de ça.
        suites: dict[tuple, tuple[float, tuple]] = {}
        for points, choix in debuts:
            for n in (*notes, None):
                nouveau = (*choix, n)
                ouverts = frozenset(x.vin["id"] for x in nouveau if x)
                if len(ouverts) > table.nombre:
                    continue
                total = points + _gain(table, choix, n)
                cle = (ouverts, next((x.vin["id"] for x in reversed(nouveau) if x), 0))
                if total > suites.get(cle, (-math.inf,))[0]:
                    suites[cle] = (total, nouveau)
        prometteurs = sorted(suites.items(), key=lambda s: -(s[1][0] + _espoir(table, bareme, rang, s[0][0])))
        debuts = [debut for _, debut in prometteurs[:FAISCEAU]]
    return max(debuts, key=lambda s: s[0])[1]


def _candidats(tous: list[dict], s: menu.Service, d, journal: list[dict], jour: date) -> list[Note]:
    cites = [w for w in conseil.nommes(s.vin, tous) if w["quantite"] and w["couleur"]]
    choix = cites or conseil.possibles(tous, d)
    if d.etoile and not choix:  # pas de vin exceptionnel en cave : autant servir un bon vin
        d = replace(d, etoile=False)
        choix = conseil.possibles(tous, d)
    notes = conseil.classer(tous, d, journal, jour, choix)
    return notes if cites else [n for n in notes if conseil.convaincant(n, d)]


def _regret(table: Table, choix: tuple[Note | None, ...], i: int, meilleur: Note) -> str:
    """Pourquoi pas le vin qui irait le mieux à ce plat pris seul."""
    if not choix[i] or meilleur.points - choix[i].points <= 3:
        return ""
    ailleurs = [j for j, n in enumerate(choix) if j != i and n and n.vin["id"] == meilleur.vin["id"]]
    debut = f"{nom_court(meilleur.vin)} irait encore mieux ici, mais"
    if ailleurs:
        return f"{debut} je garde cette bouteille pour {table.services[ailleurs[0]].nom}."
    essai = (*choix[:i], meilleur, *choix[i + 1 :])
    if _differents(essai) > table.nombre:
        return f"{debut} ça ferait un vin de plus."
    suivant = next((j for j in range(i + 1, len(essai)) if essai[j]), i)
    couts = [
        a
        for j in sorted({i, suivant})
        for a in _placer(table, essai[:j], essai[j])
        if a not in _placer(table, choix[:j], choix[j])
    ]
    pire = min(couts, key=lambda a: a.points, default=None)
    return f"{debut} {pire.motif}." if pire else ""


def servir(
    m: menu.Menu,
    tous: list[dict],
    journal: list[dict],
    jour: date,
    convives: int,
    nombre: int | None = None,
    imposes: list[int] | None = None,
) -> tuple[Table, list[Etape]]:
    """Le repas complet. « imposes » : un id de vin par plat (0 = rien), choisis à l'écran."""
    services, demandes = m.services, menu.demandes(m)
    table = Table(services, convives, nombre or len(services), menu.principal(services))
    etapes = [Etape(s, _candidats(tous, s, d, journal, jour)) for s, d in zip(services, demandes, strict=True)]
    par_id = {w["id"]: w for w in tous if w["couleur"]}
    if imposes and len(imposes) == len(services) and all(i in par_id for i in imposes if i):
        en_stock = [w for w in tous if w["quantite"] > 0]
        choix = tuple(
            conseil.noter(par_id[i], d, en_stock, journal, jour) if i else None
            for i, d in zip(imposes, demandes, strict=True)
        )
    else:
        choix = composer(table, [e.candidats for e in etapes])
    for i, e in enumerate(etapes):
        e.note = choix[i]
        e.avis = _placer(table, choix[:i], choix[i]) if choix[i] else []
        e.regret = _regret(table, choix, i, e.candidats[0]) if e.candidats else ""
        reste = [n for n in e.candidats[:CANDIDATS] if not e.note or n.vin["id"] != e.note.vin["id"]]
        e.autres = sorted(reste, key=lambda n: -_total(table, (*choix[:i], n, *choix[i + 1 :])))[:3]
    return table, etapes


def sorties(table: Table, etapes: list[Etape]) -> list[tuple[dict, int, str]]:
    """(vin, bouteilles à ouvrir, plats servis), dans l'ordre du service, sans dépasser le stock."""
    verres, plats, par_id = Counter(), {}, {}
    for i, e in enumerate(etapes):
        if e.note:
            w = e.note.vin
            par_id[w["id"]] = w
            verres[w["id"]] += table.verres(i)
            plats.setdefault(w["id"], []).append(e.service.nom)
    return [
        (w, min(a_ouvrir(w, verres[k]), w["quantite"]), " et ".join(dict.fromkeys(plats[k]))) for k, w in par_id.items()
    ]


def preparer(w: dict, annee: int) -> tuple[int, str]:
    """(minutes d'avance, ce qu'il faut faire). La cave est supposée vers 14 °C."""
    dit = conseil.service(w, annee)
    if not (m := re.search(r"(\d+)\s°C\.\s*(.*)", dit)):
        return 0, ""
    degres, geste = int(m[1]), m[2]
    avance = 240 if "quelques heures" in geste else 60 if "une heure" in geste else 0
    froid, au_frais = (180, "Au frigo 3 h avant") if degres <= 9 else (90, "Au frigo 1 h 30 avant")
    if degres <= 13:
        return max(froid, avance), f"{au_frais}, pour la servir à {degres}\u00a0°C. {geste}".strip()
    return avance, f"{geste} À servir à {degres}\u00a0°C.".strip()


def bon_nombre(convives: int) -> int:
    """Combien de vins ouvrir sans noyer la table."""
    return max(1, convives * BEAUCOUP // VERRES)
