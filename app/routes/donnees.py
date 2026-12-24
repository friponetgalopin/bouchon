"""Page Profil : code d'accès, chiffres, export, import avec aperçu. Le fichier importé n'est jamais gardé."""

import logging
import sqlite3

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response

from app import casiers, db, export, garde, vins
from app.acces import current_cellar, renew_code, set_cookie
from app.lecture import COLONNES, Analyse, Illisible, analyser, deviner, lire_csv, lire_xlsx, rapprocher
from app.web import render

router = APIRouter()
log = logging.getLogger(__name__)
AUCUN = "(aucun)"  # « Ne pas importer » : FastAPI confond un champ vide avec un champ absent


def _comptes(conn: sqlite3.Connection, cave: int) -> dict:
    vins_, mouvements = conn.execute(
        "SELECT (SELECT count(*) FROM wine WHERE cellar_id = ?), (SELECT count(*) FROM movement WHERE cellar_id = ?)",
        (cave, cave),
    ).fetchone()
    return {"nb_vins": vins_, "nb_mouvements": mouvements}


def _chiffres(conn: sqlite3.Connection, cave: int) -> dict:
    en_cave = vins.filtrer(vins.tous(conn, cave, garde.today()))
    return {
        "references": len(en_cave),
        "bouteilles": sum(w["quantite"] for w in en_cave),
        "total": sum(w["total"] for w in en_cave),
    }


@router.get("/profil")
def page(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    code = conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]
    contexte = _chiffres(conn, cave) | _comptes(conn, cave)
    return render(request, "profil.html", onglet="profil", code=code, **contexte)


@router.get("/cave.xlsx")
def exporter(conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    nom = f"cave-{garde.today().isoformat()}.xlsx"
    return Response(
        export.classeur(conn, cave),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )


def lire_envoi(
    fichier: UploadFile = File(...),
    onglet_cave: str | None = Form(None),
    onglet_journal: str | None = Form(None),
    table: str = Form(""),
) -> dict:
    """Dépendance commune à l'aperçu et à l'import : les deux lisent le fichier exactement pareil."""
    octets, jour = fichier.file.read(), garde.today()
    r = {"cave": None, "journal": None, "onglets": None, "table": None, "erreur": None}
    try:
        if (fichier.filename or "").lower().endswith(".xlsx"):
            feuilles = lire_xlsx(octets)
            r["onglets"] = list(feuilles)
            par_nom = {garde.normaliser(n): n for n in feuilles}
            # Un onglet choisi dans un autre fichier ne vaut plus rien : on revient à la reconnaissance par le nom.
            for cle, choix in (("cave", onglet_cave), ("journal", onglet_journal)):
                nom = "" if choix == AUCUN else choix if choix in feuilles else par_nom.get(cle, "")
                r[f"onglet_{cle}"] = nom
                if nom:
                    r[cle] = analyser(feuilles[nom], cle, jour)
        else:
            lignes = lire_csv(octets)
            r["table"] = table if table in COLONNES else deviner(lignes)
            r[r["table"]] = analyser(lignes, r["table"], jour)
    except Illisible as e:
        r["erreur"] = str(e)
    except Exception as e:  # fichier abîmé ou d'un autre format : openpyxl lève des erreurs très variées
        log.warning("Import illisible (%s)", type(e).__name__)
        r["erreur"] = "Ce fichier ne s'ouvre pas. Envoie un fichier .xlsx ou .csv, exporté depuis ton tableur."
    return r


def _apercu(request: Request, conn: sqlite3.Connection, cave: int, envoi: dict, mode: str, erreur: str = ""):
    comptes = _comptes(conn, cave)
    journal: Analyse | None = envoi["journal"]
    if journal:
        cible = envoi["cave"].lignes if envoi["cave"] else vins.tous(conn, cave, garde.today())
        journal.sans_lien = rapprocher(journal.lignes, cible)[1]
    remplace_cave = bool(envoi["cave"] and comptes["nb_vins"])
    remplace_journal = bool(journal and comptes["nb_mouvements"] and (envoi["cave"] or mode == "remplacer"))
    contexte = {
        **comptes,
        "envoi": envoi,
        "mode": mode,
        "remplace_cave": remplace_cave,
        "remplace_journal": remplace_journal,
        "erreur": erreur or envoi["erreur"],
        "colonnes": COLONNES,
    }
    return render(request, "partials/_apercu.html", **contexte), remplace_cave or remplace_journal


@router.post("/donnees/apercu")
def apercu(
    request: Request,
    envoi: dict = Depends(lire_envoi),
    mode: str = Form("ajouter"),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    return _apercu(request, conn, cave, envoi, mode)[0]


@router.post("/donnees/import")
def importer(
    request: Request,
    envoi: dict = Depends(lire_envoi),
    mode: str = Form("ajouter"),
    confirme: str = Form(""),
    conn=Depends(db.get_db),
    cave: int = Depends(current_cellar),
):
    reponse, a_confirmer = _apercu(request, conn, cave, envoi, mode)
    if envoi["erreur"] or not (envoi["cave"] or envoi["journal"]):
        return reponse
    if a_confirmer and not confirme:
        return _apercu(request, conn, cave, envoi, mode, "Coche la case de confirmation pour lancer l'import.")[0]
    doublons = enregistrer(conn, cave, envoi["cave"], envoi["journal"], mode)
    message = "Import terminé." + (f" {doublons} doublon(s) ignoré(s)." if doublons else "")
    response = render(request, "partials/_import.html", message=message, **_chiffres(conn, cave))
    response.headers["HX-Retarget"], response.headers["HX-Reswap"] = "#import", "outerHTML"
    return response


def _cle(m) -> tuple:
    texte = garde.normaliser
    return m["date"], m["mouvement"], texte(m["vin"]), m["millesime"], m["nombre"], texte(m["commentaire"])


def enregistrer(
    conn: sqlite3.Connection, cave: int, table_cave: Analyse | None, table_journal: Analyse | None, mode: str
) -> int:
    """Écrit l'import en une transaction et renvoie le nombre de doublons ignorés.

    Un journal importé est un historique : il ne change jamais les quantités de la cave.
    """
    doublons = 0
    with db.transaction(conn):
        if table_cave:
            plan = casiers.relever(conn, cave)
            conn.execute("DELETE FROM wine WHERE cellar_id = ?", (cave,))
            for ligne in table_cave.lignes:
                vins.ajouter(conn, cave, ligne)
            casiers.reposer(conn, cave, plan)
        if table_journal:
            vus = set()
            if table_cave or mode == "remplacer":
                conn.execute("DELETE FROM movement WHERE cellar_id = ?", (cave,))
            else:
                vus = {_cle(m) for m in conn.execute("SELECT * FROM movement WHERE cellar_id = ?", (cave,))}
            for m in table_journal.lignes:
                if _cle(m) in vus:
                    doublons += 1
                    continue
                conn.execute(
                    "INSERT INTO movement(cellar_id, date, mouvement, vin, millesime, nombre, commentaire)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (cave, m["date"], m["mouvement"], m["vin"], m["millesime"], m["nombre"], m["commentaire"]),
                )
        # Seulement les mouvements sans lien : celui posé par l'appli reste exact même si le vin est renommé.
        orphelins = [
            dict(m) for m in conn.execute("SELECT * FROM movement WHERE cellar_id = ? AND wine_id IS NULL", (cave,))
        ]
        cible = conn.execute("SELECT * FROM wine WHERE cellar_id = ?", (cave,)).fetchall()
        for m, i in zip(orphelins, rapprocher(orphelins, cible)[0], strict=True):
            if i is not None:
                conn.execute("UPDATE movement SET wine_id = ? WHERE id = ?", (cible[i]["id"], m["id"]))
    return doublons


@router.post("/profil/code")
def changer_code(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Nouveau code : les autres appareils sont déconnectés, celui-ci reste ouvert."""
    renew_code(conn, conn.execute("SELECT name FROM cellar WHERE id = ?", (cave,)).fetchone()["name"])
    code = conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]
    return set_cookie(conn, cave, render(request, "partials/_code.html", code=code, change=True))
