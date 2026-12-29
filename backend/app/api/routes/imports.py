from fastapi import APIRouter, HTTPException, Request, UploadFile

from ...db.session import DB
from ...models import ImportBatch
from ...repositories import import_repository
from ...schemas.import_batch import BilanAnalyse, DetailImport, Lot
from ...schemas.page import Page
from ...services import import_service
from ..dependencies import AnalysteActif, Identifiant, Pages

router = APIRouter(tags=["Imports"])


@router.post("/analyser", include_in_schema=False)
@router.post("/imports")
def importer(
    request: Request, fichier: UploadFile, db: DB, session: AnalysteActif
) -> BilanAnalyse:
    """Analyser un CSV UTF-8 avec cc_num, trans_date_trans_time, amt et category.

    Séparateur virgule, date AAAA-MM-JJ HH:MM:SS. trans_num facultatif.
    Les doublons ne sont pas réanalysés.
    """
    state = request.app.state
    if state.moteur is None:
        raise HTTPException(
            503, "Moteur indisponible. Vérifiez les artefacts et redémarrez l’API."
        )
    if not (fichier.filename or "").lower().endswith(".csv"):
        raise HTTPException(422, "Sélectionnez un fichier .csv.")
    data = fichier.file.read(state.settings.max_csv_bytes + 1)
    return import_service.importer(db, data, state.settings, state.moteur, session.id)


@router.get("/imports")
def liste_imports(db: DB, pagination: Pages) -> Page[Lot]:
    return import_repository.liste(db, pagination.page, pagination.taille)


@router.get("/imports/{id}")
def detail_import(id: Identifiant, db: DB) -> DetailImport:
    lot = db.get(ImportBatch, id)
    if not lot:
        raise HTTPException(404, "Import introuvable.")
    return import_service.detail(db, lot)
