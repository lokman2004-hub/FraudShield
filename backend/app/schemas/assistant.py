from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints

Texte = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
]


class EtatAssistant(BaseModel):
    disponible: bool
    message: str
    documents: bool = Field(
        default=False, description="La recherche documentaire peut être utilisée."
    )
    modele: str | None = Field(default=None, description="LLM local configuré.")


class Question(BaseModel):
    question: Texte
    precedentes: list[Texte] = Field(
        default=[],
        max_length=4,
        description="Dernières questions de l’utilisateur, pour comprendre « cette alerte ». Le serveur ne conserve rien.",
    )


class Source(BaseModel):
    numero: int = Field(description="Renvoi [n] dans la réponse.")
    reference: str = Field(description="Identifiant stable du passage.")
    fichier: str
    titre: str | None
    organisme: str | None
    date: str | None
    origine: str | None
    page: int = Field(description="Position dans le PDF, à partir de 1.")
    extrait: str
    score: float = Field(description="Proximité de sens, pas une preuve de pertinence.")
    citee: bool = Field(description="La réponse renvoie à ce passage.")


class DonneesConsultees(BaseModel):
    outil: str = Field(description="Outil MCP appelé.")
    parametres: dict[str, Any]
    resultat: dict[str, Any]


class ReponseAssistant(BaseModel):
    type: Literal["donnees", "documents", "mixte", "clarification", "sans_resultat"] = (
        Field(description="Origine réelle des éléments utilisés.")
    )
    reponse: str
    donnees: list[DonneesConsultees] = []
    sources: list[Source] = []
    limites: list[str] = []
    modele: str
