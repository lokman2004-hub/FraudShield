from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base
from .import_batch import ImportBatch


class Transaction(Base):
    __tablename__ = "achats"
    __table_args__ = (
        CheckConstraint("montant >= 0"),
        Index("historique", "carte", "date", "id"),
        Index("lot", "import_id"),
        Index("periode", "date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cle: Mapped[str] = mapped_column(unique=True)
    carte: Mapped[str]
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"))
    lot: Mapped[ImportBatch] = relationship()
    date: Mapped[datetime]
    montant: Mapped[float]
    categorie: Mapped[str]
    ae: Mapped[float]
    lstm: Mapped[float]
