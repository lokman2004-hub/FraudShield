from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query
from fastapi.security import APIKeyCookie

from ..core.security import COOKIE, fingerprint
from ..db.session import DB
from ..repositories import user_repository
from ..schemas.auth import SessionActive

Identifiant = Annotated[int, Path(ge=1, le=2**63 - 1)]
LotFiltre = Annotated[int | None, Query(ge=1, le=2**63 - 1)]
Token = Annotated[str | None, Depends(APIKeyCookie(name=COOKIE, auto_error=False))]


def analyste(db: DB, token: Token) -> SessionActive:
    user = user_repository.active(db, fingerprint(token)) if token else None
    if not user:
        raise HTTPException(401, "Session absente ou expirée.")
    return SessionActive.model_validate(user)


AnalysteActif = Annotated[SessionActive, Depends(analyste)]


class Pagination:
    def __init__(
        self,
        page: int = Query(1, ge=1, le=10**9),
        taille: int = Query(20, ge=1, le=100),
    ):
        self.page = page
        self.taille = taille


Pages = Annotated[Pagination, Depends()]
