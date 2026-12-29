from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import Analyste, SessionAnalyste


def create(db: Session, email: str, encoded: str) -> int | None:
    return db.scalar(
        insert(Analyste)
        .values(email=email, mot_de_passe_hash=encoded)
        .on_conflict_do_nothing(index_elements=[Analyste.email])
        .returning(Analyste.id)
    )


def find(db: Session, email: str) -> Analyste | None:
    return db.scalar(select(Analyste).where(Analyste.email == email))


def active(db: Session, key: bytes):
    return (
        db.execute(
            select(Analyste.id, Analyste.email, SessionAnalyste.expiration)
            .join(SessionAnalyste)
            .where(
                SessionAnalyste.empreinte == key,
                SessionAnalyste.expiration > func.now(),
            )
        )
        .mappings()
        .first()
    )


def revoke(db: Session, key: bytes):
    db.execute(
        delete(SessionAnalyste).where(
            (SessionAnalyste.empreinte == key)
            | (SessionAnalyste.expiration <= func.now())
        )
    )
