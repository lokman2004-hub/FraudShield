import secrets
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..core.security import fingerprint, hasher, verify
from ..models import SessionAnalyste
from ..repositories import user_repository as users
from ..schemas.auth import Identifiants, SessionActive


def creer_analyste(db: Session, email: str, password: str):
    email = email.strip().lower()
    if not 12 <= len(password) <= 1024 or not password.strip():
        raise ValueError("Choisissez un mot de passe de 12 à 1024 caractères.")
    try:
        Identifiants(email=email, password=password)
    except ValidationError:
        raise ValueError("Adresse e-mail invalide.") from None
    if users.create(db, email, hasher.hash(password)) is None:
        raise ValueError("Un analyste utilise déjà cette adresse.")
    db.commit()


def connecter(
    db: Session, body: Identifiants, ancien: str, minutes: int
) -> tuple[str, SessionActive] | None:
    user = users.find(db, body.email.lower())
    if not verify(
        user.mot_de_passe_hash if user else None, body.password.get_secret_value()
    ):
        return None
    token = secrets.token_urlsafe(32)
    users.revoke(db, fingerprint(ancien))
    expiration = datetime.now(UTC) + timedelta(minutes=minutes)
    db.add(
        SessionAnalyste(
            empreinte=fingerprint(token), analyste_id=user.id, expiration=expiration
        )
    )
    db.commit()
    return token, SessionActive(id=user.id, email=user.email, expiration=expiration)


def deconnecter(db: Session, token: str):
    users.revoke(db, fingerprint(token))
    db.commit()
