"""Fonctions de lecture proposées à l'assistant.

Elles réutilisent les services existants. Chaque appel ouvre une transaction
PostgreSQL en lecture seule et revérifie la session de l'analyste. Aucune ne
reçoit de SQL ni ne renvoie de pseudonyme ou de numéro de carte.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.datastructures import State

from ..core.security import fingerprint
from ..models import ImportBatch, Transaction
from ..repositories import alert_repository, user_repository
from ..repositories.transaction_repository import resultats
from ..services import alert_service, dashboard_service
from .controles import masquer_cartes
from .erreurs import ErreurAssistant, ErreurOutil

DECLENCHEURS = {
    "AE": "autoencodeur seul",
    "LSTM": "LSTM seul",
    "Duo": "LSTM et autoencodeur",
    None: "aucun",
}
# Mêmes libellés que l'interface. Une catégorie inconnue garde son nom d'origine.
CATEGORIES = {
    "entertainment": "Divertissement",
    "food_dining": "Restauration",
    "gas_transport": "Carburant et transport",
    "grocery_net": "Courses en ligne",
    "grocery_pos": "Courses en magasin",
    "health_fitness": "Santé et sport",
    "home": "Maison",
    "kids_pets": "Enfants et animaux",
    "misc_net": "Divers en ligne",
    "misc_pos": "Divers en magasin",
    "personal_care": "Soins personnels",
    "shopping_net": "Shopping en ligne",
    "shopping_pos": "Shopping en magasin",
    "travel": "Voyage",
}
TERMES = 5  # Contributions XAI transmises au LLM. La fiche complète reste dans l'application.


@contextmanager
def acces(state: State, jeton: str | None) -> Iterator[Session]:
    with Session(state.db) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        if not jeton or not user_repository.active(db, fingerprint(jeton)):
            raise ErreurOutil("session", "Session absente ou expirée.")
        yield db


class Statistiques(BaseModel):
    perimetre: str
    transactions_analysees: int
    alertes_total: int = Field(description="Transactions signalées, comptées une fois.")
    taux_alertes_pct: float = Field(description="Part signalée, pas un taux de fraude.")
    alertes_declenchees_par_lstm: int = Field(description="LSTM seul et les deux.")
    alertes_declenchees_par_autoencodeur: int
    dont_lstm_seul: int
    dont_autoencodeur_seul: int
    dont_les_deux_modeles: int
    nombre_imports: int | None = None


class BilanImport(BaseModel):
    import_id: int
    date_import: str
    lignes: int
    nouvelles_transactions: int
    doublons: int
    alertes: int
    seuil_lstm: float
    seuil_autoencodeur: float
    est_le_dernier_import: bool


class ScoreModele(BaseModel):
    score: float
    seuil: float
    seuil_depasse: bool


class Analyse(BaseModel):
    transaction_id: int
    import_id: int
    date_achat: str
    montant_usd: float
    categorie: str
    est_une_alerte: bool
    declenchee_par: str
    signalee_par_les_deux_modeles: bool
    lstm: ScoreModele
    autoencodeur: ScoreModele


class ContributionLSTM(BaseModel):
    achat: str
    variable: str
    contribution: float
    effet: Literal["augmente le score", "diminue le score", "aucun effet"]


class ContributionReconstruction(BaseModel):
    variable: str
    contribution: float


class ExplicationAlerte(Analyse):
    explication_disponible: bool
    motif_indisponibilite: str | None = None
    achats_dans_la_sequence: int | None = None
    principales_contributions_lstm: list[ContributionLSTM] = []
    principales_erreurs_autoencodeur: list[ContributionReconstruction] = []
    limites: list[str] = []


class PassageTrouve(BaseModel):
    reference: str = Field(description="Identifiant stable du passage.")
    fichier: str
    titre: str | None
    organisme: str | None
    date: str | None
    origine: str | None
    page: int = Field(description="Position dans le PDF, à partir de 1.")
    texte: str
    score: float = Field(description="Proximité de sens, pas une preuve de pertinence.")


class ResultatRecherche(BaseModel):
    passages: list[PassageTrouve]


def _date(valeur: datetime) -> str:
    return valeur.strftime("%d/%m/%Y %H:%M")


def _variable(nom: str) -> str:
    if nom.startswith("cat_"):
        return "catégorie " + CATEGORIES.get(nom[4:], nom[4:])
    return {"montant_standardise": "montant", "heure": "heure de l’achat"}.get(nom, nom)


def _scores(row) -> dict[str, ScoreModele]:
    # Le déclencheur archivé fait foi, sans refaire la comparaison des flottants.
    return {
        nom: ScoreModele(
            score=round(row[code], 6),
            seuil=round(row["seuil_" + code], 6),
            seuil_depasse=row["modele"] in (code.upper(), "Duo"),
        )
        for nom, code in (("lstm", "lstm"), ("autoencodeur", "ae"))
    }


def _analyse(row) -> Analyse:
    return Analyse(
        transaction_id=row["id"],
        import_id=row["import_id"],
        date_achat=_date(row["date"]),
        montant_usd=round(row["montant"], 2),
        categorie=CATEGORIES.get(row["categorie"], row["categorie"]),
        est_une_alerte=row["modele"] is not None,
        declenchee_par=DECLENCHEURS[row["modele"]],
        signalee_par_les_deux_modeles=row["modele"] == "Duo",
        **_scores(row),
    )


def statistiques(
    state: State, jeton: str | None, import_id: int | None
) -> Statistiques:
    with acces(state, jeton) as db:
        if import_id is not None and db.get(ImportBatch, import_id) is None:
            raise ErreurOutil("introuvable", f"L’import {import_id} n’existe pas.")
        data = dashboard_service.statistiques(db, import_id)
        imports = (
            db.scalar(select(func.count()).select_from(ImportBatch))
            if import_id is None
            else None
        )
    return Statistiques(
        perimetre=f"import {import_id}" if import_id else "toute la base",
        transactions_analysees=data.transactions,
        alertes_total=data.alertes,
        taux_alertes_pct=round(data.taux_alertes_pct, 2),
        alertes_declenchees_par_lstm=data.lstm_seul + data.duo,
        alertes_declenchees_par_autoencodeur=data.ae_seul + data.duo,
        dont_lstm_seul=data.lstm_seul,
        dont_autoencodeur_seul=data.ae_seul,
        dont_les_deux_modeles=data.duo,
        nombre_imports=imports,
    )


def bilan_import(state: State, jeton: str | None, import_id: int | None) -> BilanImport:
    with acces(state, jeton) as db:
        dernier = db.scalar(select(func.max(ImportBatch.id)))
        lot = db.get(ImportBatch, import_id or dernier) if dernier else None
        if lot is None:
            raise ErreurOutil(
                "introuvable",
                f"L’import {import_id} n’existe pas."
                if import_id
                else "Aucun import enregistré.",
            )
        return BilanImport(
            import_id=lot.id,
            date_import=_date(lot.date),
            lignes=lot.lignes,
            nouvelles_transactions=lot.transactions,
            doublons=lot.doublons,
            alertes=lot.alertes,
            seuil_lstm=round(lot.seuil_lstm, 6),
            seuil_autoencodeur=round(lot.seuil_ae, 6),
            est_le_dernier_import=lot.id == dernier,
        )


def transaction(state: State, jeton: str | None, transaction_id: int) -> Analyse:
    with acces(state, jeton) as db:
        query = resultats().where(Transaction.id == transaction_id)
        row = db.execute(query).mappings().first()
    if not row:
        raise ErreurOutil(
            "introuvable", f"La transaction {transaction_id} n’existe pas."
        )
    return _analyse(row)


def alerte(state: State, jeton: str | None, alerte_id: int) -> Analyse:
    with acces(state, jeton) as db:
        row = alert_repository.charger(db, alerte_id)
    if not row:
        raise ErreurOutil("introuvable", f"L’alerte {alerte_id} n’existe pas.")
    return _analyse(row)


def explication(state: State, jeton: str | None, alerte_id: int) -> ExplicationAlerte:
    with acces(state, jeton) as db:
        try:
            detail = alert_service.detail(db, alerte_id, state.moteur)
        except HTTPException:
            raise ErreurOutil(
                "introuvable", f"L’alerte {alerte_id} n’existe pas."
            ) from None
    result = ExplicationAlerte(
        **_analyse(detail.model_dump()).model_dump(),
        explication_disponible=detail.explication is not None,
        motif_indisponibilite=detail.indisponibilite,
    )
    if detail.explication is None:
        return result
    lstm = detail.explication.detail_lstm
    ae = detail.explication.detail_autoencodeur
    result.achats_dans_la_sequence = lstm.longueur
    result.principales_contributions_lstm = [
        ContributionLSTM(
            achat="achat examiné"
            if c.position_relative == 0
            else f"{-c.position_relative} achat(s) avant",
            variable=_variable(c.variable),
            contribution=round(c.contribution, 4),
            effet={
                "positif": "augmente le score",
                "négatif": "diminue le score",
                "nul": "aucun effet",
            }[c.signe],
        )
        for c in lstm.contributions[:TERMES]
    ]
    result.principales_erreurs_autoencodeur = [
        ContributionReconstruction(
            variable=_variable(v.variable), contribution=round(v.contribution, 6)
        )
        for v in ae.variables[:TERMES]
    ]
    result.limites = [lstm.limite, ae.limite]
    return result


def documents(state: State, jeton: str | None, requete: str) -> ResultatRecherche:
    with acces(state, jeton):
        pass  # La recherche ne lit pas PostgreSQL, mais exige la même session.
    try:
        trouves = state.recherche.passages(requete)
    except ErreurAssistant as exc:
        raise ErreurOutil("indisponible", str(exc)) from None
    return ResultatRecherche(
        passages=[
            PassageTrouve(
                reference=p.id,
                texte=masquer_cartes(p.texte),
                score=round(score, 3),
                **p.model_dump(
                    include={"fichier", "titre", "organisme", "date", "origine", "page"}
                ),
            )
            for p, score in trouves
        ]
    )
