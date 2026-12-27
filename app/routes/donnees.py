"""Page Profil : code d'accès, chiffres, export, import avec aperçu. Le fichier importé n'est jamais gardé."""

import json
import logging
import sqlite3

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse, Response

from app import autres, carte, casiers, db, degustation, export, garde, gouts, paliers, parties, vins
from app.acces import MAX_NOM, current_cellar, nom, nommer, renew_code, set_cookie
from app.colonnes import AUTRES
from app.lecture import COLONNES, Analyse, Illisible, analyser, deviner, lire_csv, lire_xlsx
from app.rapprochement import bouteilles_sans_vin, rapprocher
from app.web import is_htmx, render

router = APIRouter()
log = logging.getLogger(__name__)
AUCUN = "(aucun)"  # « Ne pas importer » : FastAPI confond un champ vide avec un champ absent


def _comptes(conn: sqlite3.Connection, cave: int) -> dict:
    tables = {"nb_vins": "wine", "nb_mouvements": "movement", "nb_notes": "tasting", "nb_casiers": "rack"}
    tables |= {"nb_carte": "carte_vin", "nb_parties": "partie", "nb_autres": "autre"}
    sql = "SELECT count(*) FROM {} WHERE cellar_id = ?"
    return {cle: conn.execute(sql.format(table), (cave,)).fetchone()[0] for cle, table in tables.items()}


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
    contexte["a_venir"] = [(p, paliers.condition(p)) for p in paliers.a_venir(conn, cave)]
    return render(request, "profil.html", onglet="profil", code=code, nom=nom(conn, cave), max_nom=MAX_NOM, **contexte)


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
    onglet_carnet: str | None = Form(None),
    onglet_casiers: str | None = Form(None),
    onglet_carte: str | None = Form(None),
    onglet_parties: str | None = Form(None),
    onglet_autres: str | None = Form(None),
    table: str = Form(""),
) -> dict:
    """Dépendance commune à l'aperçu et à l'import : les deux lisent le fichier exactement pareil."""
    octets, jour = fichier.file.read(), garde.today()
    choisis = {"cave": onglet_cave, "journal": onglet_journal, "carnet": onglet_carnet, "casiers": onglet_casiers}
    choisis |= {"carte": onglet_carte, "parties": onglet_parties, "autres": onglet_autres}
    r = {**dict.fromkeys(COLONNES), "onglets": None, "table": None, "erreur": None}
    try:
        if (fichier.filename or "").lower().endswith(".xlsx"):
            feuilles = lire_xlsx(octets)
            r["onglets"] = list(feuilles)
            par_nom = {garde.normaliser(n): n for n in feuilles}
            par_nom["autres"] = par_nom.get(garde.normaliser(AUTRES), "")
            # Un onglet choisi dans un autre fichier ne vaut plus rien : on revient à la reconnaissance par le nom.
            for cle, choix in choisis.items():
                nom = "" if choix == AUCUN else choix if choix in feuilles else par_nom.get(cle, "")
                r[f"onglet_{cle}"] = nom
                if nom:
                    r[cle] = analyser(feuilles[nom], cle, jour)
        else:
            lignes = lire_csv(octets)
            r["table"] = table if table in ("cave", "journal") else deviner(lignes)
            r[r["table"]] = analyser(lignes, r["table"], jour)
    except Illisible as e:
        r["erreur"] = str(e)
    except Exception as e:  # fichier abîmé ou d'un autre format : openpyxl lève des erreurs très variées
        log.warning("Import illisible (%s)", type(e).__name__)
        r["erreur"] = "Ce fichier ne s'ouvre pas. Formats lus : .xlsx et .csv."
    return r


def _apercu(request: Request, conn: sqlite3.Connection, cave: int, envoi: dict, mode: str, erreur: str = ""):
    comptes = _comptes(conn, cave)
    journal: Analyse | None = envoi["journal"]
    cible = envoi["cave"].lignes if envoi["cave"] else vins.tous(conn, cave, garde.today())
    if journal:
        journal.sans_lien = rapprocher(journal.lignes, cible)[1]
    if envoi["casiers"]:
        envoi["casiers"].sans_lien = bouteilles_sans_vin(envoi["casiers"].lignes, cible)
    remplace_cave = bool(envoi["cave"] and comptes["nb_vins"])
    remplace_journal = bool(journal and comptes["nb_mouvements"] and (envoi["cave"] or mode == "remplacer"))
    remplace = {
        "cave": remplace_cave,
        "journal": remplace_journal,
        "carnet": bool(envoi["carnet"] and comptes["nb_notes"]),
        "casiers": bool(envoi["casiers"] and comptes["nb_casiers"]),
        "carte": bool(envoi["carte"] and (comptes["nb_carte"] or carte.personnalisee(conn, cave))),
        "parties": bool(envoi["parties"] and comptes["nb_parties"]),
        "autres": bool(envoi["autres"] and comptes["nb_autres"]),
    }
    contexte = {
        **comptes,
        "envoi": envoi,
        "tables": [envoi[t] for t in COLONNES if envoi[t]],
        "mode": mode,
        "remplace": remplace,
        "erreur": erreur or envoi["erreur"],
        "colonnes": COLONNES,
        "notes": degustation.NOTES,
        "reproches": gouts.REPROCHES,
    }
    return render(request, "partials/_apercu.html", **contexte), any(remplace.values())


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
    if envoi["erreur"] or not any(envoi[t] for t in COLONNES):
        return reponse
    if a_confirmer and not confirme:
        return _apercu(request, conn, cave, envoi, mode, "Case de confirmation à cocher avant l'import.")[0]
    doublons = enregistrer(conn, cave, envoi, mode)
    chiffres = _chiffres(conn, cave)
    message = "Tableur importé"
    if envoi["cave"]:
        v, b = chiffres["references"], chiffres["bouteilles"]
        message += f" : {v} vin{'s' if v > 1 else ''}, {b} bouteille{'s' if b > 1 else ''}"
    message += f". Doublons ignorés : {doublons}." if doublons else "."
    response = render(request, "partials/_import.html", message=message, **chiffres)
    response.headers["HX-Retarget"], response.headers["HX-Reswap"] = "#import", "outerHTML"
    return response


def _cle(m) -> tuple:
    texte = garde.normaliser
    return m["date"], m["mouvement"], texte(m["vin"]), m["millesime"], m["nombre"], texte(m["commentaire"])


def enregistrer(conn: sqlite3.Connection, cave: int, envoi: dict, mode: str) -> int:
    """Écrit l'import en une transaction et renvoie le nombre de doublons ignorés.

    Un journal importé est un historique : il ne change jamais les quantités de la cave. Un onglet absent du
    fichier laisse en place ce qu'il aurait remplacé.
    """
    table_cave, table_journal, doublons = envoi["cave"], envoi["journal"], 0
    with db.transaction(conn):
        if table_cave:
            plan = casiers.relever(conn, cave)
            conn.execute("DELETE FROM wine WHERE cellar_id = ?", (cave,))
            for ligne in table_cave.lignes:
                vins.ajouter(conn, cave, ligne)
            casiers.reposer(conn, cave, plan)
        if envoi["casiers"]:
            _remplacer_casiers(conn, cave, envoi["casiers"].lignes)
        if envoi["carnet"]:
            conn.execute("DELETE FROM tasting WHERE cellar_id = ?", (cave,))
            for ligne in envoi["carnet"].lignes:
                degustation.ajouter(conn, cave, None, ligne, ligne)
        degustation.relier(conn, cave)
        if envoi["carte"]:
            carte.remplacer(conn, cave, envoi["carte"].lignes)
        if envoi["parties"]:
            parties.remplacer(conn, cave, envoi["parties"].lignes)
        if envoi["autres"]:
            autres.remplacer(conn, cave, envoi["autres"].lignes)
        carte.relier(conn, cave)
        parties.relier(conn, cave)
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


def _remplacer_casiers(conn: sqlite3.Connection, cave: int, lignes: list[dict]) -> None:
    conn.execute("DELETE FROM rack WHERE cellar_id = ?", (cave,))  # les places partent avec (clé étrangère)
    ids = {garde.normaliser(r["nom"]): casiers.creer(conn, cave, r) for r in lignes if not r["place"]}
    releve = [
        (garde.cle_vin(b["domaine"], b["cuvee"], b["millesime"]), ids[garde.normaliser(b["nom"])], *b["place"])
        for b in lignes
        if b["place"]
    ]
    casiers.reposer(conn, cave, releve)


@router.post("/profil/code")
def changer_code(request: Request, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """Nouveau code : les autres appareils sont déconnectés, celui-ci reste ouvert."""
    renew_code(conn, conn.execute("SELECT name FROM cellar WHERE id = ?", (cave,)).fetchone()["name"])
    code = conn.execute("SELECT code FROM cellar WHERE id = ?", (cave,)).fetchone()["code"]
    return set_cookie(conn, cave, render(request, "partials/_code.html", code=code, nom=nom(conn, cave), change=True))


@router.post("/profil/nom")
def renommer(nom: str = Form(""), conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    try:
        nommer(conn, cave, nom)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return Response(headers={"HX-Redirect": "/profil", "HX-Trigger": json.dumps({"toast-suivant": "Nom enregistré"})})


@router.post("/pages/{cle}")
def page_vue(request: Request, cle: str, conn=Depends(db.get_db), cave: int = Depends(current_cellar)):
    """L'annonce d'une page refermée sans l'ouvrir, ou « Tout afficher » (cle = tout)."""
    if cle != "tout" and cle not in paliers.CLES:
        raise HTTPException(404, "Page inconnue.")
    paliers.voir(conn, cave, paliers.TOUT if cle == "tout" else cle)
    return Response() if is_htmx(request) else RedirectResponse("/", status_code=303)
