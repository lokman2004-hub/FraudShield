from datetime import date

from sqlalchemy import Date, cast, select
from sqlalchemy.orm import Session

from ..models import Alerte, ImportBatch, Transaction
from .transaction_repository import resultats


def filtrer(
    lot: int | None,
    debut: date | None,
    fin: date | None,
    modele: str | None,
    tri: str,
    asc: bool,
):
    query = resultats().where(Alerte.id.is_not(None))
    if lot is not None:
        query = query.where(Transaction.import_id == lot)
    if debut is not None:
        query = query.where(Transaction.date >= debut)
    if fin is not None:
        query = query.where(cast(Transaction.date, Date) <= fin)
    if modele is not None:
        query = query.where(Alerte.modele == modele)
    column = {
        "date": Transaction.date,
        "montant": Transaction.montant,
        "ae": Transaction.ae,
        "lstm": Transaction.lstm,
    }[tri]
    return query.order_by(column.asc() if asc else column.desc(), Transaction.id)


def charger(db: Session, identifiant: int):
    query = resultats().add_columns(
        ImportBatch.date.label("date_import"), ImportBatch.version, Alerte.sequence
    )
    return db.execute(query.where(Alerte.id == identifiant)).mappings().first()


def historique(db: Session, ids: list[int]) -> list[Transaction]:
    rows = db.scalars(select(Transaction).where(Transaction.id.in_(ids)))
    achats = {a.id: a for a in rows}
    return [achats[i] for i in ids if i in achats]


def sequence_attendue(db: Session, cible: Transaction, maximum: int) -> list[int]:
    """Contrôle indépendant de la trace, limité aux lots déjà présents au scoring."""
    query = (
        select(Transaction.id)
        .where(
            Transaction.carte == cible.carte,
            Transaction.import_id <= cible.import_id,
            Transaction.date < cible.date,
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(maximum - 1)
    )
    return [*reversed(db.scalars(query).all()), cible.id]
