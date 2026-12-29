import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import Select

from ...db.session import DB
from ...repositories import alert_repository
from ...repositories.pagination import paginer
from ...schemas.alert import DetailAlerte, ResumeAlerte
from ...schemas.page import Page
from ...schemas.transaction import Modele
from ...services import alert_service, pdf_service
from ..dependencies import Identifiant, LotFiltre, Pages

router = APIRouter(prefix="/alertes", tags=["Alertes"])


def filtrer(
    import_id: LotFiltre = None,
    debut: date | None = None,
    fin: date | None = None,
    modele: Modele | None = None,
    tri: Literal["date", "montant", "ae", "lstm"] = "date",
    asc: bool = False,
):
    if debut and fin and debut > fin:
        raise HTTPException(422, "La date de fin précède la date de début.")
    return alert_repository.filtrer(import_id, debut, fin, modele, tri, asc)


Filtre = Annotated[Select, Depends(filtrer)]


@router.get("")
def liste_alertes(db: DB, pagination: Pages, query: Filtre) -> Page[ResumeAlerte]:
    """Filtrer sur les dates d'achat incluses et le déclencheur exact."""
    return paginer(db, query, pagination.page, pagination.taille)


@router.get(
    "/export.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def exporter(db: DB, query: Filtre):
    """Exporter toutes les alertes du filtre, sans identifiant de carte."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    rows = db.execute(query)
    writer.writerow(rows.keys())
    writer.writerows(rows)
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=alertes.csv"},
    )


@router.get(
    "/{id}",
    responses={
        401: {"description": "Session requise"},
        404: {"description": "Alerte introuvable"},
    },
)
def detail_alerte(id: Identifiant, db: DB, request: Request) -> DetailAlerte:
    """Consulter la séquence et les explications des deux scores.

    Les contributions de l’autoencodeur se somment au score moyen. Celles du
    LSTM expliquent la variation du logit par rapport à une séquence nulle.
    Si le rejeu échoue, la réponse 200 fournit les scores archivés,
    explication à null et la raison dans indisponibilite.
    """
    return alert_service.detail(db, id, request.app.state.moteur)


@router.get(
    "/{id}/pdf",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}},
        401: {"description": "Session requise"},
        404: {"description": "Alerte introuvable"},
    },
)
def telecharger_fiche(id: Identifiant, db: DB, request: Request):
    """Télécharger la fiche avec les contributions principales ou le motif de leur indisponibilité."""
    alerte = alert_service.detail(db, id, request.app.state.moteur)
    return Response(
        pdf_service.fiche(alerte),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="alerte-{id}.pdf"'},
    )
