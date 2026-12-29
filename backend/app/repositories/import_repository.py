from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import ImportBatch
from .pagination import paginer


def verrouiller(db: Session):
    # Libéré au commit ou au rollback. Les imports lisent le dernier historique validé.
    db.execute(text("SELECT pg_advisory_xact_lock(78342)"))


def liste(db: Session, page: int, taille: int):
    return paginer(
        db,
        select(ImportBatch).order_by(ImportBatch.id.desc()),
        page,
        taille,
        scalars=True,
    )
