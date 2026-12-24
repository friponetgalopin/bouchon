"""Les casiers : où est chaque bouteille. Une ligne de `slot` par bouteille rangée.

Règle tenue par ajuster() : un vin n'occupe jamais plus de places qu'il n'a de bouteilles. Les autres sont « à ranger ».
Une place quittée en buvant garde sa ligne, liée au mouvement (movement_id), pour la retrouver si on annule.
"""

import sqlite3
from string import ascii_uppercase

from app import db, garde

LIMITES = {"rangees": 26, "colonnes": 30, "par_place": 60}
MAX_CASIERS = 40
FORMES = {  # point de départ du formulaire, rien de plus : seules les dimensions sont enregistrées
    "trous": {"nom": "", "rangees": 6, "colonnes": 6, "par_place": 1},
    "compartiments": {"nom": "", "rangees": 3, "colonnes": 3, "par_place": 12},
    "caisse": {"nom": "", "rangees": 1, "colonnes": 1, "par_place": 6},
}


class RangementRefuse(ValueError):
    """Message destiné à l'utilisateur."""


# ——— casiers ———


def tous(conn: sqlite3.Connection, cellar_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM rack WHERE cellar_id = ? ORDER BY id", (cellar_id,)).fetchall()


def un(conn: sqlite3.Connection, cellar_id: int, rack_id: int) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM rack WHERE id = ? AND cellar_id = ?", (rack_id, cellar_id)).fetchone()
    if not r:
        raise RangementRefuse("Ce casier n'existe plus.")
    return r


def valider(conn: sqlite3.Connection, cellar_id: int, champs: dict, sauf: int | None = None) -> dict[str, str]:
    return refus(champs, {garde.normaliser(r["nom"]) for r in tous(conn, cellar_id) if r["id"] != sauf})


def refus(champs: dict, autres: set[str]) -> dict[str, str]:
    """Erreurs bloquantes, par champ. Les dimensions illisibles arrivent à None."""
    erreurs = {}
    if not champs["nom"]:
        erreurs["nom"] = "Donne un nom au casier, par exemple « Mur du fond »."
    elif len(champs["nom"]) > 40:
        erreurs["nom"] = "Choisis un nom de 40 caractères au plus."
    elif garde.normaliser(champs["nom"]) in autres:
        erreurs["nom"] = "Tu as déjà un casier de ce nom."
    for champ, maximum in LIMITES.items():
        if not 1 <= (champs[champ] or 0) <= maximum:
            erreurs[champ] = f"Entre un nombre de 1 à {maximum}."
    return erreurs


def creer(conn: sqlite3.Connection, cellar_id: int, champs: dict) -> int:
    if len(tous(conn, cellar_id)) >= MAX_CASIERS:
        raise RangementRefuse(f"Tu as déjà {MAX_CASIERS} casiers, le maximum. Supprimes-en un d'abord.")
    return conn.execute(
        "INSERT INTO rack(cellar_id, nom, rangees, colonnes, par_place) VALUES (?, ?, ?, ?, ?)",
        (cellar_id, champs["nom"], champs["rangees"], champs["colonnes"], champs["par_place"]),
    ).lastrowid


def modifier(conn: sqlite3.Connection, cellar_id: int, rack_id: int, champs: dict) -> None:
    """Refuse de rétrécir un casier sur des bouteilles : le plan ne perd rien en silence."""
    with db.transaction(conn):
        avant = un(conn, cellar_id, rack_id)
        genantes = [
            nom_place(avant, *place)
            for place, n in _occupation(conn, rack_id).items()
            if place[0] > champs["rangees"] or place[1] > champs["colonnes"] or n > champs["par_place"]
        ]
        if genantes:
            liste = ", ".join(genantes[:4]) + (f" et {len(genantes) - 4} autres" if len(genantes) > 4 else "")
            raise RangementRefuse(f"Trop petit pour les bouteilles déjà rangées ({liste}). Déplace-les d'abord.")
        conn.execute(
            "UPDATE rack SET nom = ?, rangees = ?, colonnes = ?, par_place = ? WHERE id = ?",
            (champs["nom"], champs["rangees"], champs["colonnes"], champs["par_place"], rack_id),
        )


def supprimer(conn: sqlite3.Connection, cellar_id: int, rack_id: int) -> None:
    """Les bouteilles restent en cave, à ranger ; leurs places partent avec le casier (clé étrangère)."""
    conn.execute("DELETE FROM rack WHERE id = ? AND cellar_id = ?", (rack_id, cellar_id))


# ——— lecture du plan ———


def nom_place(rack, rangee: int, colonne: int) -> str:
    """« Mur du fond B4 » ; une caisse n'a qu'une place et ne porte que son nom."""
    if rack["rangees"] == rack["colonnes"] == 1:
        return rack["nom"]
    return f"{rack['nom']} {ascii_uppercase[rangee - 1]}{colonne}"


def places(conn: sqlite3.Connection, cellar_id: int) -> dict[int, list[dict]]:
    """Les places occupées, par vin, dans l'ordre où on les lit sur le casier."""
    par_vin: dict[int, list[dict]] = {}
    for r in conn.execute(
        "SELECT slot.*, rack.nom, rack.rangees, rack.colonnes FROM slot JOIN rack ON rack.id = slot.rack_id"
        " WHERE slot.cellar_id = ? AND movement_id IS NULL ORDER BY rack_id, rangee, colonne, slot.id",
        (cellar_id,),
    ):
        place = dict(r) | {"place": nom_place(r, r["rangee"], r["colonne"])}
        par_vin.setdefault(r["wine_id"], []).append(place)
    return par_vin


def dire(liste: list[dict]) -> str:
    """« Mur du fond B4, B5, Caisse (6) » : le nom du casier une seule fois, le nombre quand il dépasse 1."""
    comptes: dict[str, int] = {}
    for p in liste:
        comptes[p["place"]] = comptes.get(p["place"], 0) + 1
    casier_de = {p["place"]: p["nom"] for p in liste}
    mots, precedent = [], None
    for place, n in comptes.items():
        nom = casier_de[place]
        mot = place.removeprefix(nom + " ") if nom == precedent else place
        mots.append(mot + (f" ({n})" if n > 1 else ""))
        precedent = nom
    return ", ".join(mots)


def situer(conn: sqlite3.Connection, cellar_id: int, vins: list[dict]) -> list[dict]:
    """Ajoute à chaque vin ses places, leur texte et son nombre de bouteilles à ranger (0 sans aucun casier)."""
    ou, casiers = places(conn, cellar_id), bool(tous(conn, cellar_id))
    for w in vins:
        w["places"] = ou.get(w["id"], [])
        w["ou"] = dire(w["places"])
        w["a_ranger"] = w["quantite"] - len(w["places"]) if casiers else 0
    return vins


def dessiner(racks, vins: list[dict], trouves: set[int] | None = None) -> list[dict]:
    """Chaque casier en rangées de places, prêt pour le gabarit. trouves=None : aucune recherche en cours."""
    contenu: dict[tuple, dict[int, dict]] = {}
    for w in vins:
        for p in w["places"]:
            groupe = contenu.setdefault((p["rack_id"], p["rangee"], p["colonne"]), {})
            groupe.setdefault(w["id"], {"w": w, "n": 0})["n"] += 1
    plan = []
    for r in racks:
        rangees, total = [], 0
        for i in range(1, r["rangees"] + 1):
            ligne = []
            for j in range(1, r["colonnes"] + 1):
                groupes = list(contenu.get((r["id"], i, j), {}).values())
                n = sum(g["n"] for g in groupes)
                total += n
                trouve = trouves is not None and any(g["w"]["id"] in trouves for g in groupes)
                ligne.append(
                    {"rangee": i, "colonne": j, "nom": nom_place(r, i, j), "groupes": groupes, "n": n, "trouve": trouve}
                )
            rangees.append((ascii_uppercase[i - 1], ligne))
        plan.append(dict(r) | {"lignes": rangees, "n": total, "total": r["rangees"] * r["colonnes"] * r["par_place"]})
    return plan


# ——— ranger, déplacer, retirer ———


def _occupation(conn: sqlite3.Connection, rack_id: int) -> dict[tuple[int, int], int]:
    return {
        (r["rangee"], r["colonne"]): r["n"]
        for r in conn.execute(
            "SELECT rangee, colonne, count(*) AS n FROM slot WHERE rack_id = ? AND movement_id IS NULL"
            " GROUP BY rangee, colonne ORDER BY rangee, colonne",
            (rack_id,),
        )
    }


def _rangees(conn: sqlite3.Connection, wine_id: int) -> list[int]:
    """Les places d'un vin, la dernière remplie en tête."""
    rows = conn.execute("SELECT id FROM slot WHERE wine_id = ? AND movement_id IS NULL ORDER BY id DESC", (wine_id,))
    return [r["id"] for r in rows]


def _quantite(conn: sqlite3.Connection, wine_id: int) -> int:
    return conn.execute("SELECT quantite FROM wine WHERE id = ?", (wine_id,)).fetchone()["quantite"]


def _casier_et_place(conn, cellar_id: int, rack_id: int, rangee: int, colonne: int) -> sqlite3.Row:
    rack = un(conn, cellar_id, rack_id)
    if not (1 <= rangee <= rack["rangees"] and 1 <= colonne <= rack["colonnes"]):
        raise RangementRefuse("Cette place n'existe plus.")
    return rack


def ranger(
    conn: sqlite3.Connection, cellar_id: int, wine_id: int, rack_id: int, rangee: int, colonne: int, suite: bool = False
) -> list[int]:
    """Range une bouteille, ou toutes celles qui restent à la suite de la place. Renvoie les lignes créées."""
    with db.transaction(conn):
        rack = _casier_et_place(conn, cellar_id, rack_id, rangee, colonne)
        if not conn.execute("SELECT 1 FROM wine WHERE id = ? AND cellar_id = ?", (wine_id, cellar_id)).fetchone():
            raise RangementRefuse("Ce vin n'est plus dans ta cave.")
        reste = _quantite(conn, wine_id) - len(_rangees(conn, wine_id))
        if reste < 1:
            raise RangementRefuse("Toutes les bouteilles de ce vin sont déjà rangées.")
        prises = _occupation(conn, rack_id)
        if prises.get((rangee, colonne), 0) >= rack["par_place"]:
            raise RangementRefuse(f"{nom_place(rack, rangee, colonne)} : plus de place ici. Choisis-en une libre.")
        cases = [(i, j) for i in range(1, rack["rangees"] + 1) for j in range(1, rack["colonnes"] + 1)]
        libres = [
            case
            for case in cases[cases.index((rangee, colonne)) :]
            for _ in range(rack["par_place"] - prises.get(case, 0))
        ]
        return [
            conn.execute(
                "INSERT INTO slot(cellar_id, rack_id, rangee, colonne, wine_id) VALUES (?, ?, ?, ?, ?)",
                (cellar_id, rack_id, *case, wine_id),
            ).lastrowid
            for case in libres[: reste if suite else 1]
        ]


def place(conn: sqlite3.Connection, cellar_id: int, slot_id: int) -> sqlite3.Row:
    p = conn.execute(
        "SELECT * FROM slot WHERE id = ? AND cellar_id = ? AND movement_id IS NULL", (slot_id, cellar_id)
    ).fetchone()
    if not p:
        raise RangementRefuse("Cette bouteille n'est plus à cette place.")
    return p


def deplacer(conn: sqlite3.Connection, cellar_id: int, slot_id: int, rack_id: int, rangee: int, colonne: int) -> dict:
    """Change une bouteille de place ; si la place n'en tient qu'une et qu'elle est prise, les deux s'échangent."""
    with db.transaction(conn):
        avant = place(conn, cellar_id, slot_id)
        rack = _casier_et_place(conn, cellar_id, rack_id, rangee, colonne)
        nom, depart = nom_place(rack, rangee, colonne), (avant["rack_id"], avant["rangee"], avant["colonne"])
        if depart == (rack_id, rangee, colonne):
            raise RangementRefuse(f"Elle est déjà en {nom}.")
        occupants = conn.execute(
            "SELECT id FROM slot WHERE rack_id = ? AND rangee = ? AND colonne = ? AND movement_id IS NULL",
            (rack_id, rangee, colonne),
        ).fetchall()
        echange = len(occupants) >= rack["par_place"]
        if echange and rack["par_place"] > 1:
            raise RangementRefuse(f"{nom} : plus de place ici. Choisis-en une libre.")
        sql = "UPDATE slot SET rack_id = ?, rangee = ?, colonne = ? WHERE id = ?"
        if echange:
            conn.execute(sql, (*depart, occupants[0]["id"]))
        conn.execute(sql, (rack_id, rangee, colonne, slot_id))
    return {"avant": depart, "nom": nom, "echange": echange}


def retirer(conn: sqlite3.Connection, cellar_id: int, slot_ids: list[int]) -> None:
    """Les bouteilles restent en cave, à ranger."""
    with db.transaction(conn):
        for slot_id in slot_ids:
            conn.execute(
                "DELETE FROM slot WHERE id = ? AND cellar_id = ? AND movement_id IS NULL", (slot_id, cellar_id)
            )


# ——— le plan suit le stock : appelé par vins.py, dans sa transaction ———


def ajuster(conn: sqlite3.Connection, wine_id: int, movement_id: int | None = None, slot_id: int | None = None) -> None:
    """Après un changement de stock, libère la place choisie, puis celles en trop en commençant par la dernière remplie.

    Tant qu'il reste des bouteilles à ranger, elles sont supposées parties les premières.
    """
    rangees, sortantes = _rangees(conn, wine_id), []
    if slot_id is not None:
        if slot_id not in rangees:
            raise RangementRefuse("Cette bouteille n'est plus à cette place.")
        rangees.remove(slot_id)
        sortantes.append(slot_id)
    sortantes += rangees[: max(0, len(rangees) - _quantite(conn, wine_id))]
    for i in sortantes:
        if movement_id:
            conn.execute("UPDATE slot SET movement_id = ? WHERE id = ?", (movement_id, i))
        else:
            conn.execute("DELETE FROM slot WHERE id = ?", (i,))


def rendre(conn: sqlite3.Connection, movement_id: int) -> None:
    """Remet les bouteilles d'un mouvement à leur place, si elle est encore libre ; sinon elles sont à ranger."""
    for p in conn.execute(
        "SELECT slot.*, rangees, colonnes, par_place FROM slot JOIN rack ON rack.id = rack_id WHERE movement_id = ?",
        (movement_id,),
    ).fetchall():
        case = (p["rangee"], p["colonne"])
        existe = case[0] <= p["rangees"] and case[1] <= p["colonnes"]
        if existe and _occupation(conn, p["rack_id"]).get(case, 0) < p["par_place"]:
            conn.execute("UPDATE slot SET movement_id = NULL WHERE id = ?", (p["id"],))
        else:
            conn.execute("DELETE FROM slot WHERE id = ?", (p["id"],))


# ——— corriger la place d'une bouteille bue ———


def quittee(conn: sqlite3.Connection, cellar_id: int, movement_id: int) -> str:
    """Les places libérées par ce mouvement, ou « » si aucune bouteille n'était rangée."""
    rows = conn.execute(
        "SELECT rack.*, slot.rangee, slot.colonne FROM slot JOIN rack ON rack.id = rack_id"
        " WHERE movement_id = ? AND slot.cellar_id = ? ORDER BY rack_id, slot.rangee, slot.colonne",
        (movement_id, cellar_id),
    )
    return dire([{"nom": r["nom"], "place": nom_place(r, r["rangee"], r["colonne"])} for r in rows])


def designer(conn: sqlite3.Connection, cellar_id: int, movement_id: int, slot_id: int | None) -> int:
    """La bouteille bue venait d'une autre place (ou d'aucune : None). Renvoie l'id du vin."""
    with db.transaction(conn):
        m = conn.execute(
            "SELECT * FROM movement WHERE id = ? AND cellar_id = ? AND mouvement = 'sortie' AND nombre = 1"
            " AND wine_id IS NOT NULL",
            (movement_id, cellar_id),
        ).fetchone()
        if not m:
            raise RangementRefuse("Cette sortie ne peut plus être corrigée.")
        rendre(conn, movement_id)
        if slot_id is None and len(_rangees(conn, m["wine_id"])) > _quantite(conn, m["wine_id"]):
            raise RangementRefuse("Toutes les bouteilles de ce vin étaient rangées : choisis une place.")
        ajuster(conn, m["wine_id"], movement_id, slot_id)
    return m["wine_id"]


# ——— un import remplace tous les vins : le plan est relevé avant, reposé après ———


def relever(conn: sqlite3.Connection, cellar_id: int) -> list[tuple]:
    return [
        (garde.cle_vin(r["domaine"], r["cuvee"], r["millesime"]), r["rack_id"], r["rangee"], r["colonne"])
        for r in conn.execute(
            "SELECT slot.*, domaine, cuvee, millesime FROM slot JOIN wine ON wine.id = wine_id"
            " WHERE slot.cellar_id = ? AND movement_id IS NULL ORDER BY slot.id",
            (cellar_id,),
        )
    ]


def reposer(conn: sqlite3.Connection, cellar_id: int, releve: list[tuple]) -> None:
    """Chaque bouteille reprend sa place si son vin (domaine, cuvée, millésime) est dans la nouvelle cave."""
    libres: dict[tuple, list[int]] = {}
    for w in conn.execute("SELECT * FROM wine WHERE cellar_id = ? ORDER BY id DESC", (cellar_id,)):
        cle = garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"])
        libres.setdefault(cle, []).extend([w["id"]] * min(w["quantite"], len(releve)))
    for cle, *case in releve:
        if libres.get(cle):
            conn.execute(
                "INSERT INTO slot(cellar_id, wine_id, rack_id, rangee, colonne) VALUES (?, ?, ?, ?, ?)",
                (cellar_id, libres[cle].pop(), *case),
            )
