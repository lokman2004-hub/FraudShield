from datetime import date

from pydantic import BaseModel, Field


class Jour(BaseModel):
    jour: date
    transactions: int
    alertes: int


class TableauDeBord(BaseModel):
    transactions: int
    alertes: int
    taux_alertes_pct: float = Field(
        description="100 × alertes / transactions uniques. Zéro si la base est vide."
    )
    ae_seul: int
    lstm_seul: int
    duo: int
    evolution: list[Jour]
