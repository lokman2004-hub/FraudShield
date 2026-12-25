from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie

from ..schemas import Identifiants, SessionAnalyste
from ..services import auth

router = APIRouter(prefix="/auth", tags=["Session"])
COOKIE = "fraudshield_session"
cookie = APIKeyCookie(name=COOKIE, auto_error=False)


def analyste(token: str | None = Depends(cookie)) -> SessionAnalyste:
    session = auth.session_active(token)
    if session is None:
        raise HTTPException(401, "Session absente ou expirée.")
    return SessionAnalyste.model_validate(session)


@router.post("/login", response_model=SessionAnalyste)
def login(body: Identifiants, request: Request, response: Response):
    result = auth.connecter(
        body.email, body.password.get_secret_value(), request.cookies.get(COOKIE)
    )
    if result is None:
        raise HTTPException(401, "Adresse e-mail ou mot de passe incorrect.")
    token, session = result
    response.set_cookie(
        COOKIE,
        token,
        max_age=auth.DUREE,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
    )
    return session


@router.get("/me")
def me(session: Annotated[SessionAnalyste, Depends(analyste)]) -> SessionAnalyste:
    return session


@router.post("/logout", status_code=204)
def logout(response: Response, token: str | None = Depends(cookie)):
    auth.revoquer(token)
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
