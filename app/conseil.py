"""Le conseiller : note chaque bouteille de la cave pour une demande, et sait dire pourquoi. Des règles, aucun hasard.

Chaque règle rend un Avis (points, motif, phrase) : la phrase affichée est donc toujours la vraie raison du classement.
"""

import math
from dataclasses import dataclass, field, replace
from datetime import date

from app import appellations, phrase
from app.garde import normaliser
from app.gouts import SEUIL

# Une bouteille d'appellation inconnue mais de couleur connue : force, tanin, acidité, sucre moyens de sa couleur.
MOYENNES = {
    "rouge": (3, 3, 3, 0),
    "blanc": (2, 0, 4, 0),
    "rosé": (2, 0, 3, 0),
    "bulles": (2, 0, 4, 0),
    "doux": (3, 0, 3, 4),
}
CONVAINCANT = 30  # points d'accord avec le plat en dessous desquels on le dit
PAR_BOUTEILLE = 3  # personnes, à deux verres chacune


@dataclass(frozen=True)
class Avis:
    points: float
    motif: str  # titre du groupe dans « Pourquoi pas une autre ? », quand l'avis est défavorable
    dit: str = ""


@dataclass
class Note:
    vin: dict
    accord: list[Avis] = field(default_factory=list)  # avec le plat
    autour: list[Avis] = field(default_factory=list)  # garde, prix, occasion, envies

    @property
    def points_accord(self) -> float:
        return sum(a.points for a in self.accord)

    @property
    def points(self) -> float:
        return self.points_accord + sum(a.points for a in self.autour)

    @property
    def raisons(self) -> list[str]:
        """Les trois meilleures raisons et toutes les réserves, celles-ci en tête si l'accord est mauvais."""
        avis = [a for a in self.accord + self.autour if a.dit]
        pour = sorted((a for a in avis if a.points > 0), key=lambda a: -a.points)[:3]
        contre = [a for a in avis if a.points <= 0]
        mauvais = self.accord and self.points_accord < CONVAINCANT
        return list(dict.fromkeys(a.dit for a in (contre + pour if mauvais else pour + contre)))

    @property
    def defaut(self) -> str:
        pire = min(self.accord + self.autour, key=lambda a: a.points, default=None)
        return pire.motif if pire and pire.points < 0 else "Moins indiquées, sans vrai défaut"


def structure(w: dict) -> tuple[int, int, int, int]:
    """(force, tanin, acidité, sucre), de 0 à 5."""
    if p := w["profil"]:
        return tuple(int(p[c]) for c in ("corps", "tanin", "acidite", "sucre"))
    return MOYENNES[w["couleur"]]


def accorder(w: dict, plat: phrase.Plat) -> list[Avis]:
    """Le vin face au plat. Ne regarde ni la garde ni le prix."""
    corps, tanin, acidite, sucre = structure(w)
    traits, nom = plat.traits, plat.nom
    avis = []

    def dire(points: float, motif: str, dit: str = "") -> None:
        avis.append(Avis(points, motif, dit))

    poids = plat.couleurs.get(w["couleur"], 0)
    if poids:
        dire(30 * poids, "Couleur moins indiquée")
    else:
        dire(-30, "Pas la bonne couleur", f"Ce n'est pas le type de vin que je servirais avec {nom}.")

    if w["profil"]:
        servis = [phrase.plats()[c] for morceau in w["profil"]["avec"].split(",") for c in phrase.lire_plats(morceau)]
        # Le gigot est de l'agneau : on remonte la lignée du plat, un accord éloigné compte moins.
        rangs = [(plat.lignee.index(s.cle), s) for s in servis if s.cle in plat.lignee]
        if rangs:
            rang, servi = min(rangs, key=lambda r: r[0])
            dit = "l'accord est un classique" if rang <= 1 else "ça va bien ensemble"
            dire(22 - 6 * rang, "", f"Un {w['connue']} avec {servi.nom} : {dit}.")

    ecart = corps - plat.force
    if ecart >= 2:
        dire(-8 * (ecart - 1), "Trop puissantes pour le plat", f"Elle est puissante et risque de couvrir {nom}.")
    elif ecart <= -2:
        dire(8 * (ecart + 1), "Trop légères pour le plat", f"Elle est légère : {nom} prendra le dessus.")
    else:
        dire(8 if ecart == 0 else 4, "", f"Ni trop légère ni trop puissante pour {nom}." if ecart == 0 else "")

    if "iode" in traits:
        if tanin >= 2:
            dire(-25, "Des tanins, mauvais avec l'iode", "Ses tanins prendraient un goût de métal avec l'iode.")
        elif acidite >= 4:
            dire(8, "", "Sa vivacité joue le rôle du citron.")
    if "saignant" in traits and tanin >= 3:
        dire(8, "", "Ses tanins s'assouplissent avec la viande.")
    if "gras" in traits and acidite >= 4:
        dire(7, "", "Son acidité allège le gras du plat.")
    if "creme" in traits:
        if tanin >= 3:
            dire(-12, "Des tanins, durs avec la crème", "Ses tanins durcissent avec la crème.")
        elif corps <= 2:
            dire(-6, "Trop légères pour la crème", "Elle est un peu mince pour un plat à la crème.")
        elif not tanin:
            dire(8, "", "Elle est assez ronde pour tenir tête à la crème.")
    if "epice" in traits:
        if tanin >= 4:
            dire(-14, "Des tanins, durs avec le piment", "Le piment durcit ses tanins.")
        elif 1 <= sucre <= 3:
            dire(10, "", "Sa pointe de douceur calme les épices.")
    if "acide" in traits:
        if acidite <= 2:
            dire(-10, "Trop molles pour un plat acide", "Elle manque de fraîcheur pour un plat aussi acide.")
        elif acidite >= 4:
            dire(6, "", "Elle est assez vive pour un plat acide.")
    if "amer" in traits and tanin >= 2:
        dire(-12, "Des tanins, amers avec ce plat", f"Ses tanins deviennent amers avec {nom}.")
    if "sel" in traits:
        if sucre >= 3:
            dire(12, "", "Son sucre répond au sel du fromage.")
        elif tanin >= 3:
            dire(-10, "Des tanins, durs avec le sel", "Le sel du fromage durcit ses tanins.")
    if "cacao" in traits and sucre >= 3 and tanin >= 2:
        dire(10, "", "Elle a la carrure et la douceur qu'il faut au chocolat.")
    if "sucre" in traits:
        if sucre >= 3 or (sucre == 2 and "fruits-rouges" in traits):  # un cabernet d'Anjou avec des fraises
            dire(12, "", "Elle est aussi douce que le dessert.")
        else:
            dire(-35, "Trop sèches pour un dessert", "Un dessert sucré rend un vin sec maigre et acide.")
    elif "doux-possible" in traits:
        if sucre >= 3:
            dire(10, "", f"Sa douceur est faite pour {nom}.")
    elif sucre == 2 and not traits & {"sel", "epice", "sucre-sale"}:
        dire(-8, "Un peu douces pour ce plat", "Elle garde une pointe de douceur, à toi de voir.")
    elif sucre >= 3 and not traits & {"sel", "sucre-sale"}:
        dire(-20, "Trop sucrées pour un plat salé", "Elle est trop sucrée pour un plat salé.")
    return avis


def _garder(w: dict, d: phrase.Demande) -> list[Avis]:
    """Est-ce le moment d'ouvrir cette bouteille ?"""
    estime = ", d'après son appellation" if w["estimee"] else ""
    double = 2 if d.urgent else 1
    match w["statut"]:
        case "Trop jeune":
            return [Avis(-35, "Trop jeunes", f"Elle est trop jeune : attends plutôt {w['garde_debut']}{estime}.")]
        case "Peut attendre":
            return [Avis(-15 if d.urgent else -3, "Peuvent attendre")]
        case "À point":
            return [Avis(8, "", f"Elle est à point{estime}.")]
        case "Fin d'apogée":
            return [
                Avis(12 * double, "", f"C'est le bon moment : elle est à boire avant fin {w['garde_fin']}{estime}.")
            ]
        case "À boire vite":
            return [Avis(15 * double, "", f"Elle n'attendra plus longtemps{estime}, autant en profiter.")]
        case "Passé":
            dit = f"Sa garde est dépassée depuis fin {w['garde_fin']} : goûte-la d'abord, avec une autre sous la main."
            return [Avis(-20 if d.occasion == "fete" else 0, "Garde dépassée", dit)]
    return []


def prix(w: dict) -> int | None:
    return w["valeur"] if w["valeur"] is not None else w["prix_achat"]


def _rang_prix(w: dict, vins: list[dict]) -> float | None:
    """0 = la moins chère de la cave, 1 = la plus chère. None s'il n'y a pas assez de prix pour comparer."""
    connus = [prix(v) for v in vins if prix(v) is not None]
    if prix(w) is None or len(connus) < 5:
        return None
    return sum(p < prix(w) for p in connus) / (len(connus) - 1)


def _occasion(w: dict, d: phrase.Demande, vins: list[dict]) -> list[Avis]:
    rang, avis = _rang_prix(w, vins), []
    if rang is not None:
        chere, sage = rang >= 0.75, rang <= 0.5
        if d.occasion in ("fete", "amoureux") and chere:
            avis.append(Avis(14, "", "C'est l'une des plus belles bouteilles de ta cave : l'occasion le mérite."))
        elif d.occasion == "fete" and sage:
            avis.append(Avis(-8, "Trop modestes pour l'occasion"))
        elif d.occasion in ("simple", "amis") and sage:
            avis.append(Avis(8, "", "Tu peux l'ouvrir sans arrière-pensée : elle fait partie des moins chères."))
        elif chere and not w["etoile"]:
            avis.append(Avis(-16 if d.occasion == "simple" else -6, "À garder pour une grande occasion"))
    if d.budget is not None and prix(w) is None:
        avis.append(Avis(-10, "Prix inconnu", "Je ne connais pas son prix : vérifie qu'elle entre dans ton budget."))
    besoin = bouteilles(d)
    if besoin > w["quantite"]:
        dit = f"Il en faudrait {besoin} pour {d.personnes}, et tu en as {w['quantite']}."
        avis.append(Avis(-6 * min(3, besoin - w["quantite"]), "Pas assez de bouteilles", dit))
    return avis


def _envie(w: dict, d: phrase.Demande) -> list[Avis]:
    corps, tanin, acidite, _ = structure(w)
    mesures = {
        "leger": (corps <= 2, corps >= 4, "légère", "Plus puissantes que demandé"),
        "corse": (corps >= 4, corps <= 2, "corsée", "Plus légères que demandé"),
        "vif": (acidite >= 4, acidite <= 2, "vive", "Moins vives que demandé"),
        "souple": (tanin <= 2, tanin >= 4, "souple", "Plus tanniques que demandé"),
    }
    if d.style not in mesures:
        return []
    oui, non, mot, motif = mesures[d.style]
    return [Avis(18, "", f"Elle est {mot}, comme tu veux.")] if oui else [Avis(-25, motif)] if non else []


def bouteilles(d: phrase.Demande) -> int:
    return math.ceil((d.personnes or 1) / PAR_BOUTEILLE)


def _souvenirs(w: dict, d: phrase.Demande, journal: list[dict], jour: date) -> list[Avis]:
    """Ce que le journal raconte : déjà bue sur ce plat, ou ouverte il y a peu."""
    sorties = [m for m in journal if m["wine_id"] == w["id"] and m["date"]]
    avis = []
    for m in sorties:
        deja = [p for p in phrase.lire_plats(m["commentaire"]) if p in d.plats]
        if deja:
            quand = f"{m['date'][8:]}/{m['date'][5:7]}/{m['date'][:4]}"
            avis.append(Avis(9, "", f"Tu l'as déjà bue avec {phrase.plats()[deja[0]].nom}, le {quand}."))
            break
    if sorties and (jour - date.fromisoformat(sorties[0]["date"])).days in range(10):
        avis.append(Avis(-5, "Bues il y a quelques jours"))
    return avis


def _dans_le_lieu(w: dict, lieu: str) -> bool:
    return normaliser(lieu) in (normaliser(w["region"]), normaliser(w["connue"]), normaliser(w["appellation"]))


def _gouts(w: dict) -> list[Avis]:
    """Ce que dit le carnet, posé par degustation.juger() ; rien tant qu'il n'y a pas assez de notes."""
    a = w.get("affinite")
    if not a or abs(a.ecart) < SEUIL:
        return []
    points = max(-16, min(16, 14 * a.ecart))  # moins qu'un accord classique : le plat décide d'abord
    if a.note is not None:
        dit = "Tu l'as déjà aimée." if points > 0 else "Tu l'as déjà goûtée, sans grand plaisir."
    elif points > 0:
        dit = f"D'après ton carnet, elle devrait te plaire{_traits(a.pour)}."
    else:
        dit = f"D'après ton carnet, c'est moins ton style{_traits(a.contre)}."
    return [Avis(points, "" if points > 0 else "Moins à ton goût", dit)]


def _traits(noms: list[str]) -> str:
    return " : " + ", ".join(n[0].lower() + n[1:] for n in noms) if noms else ""


def noter(w: dict, d: phrase.Demande, vins: list[dict], journal: list[dict], jour: date) -> Note:
    notes = [accorder(w, phrase.plats()[p]) for p in d.plats]
    # Un seul vin pour plusieurs plats : c'est le plat qu'il sert le moins bien qui décide.
    accord = min(notes, key=lambda avis: sum(a.points for a in avis), default=[])
    autour = _garder(w, d) + _occasion(w, d, vins) + _envie(w, d) + _souvenirs(w, d, journal, jour) + _gouts(w)
    if not w["profil"]:
        autour.append(Avis(-8, "Appellation inconnue", "Je ne connais pas son appellation : je me fie à sa couleur."))
    return Note(w, accord, autour)


def possibles(vins: list[dict], d: phrase.Demande) -> list[dict]:
    """En stock et conformes à ce qui a été demandé. Un vin étoilé n'est proposé que si on le demande."""
    return [
        w
        for w in vins
        if w["quantite"] > 0
        and w["couleur"]
        and bool(w["etoile"]) == d.etoile
        and (not d.couleurs or w["couleur"] in d.couleurs)
        and (d.budget is None or prix(w) is None or prix(w) <= d.budget)
        and (not d.lieu or _dans_le_lieu(w, d.lieu))
        and (not d.sauf_lieu or not _dans_le_lieu(w, d.sauf_lieu))
    ]


def classer(vins: list[dict], d: phrase.Demande, journal: list[dict], jour: date, choix: list[dict]) -> list[Note]:
    """Du meilleur conseil au moins bon parmi « choix » ; à égalité, la garde la plus courte d'abord."""
    en_stock = [w for w in vins if w["quantite"] > 0]
    notes = [noter(w, d, en_stock, journal, jour) for w in choix]
    return sorted(notes, key=lambda n: (-n.points, n.vin["garde_fin"] or 9999, n.vin["id"]))


def convaincant(n: Note, d: phrase.Demande) -> bool:
    return not d.plats or n.points_accord >= CONVAINCANT


def nommes(texte: str, vins: list[dict]) -> list[dict]:
    """Les vins de la cave cités par leur domaine : « quand ouvrir le Fictif ? »."""
    generiques = {"chateau", "domaine", "mas", "clos", "cave", "maison", "vignoble"}
    dits = f" {' '.join(phrase.mots(texte))} "
    trouves = []
    for w in vins:
        nom = [m for m in phrase.mots(w["domaine"]) if m not in generiques]
        if nom and len("".join(nom)) >= 4 and f" {' '.join(nom)} " in dits:
            trouves.append(w)
    annees = [w for w in trouves if w["millesime"] and str(w["millesime"]) in dits]
    return annees or trouves


def a_table(w: dict, nombre: int = 5) -> list[phrase.Plat]:
    """L'inverse : les plats qui vont le mieux à une bouteille, sans deux fois la même famille."""
    if not w["couleur"]:
        return []
    notes = [(sum(a.points for a in accorder(w, p)), p) for p in phrase.plats().values() if not p.preciser]
    choisis, familles = [], set()
    for points, p in sorted(notes, key=lambda n: (-n[0], n[1].cle)):
        if points >= CONVAINCANT and p.lignee[-1] not in familles:
            choisis.append(p)
            familles.add(p.lignee[-1])
    return choisis[:nombre]


def a_acheter(d: phrase.Demande, nombre: int = 3) -> list[tuple[str, dict]]:
    """Quand la cave n'a rien pour ce plat : (appellation, profil) à demander chez un caviste."""
    notes = []
    for p in appellations.profils().values():
        if d.couleurs and p["type"] not in d.couleurs:
            continue
        w = {"profil": p, "couleur": p["type"], "connue": p["exemple"]}
        grand = p["cle"].endswith("grand") and d.occasion != "fete"  # souvent cher : seulement pour une fête
        plats = [sum(a.points for a in accorder(w, phrase.plats()[c])) for c in d.plats]
        notes.append((min(plats, default=CONVAINCANT) - 20 * grand, p["exemple"], p))
    notes.sort(key=lambda n: -n[0])  # à égalité, l'ordre du fichier : la France d'abord
    trouves = [(nom, p) for points, nom, p in notes[:nombre] if points >= CONVAINCANT]
    # « Des huîtres avec un rouge » : aucun rouge ne va, autant dire ce qui irait.
    return trouves or (a_acheter(replace(d, couleurs=()), nombre) if d.couleurs else [])


def service(w: dict, annee: int) -> str:
    """Température, et carafe seulement si la bouteille est jeune ou si l'appellation le demande."""
    if not w["profil"]:
        return ""
    degres, _, consigne = w["profil"]["servir"].partition(", ")
    dit = f"Sers-la à {degres}."
    if consigne == "à carafer jeune":
        milieu = (int(w["profil"]["debut"]) + int(w["profil"]["fin"])) / 2
        jeune = w["millesime"] and annee - w["millesime"] <= milieu
        return (
            f"{dit} Passe-la en carafe une heure avant." if jeune else f"{dit} Ouvre-la une heure avant, sans carafe."
        )
    if consigne == "à carafer":
        return f"{dit} Passe-la en carafe une heure avant."
    return f"{dit} Ouvre-la quelques heures à l'avance." if consigne else dit
