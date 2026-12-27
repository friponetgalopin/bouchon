"""Les vins d'une cave et leurs mouvements. Chaque fonction reçoit cellar_id et filtre dessus."""

import sqlite3
from collections import Counter
from datetime import date

from app import appellations, casiers, db, garde

CHAMPS = (
    "domaine",
    "cuvee",
    "appellation",
    "region",
    "couleur",
    "millesime",
    "quantite",
    "prix_achat",
    "valeur",
    "date_achat",
    "garde_debut",
    "garde_fin",
    "notes",
)
CHERCHES = ("domaine", "cuvee", "appellation", "region", "couleur", "notes")
REGIONS = ("Bordeaux", "Languedoc", "Roussillon")
A_RANGER = "À ranger"
TRIS = {
    "garde": "À boire d'abord",
    "domaine": "Domaine",
    "millesime": "Millésime",
    "region": "Région",
    "casier": "Casier",
    "valeur": "Valeur",
}
# Les six stades de garde en groupes, du plus pressé au moins pressé : les titres de la liste et le filtre « Garde ».
URGENCES = {
    "À ouvrir maintenant": garde.URGENTS,
    "Prêtes à boire": ("Fin d'apogée", "À point"),
    "À laisser dormir": ("Peut attendre", "Trop jeune"),
    "Garde à renseigner": (garde.SANS_STATUT,),
}
ENTREE, SORTIE = "entrée", "sortie"


class MouvementRefuse(ValueError):
    """Message destiné à l'utilisateur."""


def enrichir(row: sqlite3.Row, jour: date) -> dict:
    """Ajoute à une ligne tout ce qui se calcule et ne se saisit jamais."""
    w = dict(row)
    w |= appellations.completer(w)
    debut, fin = w["garde_debut"], w["garde_fin"]
    w["statut"] = garde.statut(debut, fin, jour.year)
    if w["estimee"] and w["statut"] == "Passé":
        w["statut"] = "À boire vite"  # une estimation ne déclare jamais un vin perdu
    w["classe"] = garde.STATUTS.get(w["statut"], "sans")
    w["reste"] = None if fin is None else fin - jour.year
    w["jauge"] = garde.jauge(debut, fin, jour)
    w["phrase"] = garde.phrase(w["statut"], debut, fin, w["estimee"])
    w["total"] = w["quantite"] * (w["valeur"] or 0)
    return w


def tous(conn: sqlite3.Connection, cellar_id: int, jour: date) -> list[dict]:
    """Par domaine, puis années restantes décroissantes (garde non renseignée en dernier)."""
    rows = conn.execute("SELECT * FROM wine WHERE cellar_id = ? ORDER BY id", (cellar_id,))
    return sorted(
        (enrichir(r, jour) for r in rows),
        key=lambda w: (garde.normaliser(w["domaine"]), w["reste"] is None, -(w["reste"] or 0)),
    )


def un(conn: sqlite3.Connection, cellar_id: int, wine_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM wine WHERE id = ? AND cellar_id = ?", (wine_id, cellar_id)).fetchone()


def filtrer(
    vins: list[dict],
    q: str = "",
    regions=(),
    statuts=(),
    appellations=(),
    domaines=(),
    couleurs=(),
    racks=(),
    decennies=(),
    etoile: bool = False,
    masquer: bool = True,
) -> list[dict]:
    """Un filtre vide ne filtre pas ; deux valeurs d'un même filtre s'ajoutent, deux filtres se croisent.

    racks : des noms de casiers, ou A_RANGER ; les vins sont alors passés par casiers.situer().
    """
    mots = garde.normaliser(q).split()

    def garder(w: dict) -> bool:
        texte = garde.normaliser(
            " ".join([*(w[c] for c in CHERCHES), str(w["millesime"] or ""), (w["profil"] or {}).get("cepages", "")])
        )
        return (
            (not regions or w["region"] in regions)
            and (not statuts or w["statut"] in statuts)
            and (not appellations or w["appellation"] in appellations)
            and (not couleurs or w["couleur"] in couleurs)
            and (not domaines or w["domaine"] in domaines)
            and (not racks or any(p["nom"] in racks for p in w["places"]) or (A_RANGER in racks and w["a_ranger"] > 0))
            and (not decennies or decennie(w) in decennies)
            and (not etoile or w["etoile"])
            and (not masquer or w["quantite"] > 0)
            and all(mot in texte for mot in mots)
        )

    return [w for w in vins if garder(w)]


def decennie(w: dict) -> str:
    return f"Années {w['millesime'] // 10 * 10}" if w["millesime"] else "Sans millésime"


def prioritaires(vins: list[dict]) -> list[dict]:
    """En stock et à ouvrir d'abord, la garde la plus ancienne en tête. Un vin étoilé n'est jamais proposé."""
    urgents = [w for w in vins if w["quantite"] > 0 and w["statut"] in garde.URGENTS and not w["etoile"]]
    return sorted(urgents, key=lambda w: w["garde_fin"])


def par_urgence(vins: list[dict]) -> list[tuple[str, list[dict]]]:
    """La cave en groupes, du plus pressé au moins pressé. Les groupes vides sont omis."""
    en_stock = [w for w in vins if w["quantite"] > 0]
    ranges = [
        (titre, sorted((w for w in en_stock if w["statut"] in statuts), key=lambda w: w["garde_fin"] or 0))
        for titre, statuts in URGENCES.items()
    ]
    ranges.append(("Épuisées", [w for w in vins if w["quantite"] == 0]))
    return [(titre, groupe) for titre, groupe in ranges if groupe]


def grouper(vins: list[dict], tri: str) -> list[tuple[str, list[dict]]]:
    """Toute la liste dans l'ordre choisi (TRIS), en groupes titrés. Un tri inconnu vaut « À boire d'abord »."""
    if tri == "garde" or tri not in TRIS:
        return par_urgence(vins)
    en_stock, epuises = [w for w in vins if w["quantite"] > 0], [w for w in vins if w["quantite"] == 0]
    if tri == "casier":
        groupes = _par_casier(en_stock)
    elif tri == "domaine":
        groupes = [("De A à Z", sorted(en_stock, key=_alphabetique))]
    elif tri == "valeur":
        groupes = [("Valeur de la bouteille", sorted(en_stock, key=lambda w: -(w["valeur"] or 0)))]
    else:
        par_valeur: dict = {}
        for w in en_stock:
            par_valeur.setdefault(w[tri], []).append(w)
        connus = sorted((v for v in par_valeur if v), key=lambda v: garde.normaliser(str(v)))
        groupes = [(str(v), par_valeur[v]) for v in connus]
        groupes.append((f"{TRIS[tri]} à renseigner", [w for v, g in par_valeur.items() if not v for w in g]))
    return [(titre, groupe) for titre, groupe in (*groupes, ("Épuisées", epuises)) if groupe]


def _alphabetique(w: dict) -> tuple:
    return garde.normaliser(w["domaine"]), garde.normaliser(w["cuvee"]), w["millesime"] or 0


def _par_casier(vins: list[dict]) -> list[tuple[str, list[dict]]]:
    """Un vin réparti dans deux casiers est dans les deux groupes, avec ses bouteilles de chacun."""
    groupes: dict[str, list[dict]] = {}
    reste = []
    for w in vins:
        comptes = Counter(p["nom"] for p in w["places"])
        for nom, n in comptes.items():
            ici = casiers.dire([p for p in w["places"] if p["nom"] == nom]).removeprefix(nom + " ")
            groupes.setdefault(nom, []).append(w | {"quantite": n, "total": n * (w["valeur"] or 0), "ici": ici})
        if n := w["quantite"] - comptes.total():
            reste.append(w | {"quantite": n, "total": n * (w["valeur"] or 0)})
    return [*sorted(groupes.items(), key=lambda g: garde.normaliser(g[0])), (A_RANGER, reste)]


def valeurs(vins: list[dict], champ: str, defaut=()) -> list[str]:
    """Valeurs déjà utilisées, pour les listes de choix."""
    return sorted({w[champ] for w in vins if w[champ]} | set(defaut), key=garde.normaliser)


def valider(ligne: dict, jour: date) -> dict[str, str]:
    """Erreurs bloquantes, par champ."""
    erreurs = {}
    if not ligne["domaine"]:
        erreurs["domaine"] = "Domaine à indiquer."
    m, debut, fin = ligne["millesime"], ligne["garde_debut"], ligne["garde_fin"]
    if m is not None and not 1900 <= m <= jour.year + 1:
        erreurs["millesime"] = f"Année de 1900 à {jour.year + 1} attendue."
    for champ, annee in (("garde_debut", debut), ("garde_fin", fin)):
        if annee is not None and not 1900 <= annee <= 2200:
            erreurs[champ] = "Année de 1900 à 2200 attendue."
    if debut is not None and fin is not None and fin < debut:
        erreurs.setdefault("garde_fin", f"Fin de garde à partir de {debut}.")
    for champ in ("quantite", "prix_achat", "valeur"):
        if (ligne[champ] or 0) < 0:
            erreurs[champ] = "Nombre positif attendu, ou rien."
    return erreurs


def doublon(conn: sqlite3.Connection, cellar_id: int, ligne: dict, sauf: int | None = None) -> bool:
    cle = garde.cle_vin(ligne["domaine"], ligne["cuvee"], ligne["millesime"])
    rows = conn.execute("SELECT id, domaine, cuvee, millesime FROM wine WHERE cellar_id = ?", (cellar_id,))
    return any(r["id"] != sauf and garde.cle_vin(r["domaine"], r["cuvee"], r["millesime"]) == cle for r in rows)


def ajouter(conn: sqlite3.Connection, cellar_id: int, ligne: dict) -> int:
    marks = ", ".join("?" * (len(CHAMPS) + 2))
    values = [*(ligne[c] for c in CHAMPS), ligne.get("etoile") or 0]  # absent du formulaire, présent à l'import
    return conn.execute(
        f"INSERT INTO wine(cellar_id, {', '.join(CHAMPS)}, etoile) VALUES ({marks})", (cellar_id, *values)
    ).lastrowid


def modifier(conn: sqlite3.Connection, cellar_id: int, wine_id: int, ligne: dict) -> None:
    sets = ", ".join(f"{c} = ?" for c in CHAMPS)
    with db.transaction(conn):
        conn.execute(
            f"UPDATE wine SET {sets} WHERE id = ? AND cellar_id = ?", (*[ligne[c] for c in CHAMPS], wine_id, cellar_id)
        )
        casiers.ajuster(conn, wine_id)


def etoiler(conn: sqlite3.Connection, cellar_id: int, wine_id: int, etoile: bool) -> None:
    conn.execute("UPDATE wine SET etoile = ? WHERE id = ? AND cellar_id = ?", (int(etoile), wine_id, cellar_id))


def typer(conn: sqlite3.Connection, cellar_id: int, wine_id: int, couleur: str) -> None:
    conn.execute("UPDATE wine SET couleur = ? WHERE id = ? AND cellar_id = ?", (couleur, wine_id, cellar_id))


def supprimer(conn: sqlite3.Connection, cellar_id: int, wine_id: int) -> None:
    """Les mouvements restent : leur wine_id passe à NULL (clé étrangère)."""
    conn.execute("DELETE FROM wine WHERE id = ? AND cellar_id = ?", (wine_id, cellar_id))


def geste_recu(conn: sqlite3.Connection, cellar_id: int, cle: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM geste WHERE cellar_id = ? AND cle = ?", (cellar_id, cle)).fetchone()


def noter_geste(
    conn: sqlite3.Connection, cellar_id: int, cle: str, movement_id: int | None = None, wine_id: int | None = None
) -> None:
    """Dans la transaction qui applique le geste, sinon une coupure entre les deux le ferait compter deux fois."""
    conn.execute("INSERT INTO geste VALUES (?, ?, ?, ?)", (cellar_id, cle, movement_id, wine_id))


def mouvement(
    conn: sqlite3.Connection,
    cellar_id: int,
    wine_id: int,
    sens: str,
    nombre: int,
    jour: date,
    commentaire: str = "",
    place: int | None = None,
    cle: str = "",
) -> int | None:
    """Change le stock, le plan des casiers et le journal, ensemble ou pas du tout. Renvoie l'id du mouvement.

    Une clé déjà reçue ne change plus rien : c'est le même geste, renvoyé par un téléphone qui a perdu la réponse.
    """
    if sens not in (ENTREE, SORTIE):
        raise MouvementRefuse("Entrée ou sortie à choisir.")
    if nombre < 1:
        raise MouvementRefuse("Au moins 1 bouteille.")
    with db.transaction(conn):
        if cle and (recu := geste_recu(conn, cellar_id, cle)):
            return recu["movement_id"]
        w = un(conn, cellar_id, wine_id)
        if not w:
            raise MouvementRefuse("Ce vin n'est plus en cave.")
        stock = w["quantite"] + (nombre if sens == ENTREE else -nombre)
        if stock < 0:
            if not w["quantite"]:
                raise MouvementRefuse("Plus de bouteille de ce vin en cave.")
            reste = f"que {w['quantite']} bouteilles" if w["quantite"] > 1 else "qu'une bouteille"
            raise MouvementRefuse(f"Il n'y a {reste} en cave, impossible d'en sortir {nombre}.")
        conn.execute("UPDATE wine SET quantite = ? WHERE id = ?", (stock, wine_id))
        fait = conn.execute(
            "INSERT INTO movement(cellar_id, wine_id, date, mouvement, vin, millesime, nombre, commentaire)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                cellar_id,
                wine_id,
                jour.isoformat(),
                sens,
                garde.libelle(w["domaine"], w["cuvee"]),
                w["millesime"],
                nombre,
                commentaire.strip(),
            ),
        ).lastrowid
        casiers.ajuster(conn, wine_id, fait if sens == SORTIE else None, place)
        if cle:
            noter_geste(conn, cellar_id, cle, movement_id=fait)
        return fait


def annuler(conn: sqlite3.Connection, cellar_id: int, movement_id: int) -> int:
    """Défait un mouvement saisi par erreur : stock rétabli, ligne de journal retirée. Renvoie l'id du vin."""
    with db.transaction(conn):
        m = conn.execute("SELECT * FROM movement WHERE id = ? AND cellar_id = ?", (movement_id, cellar_id)).fetchone()
        w = un(conn, cellar_id, m["wine_id"]) if m else None
        if not w or not m["nombre"] or m["mouvement"] not in (ENTREE, SORTIE):
            raise MouvementRefuse("Ce mouvement ne peut plus être annulé.")
        stock = w["quantite"] + (m["nombre"] if m["mouvement"] == SORTIE else -m["nombre"])
        if stock < 0:
            raise MouvementRefuse("Ces bouteilles sont déjà ressorties : l'entrée ne peut plus être annulée.")
        conn.execute("UPDATE wine SET quantite = ? WHERE id = ?", (stock, w["id"]))
        casiers.rendre(conn, movement_id)
        casiers.ajuster(conn, w["id"])
        conn.execute("DELETE FROM movement WHERE id = ?", (movement_id,))
        return w["id"]
