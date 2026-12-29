from fastapi import APIRouter, HTTPException, Request, Response

from ...core.security import COOKIE
from ...db.session import DB
from ...schemas.auth import Identifiants, SessionActive
from ...services import auth_service
from ..dependencies import AnalysteActif, Token

router = APIRouter(prefix="/auth", tags=["Session"])


@router.post("/login")
def connexion(
    body: Identifiants, request: Request, response: Response, db: DB
) -> SessionActive:
    minutes = request.app.state.settings.session_minutes
    result = auth_service.connecter(db, body, request.cookies.get(COOKIE, ""), minutes)
    if not result:
        raise HTTPException(401, "Adresse e-mail ou mot de passe incorrect.")
    token, session = result
    response.set_cookie(
        COOKIE,
        token,
        max_age=minutes * 60,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
    )
    return session


@router.get("/me")
def session_en_cours(session: AnalysteActif) -> SessionActive:
    return session


@router.post("/logout", status_code=204)
def deconnexion(db: DB, token: Token, response: Response):
    if token:
        auth_service.deconnecter(db, token)
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
