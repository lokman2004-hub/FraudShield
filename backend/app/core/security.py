import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

COOKIE = "fraudshield_session"
hasher = PasswordHasher()
# Un utilisateur inconnu entraîne aussi une vérification Argon2.
dummy_hash = hasher.hash(secrets.token_urlsafe())


def verify(encoded: str | None, password: str) -> bool:
    try:
        return hasher.verify(encoded or dummy_hash, password) and encoded is not None
    except VerifyMismatchError:
        return False


def fingerprint(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def pseudonym(secret: bytes, value: str) -> str:
    return hmac.digest(secret, value.encode(), "sha256").hex()
