from fastapi import APIRouter, HTTPException

from ...db.session import DB
from ...models import Transaction
from ...repositories.pagination import paginer
from ...repositories.transaction_repository import resultats
from ...schemas.page import Page
from ...schemas.transaction import Resultat
from ..dependencies import Identifiant, LotFiltre, Pages

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.get("")
def liste_transactions(
    db: DB, pagination: Pages, import_id: LotFiltre = None
) -> Page[Resultat]:
    query = resultats().order_by(Transaction.date.desc(), Transaction.id.desc())
    if import_id is not None:
        query = query.where(Transaction.import_id == import_id)
    return paginer(db, query, pagination.page, pagination.taille)


@router.get("/{id}")
def detail_transaction(id: Identifiant, db: DB) -> Resultat:
    result = db.execute(resultats().where(Transaction.id == id)).mappings().first()
    if not result:
        raise HTTPException(404, "Transaction introuvable.")
    return result
