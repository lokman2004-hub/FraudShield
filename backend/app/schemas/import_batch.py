from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .transaction import Resultat


class Lot(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: datetime
    analyste_id: int | None
    lignes: int
    transactions: int
    doublons: int
    alertes: int
    seuil_ae: float
    seuil_lstm: float


class DetailImport(Lot):
    apercu: list[Resultat]


class BilanAnalyse(DetailImport):
    import_id: int
