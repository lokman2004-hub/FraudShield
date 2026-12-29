from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base


class Analyste(Base):
    __tablename__ = "analystes"
    __table_args__ = (CheckConstraint("email = lower(trim(email))"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    mot_de_passe_hash: Mapped[str]


class SessionAnalyste(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("sessions_expiration", "expiration"),
        Index("sessions_analyste", "analyste_id"),
    )

    empreinte: Mapped[bytes] = mapped_column(primary_key=True)
    analyste_id: Mapped[int] = mapped_column(
        ForeignKey("analystes.id", ondelete="CASCADE")
    )
    expiration: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    analyste: Mapped[Analyste] = relationship()
