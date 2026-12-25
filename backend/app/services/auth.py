import hashlib
import os
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import text

from ..database import db

DUREE = int(os.getenv("SESSION_MINUTES", "480")) * 60
if DUREE <= 0:
    raise ValueError("SESSION_MINUTES doit être positif.")

hasher = PasswordHasher()
# Garder une vérification Argon2 même si le compte est inconnu.
hash_factice = hasher.hash(secrets.token_urlsafe())


def empreinte(token):
    return hashlib.sha256(token.encode()).digest()


def creer_analyste(email, password):
    email = email.strip().lower()
    if (
        len(email) > 254
        or email.count("@") != 1
        or not all(email.split("@"))
        or any(c.isspace() for c in email)
    ):
        raise ValueError("Adresse e-mail invalide.")
    if not 12 <= len(password) <= 1024 or not password.strip():
        raise ValueError("Choisissez un mot de passe de 12 à 1024 caractères.")
    encoded = hasher.hash(password)
    with db.begin() as conn:
        identifiant = conn.scalar(
            text("""
            INSERT INTO analystes (email,mot_de_passe_hash) VALUES (:email,:hash)
            ON CONFLICT (email) DO NOTHING RETURNING id
        """),
            {"email": email, "hash": encoded},
        )
        if identifiant is None:
            raise ValueError("Un analyste utilise déjà cette adresse.")


def connecter(email, password, ancien):
    with db.connect() as conn:
        user = (
            conn.execute(
                text("""
            SELECT id,email,mot_de_passe_hash FROM analystes WHERE email=:email
        """),
                {"email": email.strip().lower()},
            )
            .mappings()
            .first()
        )
    try:
        hasher.verify(user["mot_de_passe_hash"] if user else hash_factice, password)
    except VerifyMismatchError:
        return None
    if not user:
        return None
    token = secrets.token_urlsafe(32)
    with db.begin() as conn:
        conn.execute(
            text("DELETE FROM sessions WHERE expiration<=now() OR empreinte=:old"),
            {"old": empreinte(ancien or "")},
        )
        expiration = conn.scalar(
            text("""
            INSERT INTO sessions(empreinte,analyste_id,expiration)
            VALUES (:token,:id,now()+make_interval(secs => :duree)) RETURNING expiration
        """),
            {"token": empreinte(token), "id": user["id"], "duree": DUREE},
        )
    return token, {"id": user["id"], "email": user["email"], "expiration": expiration}


def session_active(token):
    if not token:
        return None
    with db.connect() as conn:
        return (
            conn.execute(
                text("""
            SELECT a.id,a.email,s.expiration FROM sessions s JOIN analystes a ON a.id=s.analyste_id
            WHERE s.empreinte=:token AND s.expiration>now()
        """),
                {"token": empreinte(token)},
            )
            .mappings()
            .first()
        )


def revoquer(token):
    if token:
        with db.begin() as conn:
            conn.execute(
                text("DELETE FROM sessions WHERE empreinte=:token"),
                {"token": empreinte(token)},
            )
