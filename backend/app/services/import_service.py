import pandas as pd
from fastapi import HTTPException
from sqlalchemy import insert
from sqlalchemy.orm import Session

from ..core.config import Settings
from ..models import Alerte, ImportBatch
from ..repositories import import_repository
from ..repositories import transaction_repository as achats
from ..schemas.import_batch import BilanAnalyse, DetailImport, Lot
from .analysis_service import Moteur, declencheur
from .csv_service import lire_csv


def detail(db: Session, lot: ImportBatch) -> DetailImport:
    return DetailImport(
        **Lot.model_validate(lot).model_dump(), apercu=achats.apercu(db, lot.id)
    )


def enregistrer_scores(
    db: Session, lot: ImportBatch, nouveaux: pd.DataFrame, moteur: Moteur, max_rows: int
):
    anciens = achats.historique_utile(
        db, nouveaux, moteur.analyseur.config_lstm["longueur_max"] - 1, max_rows
    )
    if len(anciens) > max_rows:
        raise HTTPException(
            413, "Historique trop volumineux. Réduisez la période du lot."
        )
    ids = [a["id"] for a in anciens]
    donnees = pd.concat(
        [pd.DataFrame(anciens).drop(columns="id", errors="ignore"), nouveaux],
        ignore_index=True,
    )
    scores, traces = moteur.analyser(donnees)
    rows, alertes = [], []
    # Les indices de traces portent sur l'ensemble historique + nouvelles lignes.
    for r in scores.iloc[len(ids) :].itertuples():
        rows.append(
            {
                "cle": r.cle,
                "carte": r.cc_num,
                "date": r.trans_date_trans_time.to_pydatetime(),
                "montant": float(r.amt),
                "categorie": r.category,
                "ae": r.score_anomalie,
                "lstm": r.score_fraude,
                "import_id": lot.id,
            }
        )
        modele = declencheur(r.alerte_autoencodeur, r.alerte_lstm)
        if modele:
            alertes.append((r.Index, modele))
    ids.extend(achats.enregistrer(db, rows))
    if alertes:
        db.execute(
            insert(Alerte),
            [
                {
                    "id": ids[i],
                    "modele": modele,
                    "sequence": [ids[j] for j in traces[i]],
                }
                for i, modele in alertes
            ],
        )
    lot.alertes = len(alertes)


def importer(
    db: Session, data: bytes, config: Settings, moteur: Moteur, auteur: int
) -> BilanAnalyse:
    df = lire_csv(data, config, moteur.categories)
    import_repository.verrouiller(db)
    connus = achats.cles_connues(db, df.cle.tolist())
    nouveaux = df[~df.cle.isin(connus)].drop_duplicates("cle")
    lot = ImportBatch(
        lignes=len(df),
        transactions=len(nouveaux),
        alertes=0,
        analyste_id=auteur,
        version=moteur.version,
        seuil_ae=float(moteur.analyseur.config_ae["seuil_anomalie"]),
        seuil_lstm=float(moteur.analyseur.config_lstm["seuil_fraude"]),
    )
    db.add(lot)
    db.flush()
    if not nouveaux.empty:
        enregistrer_scores(db, lot, nouveaux, moteur, config.max_csv_rows)
    bilan = BilanAnalyse(import_id=lot.id, **detail(db, lot).model_dump())
    db.commit()
    return bilan
