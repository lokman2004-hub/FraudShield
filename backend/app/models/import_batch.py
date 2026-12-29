from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, func
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base


class ImportBatch(Base):
    __tablename__ = "imports"
    __table_args__ = (
        CheckConstraint(
            "lignes >= transactions AND transactions >= alertes AND alertes >= 0",
            name="compteurs_valides",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    analyste_id: Mapped[int | None] = mapped_column(ForeignKey("analystes.id"))
    lignes: Mapped[int]
    transactions: Mapped[int]
    alertes: Mapped[int]
    seuil_ae: Mapped[float]
    seuil_lstm: Mapped[float]
    version: Mapped[str]

    @property
    def doublons(self) -> int:
        return self.lignes - self.transactions
