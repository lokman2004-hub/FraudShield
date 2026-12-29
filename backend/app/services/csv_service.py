import csv
import io
import json
from decimal import Decimal

import pandas as pd
from fastapi import HTTPException

from deep_learning.preprocessing import (
    COLONNE_DATE,
    COLONNES_REQUISES,
    valider_transactions,
)

from ..core.config import Settings
from ..core.security import pseudonym


def lire_csv(data: bytes, config: Settings, categories: frozenset[str]) -> pd.DataFrame:
    if len(data) > config.max_csv_bytes:
        raise HTTPException(413, f"Limite de {config.max_csv_bytes} octets dépassée.")
    try:
        reader = csv.reader(
            io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
        )
        header = next(reader, [])
        if not header:
            raise HTTPException(422, "Fichier CSV vide.")
        if len(header) != len(set(header)):
            raise HTTPException(422, "Le CSV contient des colonnes en double.")
        missing = [c for c in COLONNES_REQUISES if c not in header]
        if missing:
            raise HTTPException(422, "Colonnes manquantes : " + ", ".join(missing))
        columns = [*COLONNES_REQUISES]
        if "trans_num" in header:
            columns.append("trans_num")
        positions = [header.index(c) for c in columns]
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise HTTPException(
                    422, f"Ligne {reader.line_num} mal formée. Vérifiez les virgules."
                )
            if len(rows) >= config.max_csv_rows:
                raise HTTPException(
                    413, f"Limite de {config.max_csv_rows} transactions dépassée."
                )
            rows.append([row[i].strip() for i in positions])
    except (csv.Error, UnicodeError):
        raise HTTPException(
            422, "CSV UTF-8 illisible. Vérifiez l’encodage et les guillemets."
        ) from None

    if not rows:
        raise HTTPException(422, "Le fichier ne contient aucune transaction.")
    df = pd.DataFrame(rows, columns=columns, dtype=str)
    for col, pattern, message in (
        ("cc_num", r"[0-9]+", "Numéro de carte manquant ou non numérique."),
        (
            COLONNE_DATE,
            r"(?!0000)[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-5][0-9]:[0-5][0-9]",
            "Date attendue au format AAAA-MM-JJ HH:MM:SS.",
        ),
        (
            "amt",
            r"[0-9]+(?:\.[0-9]+)?",
            "Montant positif ou nul attendu, avec point décimal.",
        ),
    ):
        if not df[col].str.fullmatch(pattern).all():
            raise HTTPException(422, message)
    if not df.category.isin(categories).all():
        raise HTTPException(
            422,
            "Catégorie Sparkov inconnue. Valeurs acceptées : "
            + ", ".join(sorted(categories)),
        )
    # Au voisinage de 10¹⁵, l'arrondi en float peut effacer un centime excédentaire.
    if any(Decimal(amount) > 10**15 for amount in df.amt):
        raise HTTPException(422, "Montant hors limites.")
    # Éviter la limite de conversion en entier de pandas sur un long préfixe
    # de zéros. Conserver au moins un chiffre avant le point décimal.
    df["amt"] = df.amt.str.replace(r"^0+([0-9])", r"\1", regex=True)
    try:
        df = valider_transactions(df, format_date="%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    df["cc_num"] = df.cc_num.map(lambda card: pseudonym(config.card_secret, card))
    if "trans_num" not in df:
        df["trans_num"] = ""
    # Conserver le format de clé historique, y compris la représentation du montant.
    df["cle"] = [
        pseudonym(
            config.card_secret,
            "id:" + ref
            if ref
            else json.dumps([card, str(date), float(amount), category]),
        )
        for card, date, amount, category, ref in df.itertuples(index=False, name=None)
    ]
    return df.drop(columns="trans_num")
