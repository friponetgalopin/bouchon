"""Les goûts d'une personne, déduits de ses notes par des moyennes. Ni base ni HTTP ici.

1. Un vin est décrit par ses traits : type, cépages, goût, région, maturité (lus dans l'appellation et la garde).
2. L'effet d'un trait est l'écart entre les notes des vins qui le portent et le niveau habituel de la personne,
   ramené vers zéro quand il y a peu de vins : une seule bouteille ne fait pas un goût.
3. Un vin jamais noté est jugé sur la moyenne des effets de ses traits.
"""

import re
from dataclasses import dataclass, field
from functools import cache

from app import appellations, garde

MIN_VINS = 4  # en dessous, aucun goût n'est annoncé
SEUIL = 0.25  # écart, en points de note, à partir duquel on parle de préférence
PRUDENCE = 1.5  # nombre de vins « neutres » ajoutés à chaque trait
MALUS = 1.5  # points retirés au trait que la personne reproche au vin
# Part de chaque famille quand on juge un vin jamais goûté.
POIDS = {"Goût": 3, "Cépages": 2, "Type": 1, "Régions": 1, "Maturité": 1}

# trait: (libellé, suite de « les vins… », mots cherchés dans la colonne « gout » de profils.csv)
SAVEURS = {
    "leger": ("Léger et souple", "légers et souples", "leger|souple|tendre|tendres"),
    "puissant": ("Puissant et tannique", "puissants et tanniques", "puissant|tannique|dense|structure|charpente|riche"),
    "rond": ("Ample et rond", "amples et ronds", "ample|rond|veloute|genereux|chaleureux|soyeux"),
    "vif": ("Vif et frais", "vifs et frais", "vif|vives|frais|tendu|droit"),
    "doux": ("Doux", "doux", "doux|liquoreux"),
    "rouges": ("Fruits rouges", "aux fruits rouges", "fruits rouges|cerise|framboise|fraise"),
    "noirs": ("Fruits noirs", "aux fruits noirs", "fruits noirs|cassis|mure|prune"),
    "agrumes": ("Agrumes", "aux agrumes", "agrumes|citron"),
    "blancs": (
        "Fruits blancs et exotiques",
        "aux fruits blancs ou exotiques",
        "fruits blancs|pomme|peche|abricot|ananas|fruits exotiques|coing|raisin",
    ),
    "fleurs": ("Fleurs", "floraux", "fleur|fleurs|violette|rose"),
    "epices": ("Épices et garrigue", "épicés", "epice|epices|poivre|garrigue|herbes|reglisse|maquis|curry|fenouil"),
    "boise": ("Boisé", "boisés", "boise|vanille|cedre|beurre|brioche"),
    "mineral": ("Pierre et iode", "minéraux", "pierre|silex|iode"),
    "evolue": (
        "Noix, miel et cuir",
        "aux notes de noix, de miel ou de cuir",
        "noix|noisette|miel|amande|cuir|truffe|sous-bois|cacao|caramel|figue",
    ),
}
MATURITES = {
    "jeune": ("Bu jeune", "Tu les préfères jeunes."),
    "point": ("Bu au milieu de sa garde", "Tu les préfères au milieu de leur garde."),
    "mur": ("Bu en fin de garde", "Tu les préfères en fin de garde."),
}
TYPES_AUX = {
    "rouge": "aux rouges",
    "blanc": "aux blancs",
    "rosé": "aux rosés",
    "bulles": "aux bulles",
    "doux": "aux vins doux",
}
REPROCHES = {  # clé: (libellé, trait visé)
    "tannique": ("Trop tannique", ("Goût", "puissant")),
    "acide": ("Trop acide", ("Goût", "vif")),
    "boise": ("Trop boisé", ("Goût", "boise")),
    "puissant": ("Trop puissant", ("Goût", "puissant")),
    "leger": ("Trop léger", ("Goût", "leger")),
    "sucre": ("Trop sucré", ("Goût", "doux")),
    "jeune": ("Trop jeune", ("Maturité", "jeune")),
    "vieux": ("Trop vieux", ("Maturité", "mur")),
}

Trait = tuple[str, str]  # (famille, clé)


@dataclass(frozen=True)
class Effet:
    famille: str
    cle: str
    libelle: str
    moyenne: float  # note moyenne, sur 5, des vins qui portent ce trait
    vins: int
    ecart: float  # par rapport au niveau habituel, prudence comprise

    @property
    def net(self) -> bool:
        return self.vins >= 2 and abs(self.ecart) >= SEUIL


@dataclass(frozen=True)
class Gouts:
    vins: int = 0  # vins différents notés, bouteilles abîmées exclues
    moyenne: float = 0.0
    niveau: float = 3.0  # moyenne tirée vers « Bon » tant qu'il y a peu de notes
    effets: dict[Trait, Effet] = field(default_factory=dict)
    notes: dict[tuple, float] = field(default_factory=dict)  # garde.cle_vin → note moyenne de ce vin

    @property
    def fiable(self) -> bool:
        return self.vins >= MIN_VINS

    def nets(self, sens: int, *familles: str) -> list[Effet]:
        """Préférences (sens=1) ou réserves (sens=-1), la plus marquée d'abord."""
        choisis = [e for e in self.effets.values() if e.net and e.ecart * sens > 0]
        return sorted((e for e in choisis if not familles or e.famille in familles), key=lambda e: -abs(e.ecart))


@dataclass(frozen=True)
class Affinite:
    ecart: float  # points au-dessus ou au-dessous du niveau habituel
    pour: list[str]
    contre: list[str]
    note: float | None  # la note déjà donnée à ce vin, s'il y en a une
    nouveau: bool  # aucun de ses cépages n'a encore été goûté

    @property
    def verdict(self) -> str:
        if self.ecart >= SEUIL:
            return "Devrait te plaire"
        return "Moins ton style" if self.ecart <= -SEUIL else "Dans ta moyenne"


@cache
def saveurs(texte: str) -> tuple[str, ...]:
    """« Léger, fraise et bonbon » → ("leger", "rouges")."""
    texte = garde.normaliser(texte).replace("raisin frais", "raisin")
    return tuple(cle for cle, (_, _, mots) in SAVEURS.items() if re.search(rf"\b({mots})\b", texte))


@cache
def cepages(texte: str) -> tuple[str, ...]:
    noms = (c.strip().replace("grenache noir", "grenache") for c in texte.split(","))
    return tuple(c for c in noms if c and not c.startswith("cépages"))  # « cépages locaux » ne dit rien


def maturite(debut: int | None, fin: int | None, annee: int) -> str | None:
    if debut is None or fin is None:
        return None
    if annee < debut + (fin - debut) / 3:
        return "jeune"
    return "mur" if annee > fin - (fin - debut) / 4 else "point"


def traits(w: dict, annee: int | None = None) -> dict[Trait, float]:
    """Les traits d'un vin complété par appellations.completer(), avec leur poids dans la famille."""
    trouves: dict[Trait, float] = {}
    if w["couleur"]:
        trouves["Type", w["couleur"]] = 1
    if w["region"]:
        trouves["Régions", w["region"]] = 1
    if w["profil"]:
        for rang, c in enumerate(cepages(w["profil"]["cepages"])):
            trouves["Cépages", c] = 1 / (rang + 1)  # le premier cité domine l'assemblage
        for s in saveurs(w["profil"]["gout"]):
            trouves["Goût", s] = 1
    if annee and (m := maturite(w["garde_debut"], w["garde_fin"], annee)):
        trouves["Maturité", m] = 1
    return trouves


def libelle(trait: Trait) -> str:
    famille, cle = trait
    if famille == "Goût":
        return SAVEURS[cle][0]
    if famille == "Maturité":
        return MATURITES[cle][0]
    return cle[:1].upper() + cle[1:]


def _cle(d: dict) -> tuple:
    return (*garde.cle_vin(d["domaine"], d["cuvee"], d["millesime"]), garde.normaliser(d["appellation"]))


def calculer(degustations: list[dict]) -> Gouts:
    """Les goûts tirés des dégustations. Un vin bu dix fois compte une fois, à sa note moyenne."""
    par_vin: dict[tuple, list[dict]] = {}
    for d in degustations:
        if d["note"]:  # 0 : bouteille abîmée, elle ne dit rien des goûts
            par_vin.setdefault(_cle(d), []).append(d)
    if not par_vin:
        return Gouts()
    notes = {cle: sum(d["note"] for d in ds) / len(ds) for cle, ds in par_vin.items()}
    niveau = (sum(notes.values()) + 2 * 3) / (len(notes) + 2)
    mesures: dict[Trait, list[tuple[float, float]]] = {}  # trait → (poids, note) par vin
    for ds in par_vin.values():
        du_vin: dict[Trait, list[tuple[float, float]]] = {}
        for d in ds:
            vus = {t: (p, d["note"]) for t, p in traits(d, int(d["date"][:4])).items()}
            for r in d["reproches"]:
                vus[REPROCHES[r][1]] = (1, max(1, d["note"] - MALUS))
            for t, mesure in vus.items():
                du_vin.setdefault(t, []).append(mesure)
        for t, m in du_vin.items():
            mesures.setdefault(t, []).append((max(p for p, _ in m), sum(n for _, n in m) / len(m)))
    effets = {}
    for t, m in mesures.items():
        poids = sum(p for p, _ in m)
        ecart = sum(p * (n - niveau) for p, n in m) / (poids + PRUDENCE)
        effets[t] = Effet(*t, libelle(t), sum(p * n for p, n in m) / poids, len(m), ecart)
    return Gouts(len(notes), sum(notes.values()) / len(notes), niveau, effets, notes)


def affinite(g: Gouts, w: dict, annee: int | None = None) -> Affinite | None:
    """Ce que les goûts disent d'un vin. None : pas assez de notes, ou rien de connu sur ce vin."""
    note = g.notes.get(_cle(w))
    du_vin = traits(w, annee)
    if not g.fiable or (note is None and not any(t in g.effets for t in du_vin if t[0] == "Goût")):
        return None
    total = somme = 0.0
    apports = []
    for famille, part in POIDS.items():
        portes = {t: p for t, p in du_vin.items() if t[0] == famille}
        if not portes:
            continue
        total += part
        for t, p in portes.items():
            if effet := g.effets.get(t):
                apport = part * p / sum(portes.values()) * effet.ecart
                somme += apport
                if effet.net and famille != "Maturité":  # compte dans l'écart, mais ne décrit pas le vin
                    apports.append((apport, effet.libelle))
    apports.sort()
    ses_cepages = [t for t in du_vin if t[0] == "Cépages"]
    return Affinite(
        ecart=somme / total if note is None else note - g.niveau,
        pour=[nom for a, nom in reversed(apports) if a > 0][:3],
        contre=[nom for a, nom in apports if a < 0][:2],
        note=note,
        nouveau=note is None and bool(ses_cepages) and not any(t in g.effets for t in ses_cepages),
    )


def surprise(degustations: list[dict], d: dict) -> str:
    """Ce que les autres vins laissaient attendre, quand la note donnée le contredit nettement."""
    if not d["note"]:
        return ""
    sans = calculer([x for x in degustations if _cle(x) != _cle(d)])
    a = affinite(sans, d, int(d["date"][:4]))
    ecart = d["note"] - sans.niveau
    if not a or a.verdict == "Dans ta moyenne" or a.ecart * ecart > 0 or abs(ecart) < 1:
        return ""
    return "Bonne surprise : pas ton style d'habitude" if ecart > 0 else "Déception : c'est pourtant ton style"


def _liste(mots: list[str]) -> str:
    return " et ".join([", ".join(mots[:-1]), mots[-1]] if len(mots) > 1 else mots)


def portrait(g: Gouts) -> list[str]:
    """Les goûts en quelques phrases. Vide tant que rien ne se dégage."""
    if not g.fiable:
        return []
    phrases = []
    if aimes := g.nets(1, "Goût")[:3]:
        phrases.append(f"Tu aimes les vins {', '.join(SAVEURS[e.cle][1] for e in aimes)}.")
    if noms := [e.cle for e in g.nets(1, "Cépages")[:3]]:
        phrases.append(f"{_liste(noms).capitalize()} te réussi{'ssen' if len(noms) > 1 else ''}t.")
    if moins := g.nets(-1, "Goût")[:2]:
        phrases.append(f"Tu accroches moins aux vins {', ou '.join(SAVEURS[e.cle][1] for e in moins)}.")
    if types := g.nets(1, "Type")[:1]:
        phrases.append(f"Tes meilleures notes vont {TYPES_AUX[types[0].cle]}.")
    if ages := g.nets(1, "Maturité")[:1]:
        phrases.append(MATURITES[ages[0].cle][1])
    return phrases


# ——— conseils tirés des goûts ———


def pour_la_cave(g: Gouts, vins_: list[dict], annee: int) -> dict[str, list[tuple[dict, Affinite]]]:
    """Bouteilles en stock et prêtes à boire : celles à ouvrir pour soi, une à découvrir, celles à partager.

    Un vin étoilé n'est jamais proposé (décision du projet), un vin trop jeune non plus.
    """
    prets = [w for w in vins_ if w["quantite"] > 0 and not w["etoile"] and w["statut"] != "Trop jeune"]
    juges = [(w, a) for w in prets if (a := affinite(g, w, annee))]
    juges.sort(key=lambda j: -j[1].ecart)
    pour_toi = [j for j in juges if j[1].ecart >= SEUIL and not j[1].nouveau][:3]
    return {
        "Pour toi": pour_toi,
        "Pour découvrir": [j for j in juges if j[1].nouveau and j[1].ecart > -SEUIL][:1],
        "Plutôt pour tes invités": [j for j in reversed(juges) if j[1].ecart <= -SEUIL][:2],
    }


@cache
def _candidats() -> list[dict]:
    """Chaque appellation connue, dans chacun de ses types, comme un vin sans domaine ni millésime."""
    vide = {"domaine": "", "cuvee": "", "region": "", "millesime": None, "garde_debut": None, "garde_fin": None}
    trouves = []
    for nom in appellations.noms():
        if nom.startswith("IGP"):  # trop large pour promettre un style
            continue
        for type_ in appellations.trouver(nom).profils:
            w = vide | {"appellation": nom, "couleur": type_}
            trouves.append(w | appellations.completer(w))
    return trouves


def a_essayer(g: Gouts, connues: set[str], nombre: int = 4) -> list[tuple[dict, Affinite]]:
    """Appellations jamais notées ni en cave qui ressemblent aux vins aimés : une par région et par cépage principal."""
    juges = [(w, a) for w in _candidats() if w["connue"] not in connues and (a := affinite(g, w))]
    juges.sort(key=lambda j: -j[1].ecart)
    choisis, deja = [], set()
    for w, a in juges:
        principal = (cepages(w["profil"]["cepages"]) or ("",))[0]
        if a.ecart < SEUIL or len(choisis) == nombre:
            break
        if a.pour and not {w["region"], principal} & deja:
            choisis.append((w, a))
            deja |= {w["region"], principal}
    return choisis
