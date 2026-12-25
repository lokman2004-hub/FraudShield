from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr


class ResultatTransaction(BaseModel):
    carte: str = Field(description="Identifiant pseudonymisé de la carte")
    date: datetime
    montant: float
    categorie: str
    ae: float = Field(description="Erreur de reconstruction de l’autoencodeur")
    lstm: float = Field(description="Score de fraude du LSTM")
    modele: Literal["AE", "LSTM", "Duo"] | None = Field(
        description="AE pour l’autoencodeur, LSTM, Duo pour les deux, null si aucun seuil dépassé."
    )


class BilanAnalyse(BaseModel):
    import_id: int
    transactions: int
    alertes: int
    doublons: int
    apercu: list[ResultatTransaction] = Field(
        max_length=10,
        description="Dix premières transactions analysées dans l’ordre du CSV.",
    )


class ResumeImport(BaseModel):
    id: int
    date: datetime
    lignes: int
    transactions: int
    doublons: int
    alertes: int


class JourAlertes(BaseModel):
    jour: date
    n: int


class ListeImports(BaseModel):
    imports: list[ResumeImport]
    serie: list[JourAlertes]


class DetailImport(ResumeImport):
    seuil_ae: float
    seuil_lstm: float
    apercu: list[ResultatTransaction] = Field(max_length=10)


class Identifiants(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=1024)


class SessionAnalyste(BaseModel):
    id: int
    email: str
    expiration: datetime
