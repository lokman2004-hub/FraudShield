from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from ..models import Alerte, Transaction
from ..schemas.dashboard import Jour, TableauDeBord


def statistiques(db: Session, import_id: int | None) -> TableauDeBord:
    # Une seule lecture pour que la série et ses totaux correspondent même pendant un import.
    jour = cast(Transaction.date, Date)
    query = (
        select(
            jour.label("jour"),
            func.count().label("transactions"),
            func.count(Alerte.id).label("alertes"),
            func.count().filter(Alerte.modele == "AE").label("ae"),
            func.count().filter(Alerte.modele == "LSTM").label("lstm"),
            func.count().filter(Alerte.modele == "Duo").label("duo"),
        )
        .select_from(Transaction)
        .outerjoin(Alerte)
        .group_by(jour)
        .order_by(jour)
    )
    if import_id is not None:
        query = query.where(Transaction.import_id == import_id)
    rows = db.execute(query).all()
    total = sum(row.transactions for row in rows)
    alertes = sum(row.alertes for row in rows)
    return TableauDeBord(
        transactions=total,
        alertes=alertes,
        taux_alertes_pct=100 * alertes / total if total else 0,
        ae_seul=sum(row.ae for row in rows),
        lstm_seul=sum(row.lstm for row in rows),
        duo=sum(row.duo for row in rows),
        evolution=[Jour.model_validate(row, from_attributes=True) for row in rows],
    )
