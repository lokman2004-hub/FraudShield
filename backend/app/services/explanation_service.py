from math import isclose

import numpy as np
import pandas as pd
import torch
from captum.attr import IntegratedGradients

from deep_learning.preprocessing import COLONNE_DATE, preparer_transactions
from deep_learning.sequences import construire_sequences

from ..models import Transaction
from ..schemas.alert import (
    Contribution,
    DetailAutoencodeur,
    DetailLSTM,
    ErreurReconstruction,
    Explication,
    ResumeAlerte,
)
from .analysis_service import Moteur

ETAPES = 128


class ExplicationIndisponible(Exception):
    """Raison publique et contrôlée, sans valeur issue des transactions."""


def _entrees(moteur: Moteur, historique: list[Transaction]):
    model = moteur.analyseur
    n = len(historique)
    maximum = model.config_lstm["longueur_max"]
    if not 1 <= n <= maximum or any(
        a.categorie not in moteur.categories for a in historique
    ):
        raise ExplicationIndisponible(
            "La séquence est incompatible avec le prétraitement de cet import."
        )

    df = pd.DataFrame(
        [
            {
                "cc_num": a.carte,
                COLONNE_DATE: a.date,
                "amt": a.montant,
                "category": a.categorie,
            }
            for a in historique
        ]
    )
    transactions, x = preparer_transactions(df, model.parametres)
    traces = {}
    sequences, longueurs = construire_sequences(
        transactions, x, longueur_max=maximum, traces=traces
    )
    if traces[n - 1] != list(range(n)):
        raise ExplicationIndisponible(
            "La séquence rejouée diffère de celle enregistrée."
        )

    # Même normalisation float32 que dans AnalyseurFraude, uniquement pour la cible AE.
    ae = x[-1:].copy()
    ae[:, model.config_ae["indice_colonne_heure"]] /= model.config_ae["diviseur_heure"]
    return (
        torch.from_numpy(ae),
        torch.from_numpy(sequences[-1:]),
        torch.from_numpy(longueurs[-1:]),
    )


def _autoencodeur(
    moteur: Moteur, entree: torch.Tensor, alerte: ResumeAlerte
) -> DetailAutoencodeur:
    model = moteur.analyseur
    noms = model.parametres["colonnes"]
    with torch.no_grad():
        reconstruction = model.autoencodeur(entree)
        erreurs = (entree - reconstruction).square()[0]
        score = erreurs.mean().item()
    if not isclose(score, alerte.ae, abs_tol=1e-7, rel_tol=1e-5):
        raise ExplicationIndisponible(
            "Le score de l’autoencodeur ne correspond plus au score enregistré."
        )

    variables = [
        ErreurReconstruction(
            variable=noms[i],
            entree=entree[0, i].item(),
            reconstruction=reconstruction[0, i].item(),
            erreur_carree=erreurs[i].item(),
            contribution=erreurs[i].item() / len(noms),
        )
        for i in erreurs.argsort(descending=True).tolist()
    ]
    return DetailAutoencodeur(
        score=alerte.ae,
        score_rejoue=score,
        seuil=alerte.seuil_ae,
        declenche=alerte.modele in ("AE", "Duo"),
        variables=variables,
    )


def _lstm(
    moteur: Moteur,
    sequence: torch.Tensor,
    longueurs: torch.Tensor,
    alerte: ResumeAlerte,
) -> DetailLSTM:
    model = moteur.analyseur
    reference = torch.zeros_like(sequence)
    n = int(longueurs.item())
    with torch.no_grad():
        logit = model.lstm(sequence, longueurs)
        score = torch.sigmoid(logit).item()
        base = model.lstm(reference, longueurs).item()
    if not isclose(score, alerte.lstm, abs_tol=1e-5):
        raise ExplicationIndisponible(
            "Le score LSTM ne correspond plus au score enregistré."
        )

    # Le forward du LSTM renvoie le logit. La sigmoïde sert seulement au contrôle du score.
    attr, delta = IntegratedGradients(model.lstm).attribute(
        sequence,
        baselines=reference,
        additional_forward_args=(longueurs,),
        n_steps=ETAPES,
        method="gausslegendre",
        return_convergence_delta=True,
    )
    if not (torch.isfinite(attr).all() and torch.isfinite(delta).all()):
        raise ExplicationIndisponible(
            "Le calcul des gradients intégrés a produit une valeur non finie."
        )
    if torch.count_nonzero(attr[0, n:]):
        raise ExplicationIndisponible(
            "Une position de remplissage a reçu une attribution inattendue."
        )

    contributions = [
        Contribution(
            position_relative=j - n + 1, variable=col, contribution=attr[0, j, i].item()
        )
        for j in range(n)
        for i, col in enumerate(model.parametres["colonnes"])
    ]
    contributions.sort(key=lambda item: abs(item.contribution), reverse=True)
    return DetailLSTM(
        score=alerte.lstm,
        score_rejoue=score,
        seuil=alerte.seuil_lstm,
        declenche=alerte.modele in ("LSTM", "Duo"),
        etapes=ETAPES,
        longueur=n,
        longueur_max=sequence.size(1),
        logit=logit.item(),
        logit_reference=base,
        delta_convergence=delta.item(),
        contributions=contributions,
    )


def expliquer(
    moteur: Moteur, historique: list[Transaction], alerte: ResumeAlerte
) -> Explication:
    """Rejouer les deux scores avant de publier les attributions du notebook 05."""
    model = moteur.analyseur
    if alerte.seuil_ae != float(
        model.config_ae["seuil_anomalie"]
    ) or alerte.seuil_lstm != float(model.config_lstm["seuil_fraude"]):
        raise ExplicationIndisponible(
            "Les seuils du lot diffèrent des seuils des artefacts chargés."
        )
    # Le moteur compare les colonnes de scores float32 aux seuils à l'import.
    for nom, code, score, seuil in (
        ("autoencodeur", "AE", alerte.ae, alerte.seuil_ae),
        ("LSTM", "LSTM", alerte.lstm, alerte.seuil_lstm),
    ):
        if (np.float32(score) > np.float32(seuil)) != (alerte.modele in (code, "Duo")):
            raise ExplicationIndisponible(
                f"Déclenchement {nom} incohérent avec le score et le seuil enregistrés."
            )
    ae, sequence, longueurs = _entrees(moteur, historique)
    return Explication(
        detail_autoencodeur=_autoencodeur(moteur, ae, alerte),
        detail_lstm=_lstm(moteur, sequence, longueurs, alerte),
    )
