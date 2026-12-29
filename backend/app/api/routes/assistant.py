from fastapi import APIRouter, Request

from ...db.session import DB
from ...schemas.assistant import EtatAssistant, Question, ReponseAssistant
from ...services import assistant_service
from ..dependencies import Token

router = APIRouter(tags=["Assistant"])


@router.get("/assistant")
def etat_assistant(request: Request) -> EtatAssistant:
    """Indique si le LLM local répond et si la recherche documentaire est prête."""
    return assistant_service.etat(request.app.state)


@router.post(
    "/assistant/questions",
    responses={
        401: {"description": "Session requise"},
        503: {"description": "Ollama ne répond pas"},
    },
)
def poser_question(
    corps: Question, request: Request, db: DB, jeton: Token
) -> ReponseAssistant:
    """Répondre à partir des données FraudShield, des documents indexés, ou des deux.

    Lecture seule. Le champ `type` indique l’origine des éléments utilisés. Les
    sources sont vides si aucun document n’a servi.
    """
    # La session est déjà vérifiée. Rendre la connexion avant l'attente du LLM.
    db.close()
    return assistant_service.repondre(request.app.state, jeton, corps)
