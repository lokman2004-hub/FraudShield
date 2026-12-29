from sqlalchemy import ARRAY, BigInteger, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base
from .transaction import Transaction


class Alerte(Base):
    __tablename__ = "alertes"
    __table_args__ = (
        CheckConstraint("modele IN ('AE','LSTM','Duo')"),
        CheckConstraint("cardinality(sequence) BETWEEN 1 AND 10"),
        Index("declencheur", "modele"),
    )

    id: Mapped[int] = mapped_column(ForeignKey("achats.id"), primary_key=True)
    achat: Mapped[Transaction] = relationship()
    modele: Mapped[str]
    sequence: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
