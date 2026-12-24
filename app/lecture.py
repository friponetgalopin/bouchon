"""Lecture d'un tableur ou d'un CSV : formats français, en-têtes souples, diagnostic. N'écrit rien en base."""

import csv
import io
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app import appellations, casiers, degustation, garde, gouts, vins

COLONNES = {
    "cave": {
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "appellation": "Appellation",
        "region": "Région",
        "millesime": "Millésime",
        "quantite": "Quantité",
        "prix_achat": "Prix d'achat",
        "valeur": "Valeur actuelle",
        "date_achat": "Date d'achat",
        "garde_debut": "Garde (début)",
        "garde_fin": "Garde (fin)",
        "notes": "Notes",
        "etoile": "Exceptionnel",
        "couleur": "Couleur",
    },
    "journal": {
        "date": "Date",
        "mouvement": "Mouvement",
        "vin": "Vin",
        "millesime": "Millésime",
        "nombre": "Nombre de bouteilles",
        "commentaire": "Commentaire",
    },
    "carnet": {
        "date": "Date",
        "note": "Note",
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "millesime": "Millésime",
        "appellation": "Appellation",
        "region": "Région",
        "couleur": "Couleur",
        "garde_debut": "Garde (début)",
        "garde_fin": "Garde (fin)",
        "reproches": "Reproches",
        "plat": "Plat",
        "commentaire": "Commentaire",
    },
    # D'abord une ligne par casier, sans place ; puis une ligne par bouteille rangée, dans l'ordre du rangement.
    "casiers": {
        "nom": "Casier",
        "rangees": "Rangées",
        "colonnes": "Colonnes",
        "par_place": "Bouteilles par place",
        "place": "Place",
        "domaine": "Domaine",
        "cuvee": "Cuvée",
        "millesime": "Millésime",
    },
}
REPERES = {"cave": "domaine", "journal": "vin", "carnet": "note", "casiers": "nom"}  # sans elle, ce n'est pas l'onglet
VARIANTES = {
    "cave": {
        "annee": "millesime",
        "qte": "quantite",
        "prix achat": "prix_achat",
        "valeur": "valeur",
        "date achat": "date_achat",
        "garde debut": "garde_debut",
        "type": "couleur",
        "garde fin": "garde_fin",
    },
    "journal": {"mouvement (entree/sortie)": "mouvement", "bouteilles": "nombre", "annee": "millesime"},
    "carnet": {},
    "casiers": {},
}
CALCULEES = {"statut", "annees restantes", "jauge de garde", "valeur de la ligne"}
ORIGINE_TABLEUR = date(1899, 12, 30)
MAX_LIGNES = 20_000


class Illisible(ValueError):
    """Message destiné à l'utilisateur."""


# ——— valeurs ———


def _nombre(v) -> float | None:
    if isinstance(v, bool):
        raise Illisible(f"nombre illisible « {v} »")
    if v is None or isinstance(v, (int, float)):
        n = v
    else:
        s = re.sub(r"\s|€|EUR", "", str(v))  # \s couvre les espaces insécables et fines
        if s in ("", "-"):
            return None
        if "," in s:  # « 1.106,50 »
            s = s.replace(".", "").replace(",", ".")
        try:
            n = float(s)
        except ValueError:
            raise Illisible(f"nombre illisible « {v} »") from None
    if n is not None and (not math.isfinite(n) or abs(n) > 1e9):
        raise Illisible(f"nombre illisible « {v} »")
    return n


def lire_montant(v) -> int | None:
    """« 1 106,50 € » → 110650 (centimes)."""
    n = _nombre(v)
    return None if n is None else round(n * 100)


def lire_entier(v) -> int | None:
    n = _nombre(v)
    if n is not None and n != int(n):
        raise Illisible(f"nombre entier attendu, lu « {v} »")
    return None if n is None else int(n)


def lire_texte(v) -> str:
    return "" if v is None else str(v).strip()


def lire_date(v) -> str | None:
    """JJ/MM/AAAA, AAAA-MM-JJ, date native ou numéro de série du tableur → AAAA-MM-JJ."""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = lire_texte(v)
    if not s:
        return None
    if re.fullmatch(r"\d{4,6}(\.\d+)?", s):
        return (ORIGINE_TABLEUR + timedelta(days=int(float(s)))).isoformat()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    raise Illisible(f"date illisible « {s} »")


def _lire_mouvement(v) -> str:
    s = garde.normaliser(lire_texte(v))
    if s in ("", "entree", "sortie"):
        return {"entree": vins.ENTREE, "sortie": vins.SORTIE}.get(s, "")
    raise Illisible(f"mouvement inconnu « {v} »")


def _lire_couleur(v) -> str:
    s = lire_texte(v)
    if s and not appellations.lire_type(s):
        raise Illisible(f"type de vin inconnu « {s} »")
    return appellations.lire_type(s) or ""


def _lire_etoile(v) -> int:
    return int(garde.normaliser(lire_texte(v)) in ("oui", "x", "1", "vrai", "true"))


def _lire_note(v) -> int | None:
    """« Très bon » ou 4."""
    s = garde.normaliser(lire_texte(v))
    avis = {garde.normaliser(libelle): n for n, libelle in degustation.NOTES.items()}
    if s and s not in avis and s not in {str(n) for n in degustation.NOTES}:
        raise Illisible(f"note inconnue « {v} »")
    return None if not s else avis[s] if s in avis else int(s)


def _lire_reproches(v) -> str:
    """« Trop acide, Trop jeune » → les clés de gouts.REPROCHES."""
    cles = {garde.normaliser(libelle): cle for cle, (libelle, _) in gouts.REPROCHES.items()}
    mots = [m for mot in lire_texte(v).split(",") if (m := garde.normaliser(mot))]
    if inconnus := [m for m in mots if m not in cles]:
        raise Illisible(f"reproche inconnu « {inconnus[0]} »")
    return ",".join(cles[m] for m in mots)


def _lire_place(v) -> tuple[int, int] | None:
    """« B4 » → (2, 4)."""
    s = lire_texte(v).upper()
    if s and not re.fullmatch(r"[A-Z][0-9]{1,2}", s):
        raise Illisible(f"place illisible « {v} »")
    return (ord(s[0]) - 64, int(s[1:])) if s else None


LECTEURS = {
    "etoile": _lire_etoile,
    "couleur": _lire_couleur,
    "millesime": lire_entier,
    "quantite": lire_entier,
    "garde_debut": lire_entier,
    "garde_fin": lire_entier,
    "nombre": lire_entier,
    "prix_achat": lire_montant,
    "valeur": lire_montant,
    "date_achat": lire_date,
    "date": lire_date,
    "mouvement": _lire_mouvement,
    "note": _lire_note,
    "reproches": _lire_reproches,
    "place": _lire_place,
    **dict.fromkeys(casiers.LIMITES, lire_entier),
}


def lire_champ(champ: str, v):
    return LECTEURS.get(champ, lire_texte)(v)


# ——— fichiers ———


def lire_csv(octets: bytes) -> list[list]:
    """Virgule, point-virgule ou tabulation ; UTF-8 ou Windows (Excel français)."""
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("cp1252", errors="replace")
    entete = texte.split("\n", 1)[0]
    sep = max(",;\t", key=entete.count)
    return list(csv.reader(io.StringIO(texte, newline=""), delimiter=sep))


def lire_xlsx(octets: bytes) -> dict[str, list[list]]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(octets), data_only=True, read_only=True)
    try:
        return {
            ws.title: [list(r) for r in ws.iter_rows(values_only=True, max_row=MAX_LIGNES + 1, max_col=60)]
            for ws in wb.worksheets
        }
    finally:
        wb.close()


# ——— reconnaissance et analyse ———


def reconnaitre(entetes: list, table: str) -> tuple[dict[int, str], list[str]]:
    """({position: champ}, en-têtes ignorés). Les colonnes calculées sont écartées sans le signaler."""
    connus = {garde.normaliser(nom): champ for champ, nom in COLONNES[table].items()} | VARIANTES[table]
    trouves, ignores = {}, []
    for i, entete in enumerate(entetes):
        cle = garde.normaliser(lire_texte(entete)).replace("’", "'")
        cle = re.sub(r"\s*\(\s*", " (", re.sub(r"\s*\)", ")", cle)).strip()
        if cle in connus and connus[cle] not in trouves.values():
            trouves[i] = connus[cle]
        elif cle and cle not in CALCULEES:
            ignores.append(lire_texte(entete))
    return trouves, ignores


def deviner(lignes: list[list]) -> str:
    """« cave » ou « journal », d'après les en-têtes propres à chacun."""
    entetes = lignes[0] if lignes else []

    def score(table: str, propres: set[str]) -> int:
        return len(propres & set(reconnaitre(entetes, table)[0].values()))

    journal = score("journal", {"mouvement", "vin", "nombre", "commentaire"})
    cave = score("cave", {"domaine", "cuvee", "appellation", "quantite", "valeur", "garde_fin"})
    return "journal" if journal > cave else "cave"


@dataclass
class Analyse:
    table: str
    lignes: list[dict] = field(default_factory=list)
    reconnues: list[str] = field(default_factory=list)
    absentes: list[str] = field(default_factory=list)
    ignorees: list[str] = field(default_factory=list)
    illisibles: list[tuple[int, str, str]] = field(default_factory=list)  # (ligne, colonne, problème)
    sans_lien: list[tuple[int, str, str]] = field(default_factory=list)  # (ligne, vin, motif)


def analyser(brut: list[list], table: str, jour: date) -> Analyse:
    noms = COLONNES[table]
    positions, ignorees = reconnaitre(brut[0] if brut else [], table)
    champs = set(positions.values())
    if REPERES[table] not in champs:
        attendu = noms[REPERES[table]]
        raise Illisible(f"Aucune colonne « {attendu} » sur la première ligne : vérifie l'onglet ou le fichier choisi.")
    if len(brut) > MAX_LIGNES:
        raise Illisible(f"Ce fichier dépasse {MAX_LIGNES} lignes : découpe-le.")
    a = Analyse(
        table,
        reconnues=[nom for c, nom in noms.items() if c in champs],
        absentes=[nom for c, nom in noms.items() if c not in champs],
        ignorees=ignorees,
    )
    for numero, cellules in enumerate(brut[1:], start=2):
        valeurs = {c: cellules[i] if i < len(cellules) else None for i, c in positions.items()}
        if all(not lire_texte(v) for v in valeurs.values()):
            continue
        ligne = {"numero": numero}
        for c in noms:
            try:
                ligne[c] = lire_champ(c, valeurs.get(c))
            except Illisible as e:
                a.illisibles.append((numero, noms[c], str(e)))
                ligne[c] = lire_champ(c, None)
        if table == "cave":
            for c, message in vins.valider(ligne, jour).items():
                probleme = "domaine vide" if c == "domaine" else f"valeur refusée « {valeurs.get(c)} ». {message}"
                a.illisibles.append((numero, noms[c], probleme))
                if c != "domaine":
                    ligne[c] = None
            ligne["quantite"] = ligne["quantite"] or 0
        elif table == "carnet":
            if refus := _refus_note(ligne, jour):
                a.illisibles.append((numero, *refus))
                continue
        elif table == "journal" and ligne["nombre"] is not None and ligne["nombre"] < 1:
            a.illisibles.append((numero, noms["nombre"], f"au moins 1 attendu, lu « {ligne['nombre']} »"))
            ligne["nombre"] = None
        a.lignes.append(ligne)
    if table == "casiers":
        _verifier_casiers(a)
    return a


def _refus_note(ligne: dict, jour: date) -> tuple[str, str] | None:
    """(colonne, problème) si cette ligne du carnet ne peut pas être reprise."""
    m = ligne["millesime"]
    if ligne["note"] is None:
        return "Note", "note absente ou illisible, ligne non reprise"
    if not ligne["date"] or not "1900" <= ligne["date"] <= jour.isoformat():
        return "Date", "jour passé attendu, ligne non reprise"
    if not ligne["domaine"] and not ligne["appellation"]:
        return "Domaine", "ni domaine ni appellation, ligne non reprise"
    if m is not None and not 1900 <= m <= jour.year + 1:
        return "Millésime", f"année refusée « {m} », ligne non reprise"
    if any(not 1900 <= ligne[c] <= 2200 for c in ("garde_debut", "garde_fin") if ligne[c] is not None):
        return "Garde (début)", "années de 1900 à 2200 attendues, ligne non reprise"
    return None


def _verifier_casiers(a: Analyse) -> None:
    """Ne garde que des casiers valides et des bouteilles qui y tiennent : les mêmes règles que sur la page Casiers."""
    connus, prises, gardees = {}, Counter(), []
    for ligne in a.lignes:
        cle, place = garde.normaliser(ligne["nom"]), ligne["place"]
        casier = connus.get(cle)
        if not ligne["domaine"] and not place:
            erreurs = casiers.refus(ligne, set(connus))
            if len(connus) >= casiers.MAX_CASIERS:
                erreurs = {"nom": f"{casiers.MAX_CASIERS} casiers au plus."}
            for c, message in erreurs.items():
                a.illisibles.append((ligne["numero"], COLONNES["casiers"][c], message))
            if erreurs:
                continue
            connus[cle] = ligne
        elif not casier:
            a.illisibles.append((ligne["numero"], "Casier", f"casier inconnu « {ligne['nom']} »"))
            continue
        elif not place or not (1 <= place[0] <= casier["rangees"] and 1 <= place[1] <= casier["colonnes"]):
            a.illisibles.append((ligne["numero"], "Place", "cette place n'existe pas dans le casier"))
            continue
        elif prises[cle, place] >= casier["par_place"]:
            a.illisibles.append((ligne["numero"], "Place", "place déjà pleine"))
            continue
        else:
            prises[cle, place] += 1
        gardees.append(ligne)
    a.lignes = gardees
