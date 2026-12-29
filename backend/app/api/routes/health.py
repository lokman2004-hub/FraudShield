from fastapi import APIRouter

router = APIRouter(tags=["Santé"])


@router.get("/health")
def sante():
    """Vérifie uniquement que l'API répond. Aucun appel à PostgreSQL ou aux modèles."""
    return {"statut": "ok"}
