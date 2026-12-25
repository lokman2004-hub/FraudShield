from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from ..database import db
from ..schemas import DetailImport, ListeImports

router = APIRouter(prefix="/imports", tags=["Imports"])

COLONNES = "id, date, lignes, transactions, lignes - transactions AS doublons, alertes"


@router.get("", response_model=ListeImports)
def liste_imports():
    """Lister les lots récents en premier et les alertes par jour d’achat."""
    with db.connect() as conn:
        lots = conn.execute(text(f"SELECT {COLONNES} FROM imports ORDER BY id DESC"))
        serie = conn.execute(
            text("""
            SELECT date::date AS jour, count(*) AS n
            FROM achats JOIN alertes USING(id)
            GROUP BY 1 ORDER BY 1
        """)
        )
        return {"imports": lots.mappings().all(), "serie": serie.mappings().all()}


@router.get(
    "/{id}",
    response_model=DetailImport,
    responses={404: {"description": "Import introuvable"}},
)
def detail_import(id: int):
    """Consulter les compteurs, seuils et dix premiers achats enregistrés du lot."""
    with db.connect() as conn:
        lot = (
            conn.execute(
                text(f"""
            SELECT {COLONNES}, seuil_ae, seuil_lstm FROM imports WHERE id = :id
        """),
                {"id": id},
            )
            .mappings()
            .one_or_none()
        )
        if lot is None:
            raise HTTPException(404, "Import introuvable.")
        apercu = (
            conn.execute(
                text("""
            SELECT carte, date, montant, categorie, ae, lstm, modele
            FROM achats LEFT JOIN alertes USING(id)
            WHERE import_id = :id ORDER BY id LIMIT 10
        """),
                {"id": id},
            )
            .mappings()
            .all()
        )
        return {**lot, "apercu": apercu}
