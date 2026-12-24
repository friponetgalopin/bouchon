"""Calculs sans base ni HTTP : statut de garde, jauge, clés de comparaison, formats français.

La date du jour est toujours un paramètre, pour des tests stables.
"""

import math
import unicodedata
from datetime import date, datetime

from app import config

# Ordre logique, repris partout (filtres, tableaux, graphiques) ; la valeur est le suffixe de classe CSS.
STATUTS = {
    "Passé": "passe",
    "À boire vite": "vite",
    "Fin d'apogée": "fin",
    "À point": "point",
    "Peut attendre": "attendre",
    "Trop jeune": "jeune",
}
SANS_STATUT = "Garde non renseignée"
URGENTS = ("Passé", "À boire vite")


def today() -> date:
    return date.fromisoformat(config.DATE) if config.DATE else datetime.now(config.TZ).date()


def statut(debut: int | None, fin: int | None, annee: int) -> str:
    """Les règles s'appliquent dans cet ordre exact (cahier des charges §4.2)."""
    if fin is None:
        return SANS_STATUT
    if debut is not None and annee < debut:
        return "Trop jeune"
    if annee > fin:
        return "Passé"
    reste = fin - annee
    if reste <= 1:
        return "À boire vite"
    if reste <= 3:
        return "Fin d'apogée"
    if reste <= 6:
        return "À point"
    return "Peut attendre"


def jauge(debut: int | None, fin: int | None, jour: date) -> int | None:
    """Part de la garde écoulée, en crans de 0 à 10."""
    if debut is None or fin is None:
        return None
    start = date(debut, 1, 1)
    total = (date(fin, 12, 31) - start).days
    if total <= 0:
        return 10
    ratio = min(1.0, max(0.0, (jour - start).days / total))
    # round() de Python arrondit 2,5 à 2 ; le tableur arrondit à 3. 1e-9 absorbe les erreurs de flottants.
    return math.floor(ratio * 10 + 0.5 + 1e-9)


def phrase(statut: str, debut: int | None, fin: int | None, estimee: bool = False) -> str:
    """La ligne de la liste : jusqu'à quand boire ce vin."""
    if estimee:
        dite = "À boire sans tarder" if statut in URGENTS else phrase(statut, debut, fin)
        return f"{dite}, estimation"
    if fin is None:
        return "Garde à renseigner"
    if statut == "Trop jeune":
        return f"Pas avant {debut}"
    return f"Garde terminée en {fin}" if statut == "Passé" else f"À boire avant fin {fin}"


def normaliser(s: str) -> str:
    """Clé de comparaison : sans accents, sans casse, sans espaces en trop."""
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).casefold().split())


def cle_vin(domaine: str, cuvee: str, millesime: int | None) -> tuple:
    return normaliser(domaine), normaliser(cuvee), millesime


def libelle(domaine: str, cuvee: str) -> str:
    """Format du journal : « Domaine – Cuvée », ou le domaine seul."""
    return f"{domaine} – {cuvee}" if cuvee else domaine


def euros(centimes: int | None, decimales: bool = False) -> str:
    """110600 → « 1 106 € ». decimales=True (valeurs unitaires) : « 12,50 € », mais « 12 € » si c'est rond."""
    if centimes is None:
        return ""
    if decimales and centimes % 100:
        entier, reste = centimes // 100, f",{centimes % 100:02d}"
    else:
        entier, reste = (centimes + 50) // 100, ""
    return f"{entier:,}".replace(",", "\u202f") + reste + "\u00a0€"
