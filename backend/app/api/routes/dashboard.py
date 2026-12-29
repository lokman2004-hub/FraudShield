from fastapi import APIRouter

from ...db.session import DB
from ...schemas.dashboard import TableauDeBord
from ...services.dashboard_service import statistiques
from ..dependencies import LotFiltre

router = APIRouter(tags=["Tableau de bord"])


@router.get("/dashboard")
def tableau_de_bord(db: DB, import_id: LotFiltre = None) -> TableauDeBord:
    """Totaux et taux en pourcentage, par jour d'achat actif. AE seul, LSTM seul et Duo sont disjoints."""
    return statistiques(db, import_id)
