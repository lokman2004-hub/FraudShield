from fastapi import APIRouter, Request, UploadFile

from ..schemas import BilanAnalyse
from ..services.analyse import analyser_lot, lire

router = APIRouter()


@router.post("/analyser", response_model=BilanAnalyse, tags=["Analyse"])
def analyser(request: Request, fichier: UploadFile):
    """Analyser un CSV UTF-8 séparé par des virgules.

    Colonnes obligatoires : cc_num, trans_date_trans_time (AAAA-MM-JJ HH:MM:SS),
    amt et category. Les colonnes trans_num et is_fraud sont facultatives.
    Les transactions déjà enregistrées sont exclues de l’analyse et de l’aperçu.
    """
    state = request.app.state
    transactions = lire(fichier.file, state.engine)
    return analyser_lot(transactions, state.engine, state.version)
