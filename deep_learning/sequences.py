import numpy as np
import pandas as pd

from deep_learning.preprocessing import COLONNE_DATE


def construire_sequences(
    transactions: pd.DataFrame,
    X: np.ndarray,
    longueur_max: int = 10, *, traces: dict | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Construire une séquence LSTM par transaction, dans l’ordre du CSV."""
    if len(transactions) != len(X):
        raise ValueError("Les transactions et les variables doivent être alignées.")
    if longueur_max < 1:
        raise ValueError("La longueur maximale doit être positive.")

    sequences = np.zeros(
        (len(X), longueur_max, X.shape[1]), dtype=np.float32
    )
    longueurs = np.ones(len(X), dtype=np.int64)

    # Chaque transaction commence avec elle-même comme seul achat connu.
    sequences[:, 0] = X

    # Numéroter les lignes pour retrouver leur position dans X après le tri.
    historique = transactions[["cc_num", COLONNE_DATE]].reset_index(drop=True)
    historique = historique.sort_values(COLONNE_DATE, kind="stable")

    for _, achats in historique.groupby("cc_num", sort=False):
        indices = achats.index.to_numpy()
        dates = achats[COLONNE_DATE].to_numpy()

        # Pour chaque achat, trouver le début des achats au même instant.
        # Les achats à cet instant sont exclus de son historique.
        fins_historiques = np.searchsorted(dates, dates, side="left")

        for cible, fin in zip(indices, fins_historiques):
            debut = max(0, fin - (longueur_max - 1))
            precedents = indices[debut:fin]
            if traces is not None:
                traces[int(cible)] = [*precedents.tolist(), int(cible)]
            nombre_precedents = len(precedents)

            sequences[cible, :nombre_precedents] = X[precedents]
            sequences[cible, nombre_precedents] = X[cible]
            longueurs[cible] = nombre_precedents + 1

    return sequences, longueurs