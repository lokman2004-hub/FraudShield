from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Modele = Literal["AE", "LSTM", "Duo"]


class Achat(BaseModel):
    id: int
    date: datetime
    montant: float
    categorie: str


class Resultat(Achat):
    import_id: int
    ae: float
    lstm: float
    modele: Modele | None
    seuil_ae: float
    seuil_lstm: float
