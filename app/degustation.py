"""Le carnet de dégustation d'une cave (table tasting). Chaque fonction reçoit cellar_id et filtre dessus.

Pour les autres écrans : gouts(conn, cellar_id) donne le profil de goût, puis gouts.affinite(g, vin, annee) juge
un vin de vins.tous() ; elle renvoie None tant que le carnet n'a rien à en dire.
"""

import sqlite3
from datetime import date, timedelta

from app import appellations, garde, vins
from app import gouts as calcul

NOTES = {5: "Mémorable", 4: "Très bon", 3: "Bon", 2: "Moyen", 1: "Pas pour moi", 0: "Bouteille abîmée"}
# Le vin est recopié : une note survit à la suppression de sa ligne de cave et au remplacement par un import.
COPIES = ("domaine", "cuvee", "appellation", "region", "couleur", "millesime", "garde_debut", "garde_fin")
CHAMPS = ("date", "note", "reproches", "plat", "commentaire")
RAPPEL = timedelta(days=14)


def toutes(conn: sqlite3.Connection, cellar_id: int) -> list[dict]:
    """La plus récente d'abord. Tant que le vin est en cave, sa fiche actuelle passe avant la copie."""
    cave = [dict(r) for r in conn.execute("SELECT * FROM wine WHERE cellar_id = ?", (cellar_id,))]
    par_id = {w["id"]: w for w in cave}
    par_cle = {garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"]): w for w in cave if w["domaine"]}
    trouvees = []
    for r in conn.execute("SELECT * FROM tasting WHERE cellar_id = ? ORDER BY date DESC, id DESC", (cellar_id,)):
        d = dict(r)
        w = par_id.get(d["wine_id"])
        if not w or w["millesime"] != d["millesime"]:  # fiche passée à un autre millésime : ce n'est plus ce vin
            w = par_cle.get(garde.cle_vin(d["domaine"], d["cuvee"], d["millesime"]))
        d["wine_id"] = w["id"] if w else None
        if w:
            d |= {c: w[c] for c in COPIES}
        d |= appellations.completer(d)
        d["reproches"] = [cle for cle in d["reproches"].split(",") if cle in calcul.REPROCHES]
        d["avis"] = NOTES[d["note"]]
        trouvees.append(d)
    return trouvees


def gouts(conn: sqlite3.Connection, cellar_id: int) -> calcul.Gouts:
    """Le profil de goût de la cave, recalculé à chaque appel : rien n'en est écrit en base."""
    return calcul.calculer(toutes(conn, cellar_id))


def juger(conn: sqlite3.Connection, cellar_id: int, vins_: list[dict], annee: int) -> list[dict]:
    """Ajoute à chaque vin ce que le carnet en dit (affinite), pour le conseiller ; None s'il n'en dit rien."""
    g = gouts(conn, cellar_id)
    for w in vins_:
        w["affinite"] = calcul.affinite(g, w, annee)
    return vins_


def dernier_plat(conn: sqlite3.Connection, cellar_id: int, wine_id: int, jour: date) -> str:
    """Le plat noté par le conseiller ou le repas (« Avec le gigot ») à la dernière sortie récente de ce vin."""
    m = conn.execute(
        "SELECT commentaire FROM movement WHERE cellar_id = ? AND wine_id = ? AND mouvement = ? AND date >= ?"
        " ORDER BY date DESC, id DESC LIMIT 1",
        (cellar_id, wine_id, vins.SORTIE, (jour - RAPPEL).isoformat()),
    ).fetchone()
    return m["commentaire"][5:] if m and m["commentaire"].startswith("Avec ") else ""


def une(conn: sqlite3.Connection, cellar_id: int, tasting_id: int) -> dict | None:
    return next((d for d in toutes(conn, cellar_id) if d["id"] == tasting_id), None)


def filtrer(degustations: list[dict], q: str) -> list[dict]:
    mots = garde.normaliser(q).split()

    def texte(d: dict) -> str:
        champs = ("domaine", "cuvee", "appellation", "region", "couleur", "plat", "commentaire", "avis")
        ajouts = ((d["profil"] or {}).get("cepages", ""), str(d["millesime"] or ""))
        return garde.normaliser(" ".join([*(d[c] for c in champs), *ajouts]))

    return [d for d in degustations if all(mot in texte(d) for mot in mots)]


def a_noter(conn: sqlite3.Connection, cellar_id: int, jour: date) -> list[sqlite3.Row]:
    """Les derniers vins sortis de la cave et pas encore notés."""
    return conn.execute(
        "SELECT w.id, w.domaine, w.cuvee, w.millesime, max(m.date) AS bu_le"
        " FROM movement m JOIN wine w ON w.id = m.wine_id"
        " WHERE m.cellar_id = ? AND m.mouvement = ? AND m.date BETWEEN ? AND ?"
        " AND NOT EXISTS (SELECT 1 FROM tasting t WHERE t.wine_id = w.id AND t.date >= m.date)"
        " GROUP BY w.id ORDER BY bu_le DESC, max(m.id) DESC LIMIT 3",
        (cellar_id, vins.SORTIE, (jour - RAPPEL).isoformat(), jour.isoformat()),
    ).fetchall()


def ajouter(conn: sqlite3.Connection, cellar_id: int, wine_id: int | None, vin: dict, ligne: dict) -> int:
    champs = ("cellar_id", "wine_id", *COPIES, *CHAMPS)
    valeurs = (cellar_id, wine_id, *(vin[c] for c in COPIES), *(ligne[c] for c in CHAMPS))
    marks = ", ".join("?" * len(champs))
    return conn.execute(f"INSERT INTO tasting({', '.join(champs)}) VALUES ({marks})", valeurs).lastrowid


def modifier(conn: sqlite3.Connection, cellar_id: int, tasting_id: int, valeurs: dict) -> None:
    """valeurs : CHAMPS, et COPIES quand le vin n'est pas en cave."""
    sets = ", ".join(f"{c} = ?" for c in (*COPIES, *CHAMPS) if c in valeurs)
    params = [valeurs[c] for c in (*COPIES, *CHAMPS) if c in valeurs]
    conn.execute(f"UPDATE tasting SET {sets} WHERE id = ? AND cellar_id = ?", (*params, tasting_id, cellar_id))


def supprimer(conn: sqlite3.Connection, cellar_id: int, tasting_id: int) -> None:
    conn.execute("DELETE FROM tasting WHERE id = ? AND cellar_id = ?", (tasting_id, cellar_id))


def relier(conn: sqlite3.Connection, cellar_id: int) -> None:
    """Après un import, les notes retrouvent leur vin : sans ce lien, un vin déjà noté serait redemandé."""
    cave = conn.execute("SELECT * FROM wine WHERE cellar_id = ?", (cellar_id,))
    par_cle = {garde.cle_vin(w["domaine"], w["cuvee"], w["millesime"]): w["id"] for w in cave if w["domaine"]}
    for d in conn.execute("SELECT * FROM tasting WHERE cellar_id = ? AND wine_id IS NULL", (cellar_id,)).fetchall():
        if w := par_cle.get(garde.cle_vin(d["domaine"], d["cuvee"], d["millesime"])):
            conn.execute("UPDATE tasting SET wine_id = ? WHERE id = ?", (w, d["id"]))
