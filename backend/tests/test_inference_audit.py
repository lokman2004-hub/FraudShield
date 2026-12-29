"""Contrôles CPU sur les poids locaux, sans entraînement ni connexion SQL."""

import json
import shutil

import numpy as np
import pandas as pd
import pytest
import torch

from backend.app.core.config import ROOT
from backend.app.services.analysis_service import Moteur
from deep_learning.preprocessing import COLONNE_DATE, preparer_transactions
from deep_learning.sequences import construire_sequences

ARTIFACTS = ROOT / "artifacts"


def test_entrees_et_scores_sans_etiquette():
    moteur = Moteur.charger(ARTIFACTS)
    model = moteur.analyseur
    categories = sorted(moteur.categories)
    n = len(categories)
    # Une carte distincte par ligne pour reproduire chaque sortie sans historique.
    df = pd.DataFrame(
        {
            "cc_num": [f"carte-{i}" for i in range(n)],
            COLONNE_DATE: pd.date_range("2020-01-01 01:00", periods=n, freq="h"),
            "category": categories,
            "amt": np.arange(n) * 50.0,
        }
    )
    params = model.parametres
    montants = (df.amt - params["moyenne_montant"]) / params["ecart_type_montant"]
    attendu = np.column_stack((montants, np.arange(1, n + 1), np.eye(n))).astype(
        "float32"
    )
    _, x = preparer_transactions(df, params)
    np.testing.assert_array_equal(x, attendu)

    sans, _ = moteur.analyser(df)
    for etiquette in (0, 1):
        avec, _ = moteur.analyser(df.assign(is_fraud=etiquette))
        pd.testing.assert_frame_equal(avec.drop(columns="is_fraud"), sans)

    with torch.inference_mode():
        # Référence indépendante sans remplissage, une seule position réelle.
        seq = torch.from_numpy(attendu).unsqueeze(1)
        logits = model.lstm(seq, torch.ones(n, dtype=torch.long))
        ae = torch.from_numpy(attendu.copy())
        ae[:, 1] /= 23
        erreurs = (ae - model.autoencodeur(ae)).square().mean(1)
    np.testing.assert_allclose(sans.score_fraude, logits.sigmoid().numpy(), atol=1e-6)
    np.testing.assert_allclose(sans.score_anomalie, erreurs.numpy(), atol=1e-7)


def test_seuils_stricts(monkeypatch):
    moteur = Moteur.charger(ARTIFACTS)
    model = moteur.analyseur
    achat = pd.DataFrame(
        [
            {
                "cc_num": "A",
                COLONNE_DATE: "2020-01-01 01:00:00",
                "category": "home",
                "amt": 240,
            }
        ]
    )
    scores, _ = moteur.analyser(achat)
    monkeypatch.setitem(
        model.config_lstm, "seuil_fraude", float(scores.score_fraude[0])
    )
    monkeypatch.setitem(
        model.config_ae, "seuil_anomalie", float(scores.score_anomalie[0])
    )
    au_seuil, _ = moteur.analyser(achat)
    assert not au_seuil.alerte_lstm[0] and not au_seuil.alerte_autoencodeur[0]


def test_sequences_par_carte_hors_ordre():
    # La cible A à 11h ne doit voir ni B à 9h, ni A à 12h. Les deux
    # transactions A à 8h sont indépendantes et restent dans l'ordre du lot.
    df = pd.DataFrame(
        {
            "cc_num": ["A", "B", "A", "A", "A", "A"],
            COLONNE_DATE: pd.to_datetime(["2020-01-01"] * 6)
            + pd.to_timedelta([11, 9, 8, 12, 8, 10], unit="h"),
        }
    )
    x = np.arange(1, 7, dtype=np.float32).reshape(-1, 1)
    traces = {}
    sequences, longueurs = construire_sequences(df, x, longueur_max=4, traces=traces)
    assert traces == {
        0: [2, 4, 5, 0],
        1: [1],
        2: [2],
        3: [4, 5, 0, 3],
        4: [4],
        5: [2, 4, 5],
    }
    for i, indices in traces.items():
        n = len(indices)
        assert longueurs[i] == n
        np.testing.assert_array_equal(sequences[i, :n], x[indices])
        assert not sequences[i, n:].any()


@pytest.mark.parametrize("defaut", ["permutation", "longueur", "poids", "indice"])
def test_refus_artefacts_incoherents(tmp_path, defaut):
    for name in ("pretraitement.json", "autoencodeur.pt", "lstm.pt"):
        shutil.copyfile(ARTIFACTS / name, tmp_path / name)
    if defaut == "permutation":
        path = tmp_path / "pretraitement.json"
        params = json.loads(path.read_text())
        cols = params["colonnes"]
        cols[2], cols[3] = cols[3], cols[2]
        path.write_text(json.dumps(params))
    else:
        path = tmp_path / ("autoencodeur.pt" if defaut == "indice" else "lstm.pt")
        config = torch.load(path, weights_only=True, map_location="cpu")
        if defaut == "longueur":
            config["longueur_max"] = 7.5
        elif defaut == "indice":
            config["indice_colonne_heure"] = 1.0
        else:
            config["poids"]["classifieur.bias"][0] = float("nan")
        torch.save(config, path)
    with pytest.raises(ValueError, match="incompatibles"):
        Moteur.charger(tmp_path)
