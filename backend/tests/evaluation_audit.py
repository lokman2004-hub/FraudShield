"""Évaluation locale facultative, sans entraînement, base ni fichier de sortie.

Depuis la racine : uv run --locked python -m backend.tests.evaluation_audit
"""

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, confusion_matrix

from backend.app.core.config import ROOT
from backend.app.services.analysis_service import Moteur
from deep_learning.preprocessing import (
    COLONNE_DATE,
    COLONNES_REQUISES,
    preparer_transactions,
)

ARTIFACTS = ROOT / "artifacts"


def index_historique(historique):
    """Retrouver les bornes par carte et par heure exacte avant chaque cible."""
    achats = historique.sort_values(["cc_num", COLONNE_DATE], kind="stable")
    indices = achats.index.to_numpy()
    achats["rang"] = np.arange(len(achats))
    premiere = achats.groupby("cc_num")["rang"].transform("min").to_numpy()
    debut_date = (
        achats.groupby(["cc_num", COLONNE_DATE])["rang"].transform("min").to_numpy()
    )
    return indices, indices.argsort(), premiere, debut_date


def scores(model, x, index, debut, taille):
    """Rejouer les lots des notebooks 03 à 05 sans matérialiser toutes les séquences."""
    fin = debut + taille
    ae = torch.from_numpy(x[debut:fin].copy())
    ae[:, 1] /= 23
    erreurs = [(v - model.autoencodeur(v)).square().mean(1) for v in ae.split(2048)]

    indices, positions, premiere, debut_date = index
    maximum = model.config_lstm["longueur_max"]
    sorties = []
    for offset in range(debut, fin, 512):
        cibles = np.arange(offset, min(offset + 512, fin))
        rangs = positions[cibles]
        # Exclure tous les achats au même instant, y compris les ex æquo.
        droite = debut_date[rangs]
        gauche = np.maximum(droite - maximum + 1, premiere[rangs])
        longueurs = droite - gauche + 1
        seq = np.zeros((len(cibles), maximum, x.shape[1]), dtype=np.float32)
        precedents = gauche[:, None] + np.arange(maximum - 1)
        lignes, colonnes = np.nonzero(precedents < droite[:, None])
        seq[lignes, colonnes] = x[indices[precedents[lignes, colonnes]]]
        seq[np.arange(len(cibles)), longueurs - 1] = x[cibles]
        logits = model.lstm(torch.from_numpy(seq), torch.from_numpy(longueurs))
        sorties.append(logits.sigmoid())
    return torch.cat(erreurs).numpy(), torch.cat(sorties).numpy()


def bilan(contexte, ae, lstm, y):
    print(
        f"{contexte} · {len(y)} achats · {y.sum()} fraudes étiquetées · "
        f"AE {ae.sum()} · LSTM {lstm.sum()} · Duo {(ae & lstm).sum()} · "
        f"alertes distinctes {(ae | lstm).sum()}"
    )


@torch.inference_mode()
def main():
    torch.set_num_threads(min(2, torch.get_num_threads()))
    model = Moteur.charger(ARTIFACTS).analyseur
    test = pd.read_csv(
        ROOT / "data/raw/fraudTest.csv",
        usecols=[*COLONNES_REQUISES, "is_fraud"],
        dtype={"cc_num": "string"},
        parse_dates=[COLONNE_DATE],
    )
    if not test[COLONNE_DATE].is_monotonic_increasing or len(test) < 1000:
        raise ValueError("Le contrôle attend le fichier Sparkov chronologique complet.")
    y_test = test.pop("is_fraud").to_numpy()
    _, x_test = preparer_transactions(test, model.parametres)
    hist = [
        pd.read_csv(
            ARTIFACTS / f"historique_{nom}.csv",
            usecols=["cc_num", COLONNE_DATE],
            dtype={"cc_num": "string"},
            parse_dates=[COLONNE_DATE],
        )
        for nom in ("train", "val")
    ]
    with np.load(ARTIFACTS / "transactions_preparees.npz") as arrays:
        x = np.concatenate([arrays["X_train"], arrays["X_val"], x_test])
        y_val = arrays["y_val"]
    historique = pd.concat([*hist, test[["cc_num", COLONNE_DATE]]], ignore_index=True)
    if (
        len(historique) != len(x)
        or len(hist[1]) != len(y_val)
        or historique.isna().any().any()
        or not historique[COLONNE_DATE].is_monotonic_increasing
        or not np.isin(y_val, [0, 1]).all()
        or not np.isin(y_test, [0, 1]).all()
    ):
        raise ValueError(
            "Vérifier l’historique, les étiquettes et les données préparées."
        )
    index = index_historique(historique)
    seuil_ae = model.config_ae["seuil_anomalie"]
    seuil_lstm = model.config_lstm["seuil_fraude"]
    val_ae, val_lstm = scores(model, x, index, len(hist[0]), len(y_val))
    legitimes = y_val == 0
    p95 = float(pd.Series(val_ae[legitimes]).quantile(0.95))
    p99 = float(np.percentile(val_lstm[legitimes], 99))
    print(f"Validation · {legitimes.sum()} achats légitimes sur {len(y_val)}")
    print(f"AE · p95 {p95} · seuil {seuil_ae}")
    print(f"LSTM · p99 {p99} · seuil {seuil_lstm}")
    if not np.allclose([p95, p99], [seuil_ae, seuil_lstm], rtol=1e-5, atol=1e-7):
        raise ValueError("Les seuils divergent des percentiles de validation.")

    ae, lstm = scores(model, x, index, len(x) - len(test), len(test))
    for n in (100, 1000):
        froid = model.analyser(test.head(n))
        bilan(
            "Sans historique préalable",
            froid.alerte_autoencodeur,
            froid.alerte_lstm,
            y_test[:n],
        )
        bilan(
            "Avec train + validation",
            ae[:n] > seuil_ae,
            lstm[:n] > seuil_lstm,
            y_test[:n],
        )
    bilan("Test avec train + validation", ae > seuil_ae, lstm > seuil_lstm, y_test)
    for nom, valeurs, seuil in (("AE", ae, seuil_ae), ("LSTM", lstm, seuil_lstm)):
        vn, fp, fn, vp = confusion_matrix(
            y_test, valeurs > seuil, labels=[0, 1]
        ).ravel()
        print(
            f"{nom} · VN {vn} · FP {fp} · FN {fn} · VP {vp} · "
            f"rappel {vp / max(vp + fn, 1):.2%} · précision {vp / max(vp + fp, 1):.2%} · "
            f"average precision {average_precision_score(y_test, valeurs):.5f}"
        )


if __name__ == "__main__":
    main()
