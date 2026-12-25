import json
from pathlib import Path

import numpy as np
import pandas as pd

COLONNE_DATE = "trans_date_trans_time"
COLONNES_REQUISES = ["cc_num", COLONNE_DATE, "amt", "category"]


def charger_parametres(chemin: Path) -> dict:
    """Charger les paramètres calculés sur l’entraînement."""
    return json.loads(chemin.read_text(encoding="utf-8"))


def valider_transactions(
    transactions: pd.DataFrame, *, format_date: str | None = None
) -> pd.DataFrame:
    """Valider les colonnes et convertir les dates et montants avant analyse."""
    manquantes = [col for col in COLONNES_REQUISES if col not in transactions.columns]
    if manquantes:
        raise ValueError(f"Colonnes manquantes : {', '.join(manquantes)}")
    if transactions.empty:
        raise ValueError("Le fichier ne contient aucune transaction.")

    transactions = transactions.copy()
    transactions[COLONNE_DATE] = pd.to_datetime(
        transactions[COLONNE_DATE], errors="coerce", format=format_date
    )
    if transactions[COLONNE_DATE].isna().any():
        raise ValueError("Certaines dates sont manquantes ou invalides.")

    transactions["amt"] = pd.to_numeric(transactions["amt"], errors="coerce")
    if not np.isfinite(transactions["amt"].to_numpy(dtype="float64")).all():
        raise ValueError("Montant invalide ou manquant.")

    return transactions


def preparer_transactions(
    transactions: pd.DataFrame, parametres: dict
) -> tuple[pd.DataFrame, np.ndarray]:
    """Préparer les transactions et leurs variables dans le même ordre."""
    transactions = valider_transactions(transactions)

    variables = pd.DataFrame(
        {
            "montant_standardise": (
                (transactions["amt"] - parametres["moyenne_montant"])
                / parametres["ecart_type_montant"]
            ),
            "heure": transactions[COLONNE_DATE].dt.hour,
        },
        index=transactions.index,
    )

    categories = pd.get_dummies(transactions["category"], prefix="cat", dtype="float32")
    X = (
        pd.concat([variables, categories], axis=1)
        .reindex(columns=parametres["colonnes"], fill_value=0)
        .to_numpy(dtype="float32")
    )

    return transactions, X
