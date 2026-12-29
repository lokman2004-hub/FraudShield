from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def paginer(db: Session, query: Select, page: int, taille: int, *, scalars=False):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.execute(query.offset((page - 1) * taille).limit(taille))
    items = rows.scalars().all() if scalars else rows.mappings().all()
    return {"total": total, "page": page, "taille": taille, "items": items}
