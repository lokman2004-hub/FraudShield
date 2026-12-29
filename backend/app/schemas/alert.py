from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat, computed_field

from .transaction import Achat, Modele, Resultat


class ResumeAlerte(Resultat):
    modele: Modele


class ErreurReconstruction(BaseModel):
    variable: str
    entree: FiniteFloat
    reconstruction: FiniteFloat
    erreur_carree: FiniteFloat = Field(description="Écart au carré avant division.")
    contribution: FiniteFloat = Field(
        description="Erreur carrée divisée par le nombre de variables. La somme redonne le score moyen."
    )


class Contribution(BaseModel):
    position_relative: int = Field(
        le=0,
        description="0 désigne la cible, −1 son achat précédent. Le remplissage est exclu.",
    )
    variable: str
    contribution: FiniteFloat = Field(
        description="Contribution signée au logit par rapport à la référence."
    )

    @computed_field
    @property
    def signe(self) -> Literal["positif", "négatif", "nul"]:
        if self.contribution == 0:
            return "nul"
        return "positif" if self.contribution > 0 else "négatif"


class ScoreExplique(BaseModel):
    score: FiniteFloat = Field(description="Score enregistré lors de l’import.")
    score_rejoue: FiniteFloat = Field(
        description="Score recalculé sur les entrées de l’alerte."
    )
    seuil: FiniteFloat
    declenche: bool = Field(description="Ce modèle a déclenché l’alerte à l’import.")


class DetailAutoencodeur(ScoreExplique):
    methode: str = "Moyenne des erreurs quadratiques de reconstruction sur les variables transformées."
    limite: str = "Une erreur élevée indique une mauvaise reconstruction. Elle ne démontre ni fraude ni causalité."
    variables: list[ErreurReconstruction] = Field(
        description="Toutes les variables, par contribution décroissante, sans regroupement."
    )


class DetailLSTM(ScoreExplique):
    methode: str = "Integrated Gradients avec Captum, quadrature de Gauss-Legendre."
    sortie_expliquee: Literal["logit"] = "logit"
    reference: str = (
        "Séquence de zéros de même longueur réelle, avec le même remplissage."
    )
    limite: str = "La référence est artificielle. Les contributions dépendent de ce choix et ne sont ni des probabilités ni des preuves de causalité."
    etapes: int
    longueur: int = Field(description="Achats réels, cible comprise.")
    longueur_max: int
    logit: FiniteFloat
    logit_reference: FiniteFloat
    delta_convergence: FiniteFloat = Field(
        description="Somme des contributions moins la variation du logit. Un petit écart mesure la cohérence numérique globale, sans valider chaque attribution."
    )
    contributions: list[Contribution] = Field(
        description="Toutes les positions réelles et toutes les variables, par valeur absolue décroissante."
    )


class Explication(BaseModel):
    detail_autoencodeur: DetailAutoencodeur
    detail_lstm: DetailLSTM

    # Préserver les aperçus historiques sans dupliquer les calculs.
    @computed_field
    @property
    def autoencodeur(self) -> list[ErreurReconstruction]:
        """Les cinq plus grandes erreurs de reconstruction."""
        return self.detail_autoencodeur.variables[:5]

    @computed_field
    @property
    def lstm(self) -> list[Contribution]:
        """Les huit contributions les plus fortes en valeur absolue."""
        return self.detail_lstm.contributions[:8]

    @computed_field
    @property
    def ecart_approximation(self) -> float:
        """Valeur absolue du delta de convergence de Captum."""
        return abs(self.detail_lstm.delta_convergence)

    @computed_field
    @property
    def limite(self) -> str:
        return self.detail_lstm.limite


class DetailAlerte(ResumeAlerte):
    date_import: datetime
    historique: list[Achat] = Field(
        description="Séquence enregistrée, cible en dernier. Liste vide si l’historique est incohérent."
    )
    explication: Explication | None = Field(
        default=None,
        description="Deux scores expliqués séparément si la trace et les modèles permettent de les reproduire.",
    )
    indisponibilite: str | None = Field(
        default=None, description="Raison de l’absence d’explication."
    )
