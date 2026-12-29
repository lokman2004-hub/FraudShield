"""Contrôles de forme, sans inférence ni interrogation de la base."""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal

from frontend.utils.formatters import CATEGORIES

REQUIRED = ("cc_num", "trans_date_trans_time", "amt", "category")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")


class InvalidCSV(ValueError):
    pass


def preview(content: bytes):
    try:
        reader = csv.reader(
            io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True
        )
        header = next(reader, [])
        if not header:
            raise InvalidCSV(
                "Fichier vide. Sélectionnez un CSV contenant des transactions."
            )
        missing = [key for key in REQUIRED if key not in header]
        if missing:
            raise InvalidCSV("Colonnes manquantes — " + ", ".join(missing))
        if len(set(header)) != len(header):
            raise InvalidCSV("Plusieurs colonnes portent le même nom.")
        positions = [header.index(name) for name in REQUIRED]
        rows = []
        count = 0
        for record in reader:
            count += 1
            prefix = f"Ligne {reader.line_num} — "
            if len(record) != len(header):
                raise InvalidCSV(
                    prefix
                    + "nombre de champs incorrect. Utilisez la virgule comme séparateur."
                )
            card, date, amount, category = [record[i].strip() for i in positions]
            if not all((card, date, amount, category)):
                raise InvalidCSV(prefix + "valeur obligatoire manquante.")
            if not card.isascii() or not card.isdigit():
                raise InvalidCSV(
                    prefix + "la colonne cc_num doit contenir uniquement des chiffres."
                )
            try:
                if not DATE_PATTERN.fullmatch(date):
                    raise ValueError
                datetime.fromisoformat(date)
            except ValueError:
                raise InvalidCSV(
                    prefix + "date invalide. Format attendu AAAA-MM-JJ HH:MM:SS."
                ) from None
            if (
                not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", amount)
                or Decimal(amount) > 10**15
            ):
                raise InvalidCSV(
                    prefix
                    + "montant invalide. Utilisez un nombre positif ou nul avec un point décimal."
                )
            if category not in CATEGORIES:
                raise InvalidCSV(
                    prefix
                    + "catégorie Sparkov inconnue. Consultez la liste des catégories acceptées."
                )
            if count <= 5:
                rows.append(
                    {
                        "Date et heure": date,
                        "Montant (USD)": float(amount),
                        "Catégorie": CATEGORIES[category],
                    }
                )
        if not count:
            raise InvalidCSV("Le fichier contient un en-tête sans transaction.")
        return count, rows
    except (csv.Error, UnicodeError):
        raise InvalidCSV(
            "CSV illisible. Vérifiez l’encodage UTF-8 et les guillemets."
        ) from None
