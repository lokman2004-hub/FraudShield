"""Création locale d'un analyste, sans mot de passe en argument."""

import argparse
import os
from getpass import getpass

from backend.app.services.auth import creer_analyste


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
        creer_analyste(args.email, password)
    except ValueError as exc:
        parser.error(str(exc))
    print("Compte analyste créé.")


if __name__ == "__main__":
    main()
