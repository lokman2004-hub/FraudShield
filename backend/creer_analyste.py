"""Création locale d'un analyste, sans mot de passe en argument."""

import argparse
import os
from getpass import getpass

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.db.session import make_engine
from backend.app.services.auth_service import creer_analyste


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    args = parser.parse_args()
    password = os.getenv("ANALYST_PASSWORD")
    if password is None:
        password = getpass("Mot de passe (12 caractères minimum) : ")
        if password != getpass("Confirmation : "):
            parser.error("Les mots de passe ne correspondent pas.")
    try:
        engine = make_engine(os.environ["DATABASE_URL"])
    except (SQLAlchemyError, KeyError, ValueError):
        parser.error("Vérifiez DATABASE_URL.")
    try:
        with Session(engine) as db:
            creer_analyste(db, args.email, password)
    except ValueError as exc:
        parser.error(str(exc))
    except SQLAlchemyError:
        parser.error(
            "Impossible de créer le compte. Vérifiez PostgreSQL et les migrations."
        )
    finally:
        engine.dispose()
    print("Compte analyste créé.")


if __name__ == "__main__":
    main()
