import hashlib
import logging
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from fastapi import HTTPException

from deep_learning.scoring import AnalyseurFraude

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Moteur:
    analyseur: AnalyseurFraude
    version: str
    categories: frozenset[str]

    @classmethod
    def charger(cls, dossier: Path):
        # Même empreinte que les imports créés avant la migration 003.
        files = ("autoencodeur.pt", "lstm.pt", "pretraitement.json")
        version = hashlib.sha256(
            b"".join((dossier / name).read_bytes() for name in files)
        ).hexdigest()
        model = AnalyseurFraude(dossier)
        params, ae, lstm = model.parametres, model.config_ae, model.config_lstm
        cols = params["colonnes"]
        if not (
            len(set(cols))
            == len(cols)
            == ae["nombre_variables"]
            == lstm["nombre_variables"]
            and cols[:2] == ["montant_standardise", "heure"]
            and len(cols) > 2
            and all(isinstance(c, str) and c.startswith("cat_") for c in cols[2:])
            # Le notebook 02 utilise get_dummies sur les libellés Sparkov
            # textuels. Les poids attendent ces indicateurs en ordre lexical.
            and cols[2:] == sorted(cols[2:])
            and isfinite(params["moyenne_montant"])
            and 0 < params["ecart_type_montant"] < float("inf")
            and type(ae["indice_colonne_heure"]) is int
            and ae["indice_colonne_heure"] == 1
            and ae["diviseur_heure"] == 23
            and type(lstm["longueur_max"]) is int
            and 1 <= lstm["longueur_max"] <= 10
            and 0 <= lstm["seuil_fraude"] <= 1
            and 0 <= ae["seuil_anomalie"] < float("inf")
            and all(
                torch.isfinite(param).all().item()
                for module in (model.autoencodeur, model.lstm)
                for param in module.parameters()
            )
        ):
            raise ValueError("Paramètres des modèles incompatibles.")
        return cls(model, version, frozenset(c[4:] for c in cols[2:]))

    def analyser(self, donnees: pd.DataFrame):
        traces = {}
        try:
            scores = self.analyseur.analyser(donnees, traces=traces)
            if not np.isfinite(scores[["score_anomalie", "score_fraude"]]).all().all():
                raise ValueError("Score non fini.")
        except (
            RuntimeError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            ArithmeticError,
        ) as exc:
            log.error("Échec du calcul des scores (%s).", type(exc).__name__)
            raise HTTPException(
                500, "Échec du calcul des scores. Import annulé."
            ) from None
        return scores, traces


def declencheur(ae: bool, lstm: bool) -> str | None:
    if ae and lstm:
        return "Duo"
    if ae:
        return "AE"
    return "LSTM" if lstm else None
