from pathlib import Path

import pandas as pd
import torch

from deep_learning.models.autoencoder import Autoencodeur
from deep_learning.models.lstm import ModeleLSTM
from deep_learning.preprocessing import charger_parametres, preparer_transactions
from deep_learning.sequences import construire_sequences


class AnalyseurFraude:
    def __init__(self, dossier_artifacts: Path):
        self.parametres = charger_parametres(
            dossier_artifacts / "pretraitement.json"
        )

        self.config_ae = torch.load(
            dossier_artifacts / "autoencodeur.pt",
            map_location="cpu",
            weights_only=True,
        )
        self.autoencodeur = Autoencodeur(self.config_ae["nombre_variables"])
        self.autoencodeur.load_state_dict(self.config_ae["poids"])
        self.autoencodeur.eval()

        self.config_lstm = torch.load(
            dossier_artifacts / "lstm.pt",
            map_location="cpu",
            weights_only=True,
        )
        self.lstm = ModeleLSTM(
            self.config_lstm["nombre_variables"],
            self.config_lstm["taille_cachee"],
        )
        self.lstm.load_state_dict(self.config_lstm["poids"])
        self.lstm.eval()

    def analyser(self, transactions: pd.DataFrame, *, traces=None) -> pd.DataFrame:
        resultats, X = preparer_transactions(transactions, self.parametres)

        # Seul l’autoencodeur utilise l’heure ramenée entre 0 et 1.
        X_ae = X.copy()
        indice_heure = self.config_ae["indice_colonne_heure"]
        X_ae[:, indice_heure] /= self.config_ae["diviseur_heure"]

        sequences, longueurs = construire_sequences(
            resultats, X, traces=traces, longueur_max=self.config_lstm["longueur_max"]
        )

        scores_ae = []
        scores_lstm = []

        with torch.inference_mode():
            for debut in range(0, len(X), 512):
                lot = slice(debut, debut + 512)

                entrees_ae = torch.from_numpy(X_ae[lot])
                reconstruction = self.autoencodeur(entrees_ae)
                scores_ae.append(
                    (entrees_ae - reconstruction).square().mean(dim=1)
                )

                logits = self.lstm(
                    torch.from_numpy(sequences[lot]),
                    torch.from_numpy(longueurs[lot]),
                )
                scores_lstm.append(torch.sigmoid(logits))

        resultats["score_anomalie"] = torch.cat(scores_ae).numpy()
        resultats["score_fraude"] = torch.cat(scores_lstm).numpy()
        resultats["alerte_autoencodeur"] = (
            resultats["score_anomalie"] > self.config_ae["seuil_anomalie"]
        )
        resultats["alerte_lstm"] = (
            resultats["score_fraude"] > self.config_lstm["seuil_fraude"]
        )
        resultats["alerte"] = (
            resultats["alerte_autoencodeur"] | resultats["alerte_lstm"]
        )

        return resultats