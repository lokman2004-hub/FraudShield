from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session


def make_engine(url: str) -> Engine:
    try:
        return create_engine(url, pool_pre_ping=True, hide_parameters=True)
    except (ArgumentError, ValueError):
        raise ValueError("DATABASE_URL invalide.") from None


def get_db(request: Request) -> Iterator[Session]:
    # Chaque opération d'écriture valide explicitement sa transaction.
    with Session(request.app.state.db, expire_on_commit=False) as session:
        yield session


DB = Annotated[Session, Depends(get_db)]
