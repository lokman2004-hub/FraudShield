import itertools
import logging

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..repositories import alert_repository
from ..schemas.alert import DetailAlerte
from ..schemas.transaction import Achat
from .analysis_service import Moteur
from .explanation_service import ExplicationIndisponible, expliquer

log = logging.getLogger(__name__)


def detail(db: Session, identifiant: int, moteur: Moteur | None) -> DetailAlerte:
    row = alert_repository.charger(db, identifiant)
    if not row:
        raise HTTPException(404, "Alerte introuvable.")
    result = DetailAlerte(**row, historique=[])
    ids = row["sequence"]
    achats = alert_repository.historique(db, ids)
    if (
        not achats
        or len(achats) != len(ids)
        or ids[-1] != identifiant
        or len(set(ids)) != len(ids)
        or any(
            a.carte != achats[-1].carte
            or a.date >= achats[-1].date
            or a.import_id > result.import_id
            for a in achats[:-1]
        )
        or any((a.date, a.id) > (b.date, b.id) for a, b in itertools.pairwise(achats))
    ):
        result.indisponibilite = "Séquence incomplète ou incohérente avec la carte, la date ou le lot de la cible."
        return result

    if moteur and row["version"] == moteur.version:
        maximum = moteur.analyseur.config_lstm["longueur_max"]
        if ids != alert_repository.sequence_attendue(db, achats[-1], maximum):
            result.indisponibilite = "Les achats enregistrés ne correspondent plus à l’historique disponible lors de l’import."
            return result

    result.historique = [Achat.model_validate(a, from_attributes=True) for a in achats]
    if moteur is None:
        result.indisponibilite = (
            "Moteur indisponible. Vérifiez les artefacts puis redémarrez le serveur."
        )
        return result
    if row["version"] != moteur.version:
        result.indisponibilite = (
            "La version des artefacts chargés diffère de celle de l’import."
        )
        return result

    try:
        result.explication = expliquer(moteur, achats, result)
    except ExplicationIndisponible as exc:
        result.indisponibilite = str(exc)
    except (
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ArithmeticError,
        AssertionError,
    ) as exc:
        log.error("Erreur de calcul XAI (%s).", type(exc).__name__)
        result.indisponibilite = "Erreur pendant le calcul des explications. Les scores enregistrés restent disponibles."
    return result
