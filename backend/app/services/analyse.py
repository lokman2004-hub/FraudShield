import hmac
import json
import os

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import text

from deep_learning.preprocessing import (
    COLONNE_DATE,
    COLONNES_REQUISES,
    valider_transactions,
)
from deep_learning.scoring import AnalyseurFraude

from ..database import db

secret = os.environ["CARD_SECRET"].encode()


def digest(value):
    return hmac.new(secret, value.encode(), "sha256").hexdigest()


def lire(f, moteur):
    try:
        df = pd.read_csv(
            f,
            dtype=str,
            keep_default_na=False,
            usecols=lambda c: c in [*COLONNES_REQUISES, "trans_num"],
        )
    except (ValueError, UnicodeError):
        raise HTTPException(422, "CSV UTF-8 illisible ou vide.")
    try:
        df = valider_transactions(df, format_date="%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    for c in ("cc_num", "category"):
        if df[c].str.strip().eq("").any():
            raise HTTPException(422, f"Valeur vide dans la colonne {c}.")
    df["cc_num"] = df.cc_num.str.strip().map(digest)
    if not df.category.isin(
        [c[4:] for c in moteur.parametres["colonnes"] if c.startswith("cat_")]
    ).all():
        raise HTTPException(422, "Catégorie Sparkov inconnue.")
    if not df.amt.between(0, 1e15).all():
        raise HTTPException(422, "Montant invalide ou hors limites.")
    if "trans_num" not in df:
        df["trans_num"] = ""
    df["cle"] = [
        digest("id:" + t.strip() if t.strip() else json.dumps([c, str(d), float(a), k]))
        for t, c, d, a, k in df[["trans_num", *COLONNES_REQUISES]].itertuples(
            index=False, name=None
        )
    ]
    return df.drop(columns="trans_num")


def historique_utile(conn, nouveaux, limite):
    """Pour chaque carte, conserver les antécédents du premier achat et les achats intercalés."""
    bornes = nouveaux.groupby("cc_num")[COLONNE_DATE].agg(["min", "max"])
    # Les ex æquo du premier achat peuvent précéder une autre cible du lot.
    # Le tri par id préserve leur ordre d'insertion lors du tri stable du moteur.
    return (
        conn.execute(
            text("""
        SELECT a.id, a.carte AS cc_num, a.date AS trans_date_trans_time,
               a.montant AS amt, a.categorie AS category
        FROM unnest(CAST(:cartes AS text[]), CAST(:debuts AS timestamp[]),
                    CAST(:fins AS timestamp[])) AS b(carte, debut, fin)
        CROSS JOIN LATERAL (
            (SELECT id, carte, date, montant, categorie FROM achats
             WHERE carte = b.carte AND date < b.debut
             ORDER BY date DESC, id DESC LIMIT :limite)
            UNION ALL
            SELECT id, carte, date, montant, categorie FROM achats
            WHERE carte = b.carte AND date >= b.debut AND date < b.fin
        ) AS a
        ORDER BY a.id
    """),
            {
                "cartes": bornes.index.tolist(),
                "debuts": [d.to_pydatetime() for d in bornes["min"]],
                "fins": [d.to_pydatetime() for d in bornes["max"]],
                "limite": limite,
            },
        )
        .mappings()
        .all()
    )


def analyser_lot(df: pd.DataFrame, moteur: AnalyseurFraude, version: str):
    with db.begin() as conn:
        # Sérialiser les imports pour lire un historique cohérent après déduplication.
        conn.execute(text("select pg_advisory_xact_lock(78342)"))
        connus = set(
            conn.scalars(
                text("select cle from achats where cle=any(:cles)"),
                {"cles": df.cle.tolist()},
            )
        )
        nouveaux = df[~df.cle.isin(connus)].drop_duplicates("cle")
        lot = conn.scalar(
            text("""insert into imports(lignes,transactions,alertes,seuil_ae,seuil_lstm,version)
        values(:n,:m,0,:a,:l,:v) returning id"""),
            {
                "n": len(df),
                "m": len(nouveaux),
                "a": float(moteur.config_ae["seuil_anomalie"]),
                "l": float(moteur.config_lstm["seuil_fraude"]),
                "v": version,
            },
        )
        bilan = {
            "import_id": lot,
            "transactions": len(nouveaux),
            "doublons": len(df) - len(nouveaux),
            "alertes": 0,
            "apercu": [],
        }
        if nouveaux.empty:
            return bilan
        anciens = historique_utile(
            conn, nouveaux, moteur.config_lstm["longueur_max"] - 1
        )
        ids = [r["id"] for r in anciens]
        donnees = pd.concat(
            [pd.DataFrame(anciens).drop(columns="id", errors="ignore"), nouveaux],
            ignore_index=True,
        )
        traces = {}
        scores = moteur.analyser(donnees, traces=traces).iloc[len(ids) :]
        rows = []
        alertes = []
        for i, r in zip(scores.index, scores.itertuples()):
            row = {
                "cle": r.cle,
                "carte": r.cc_num,
                "date": r.trans_date_trans_time.to_pydatetime(),
                "montant": float(r.amt),
                "categorie": r.category,
                "ae": r.score_anomalie,
                "lstm": r.score_fraude,
                "lot": lot,
            }
            rows.append(row)
            modele = (
                ("Duo" if r.alerte_lstm else "AE")
                if r.alerte_autoencodeur
                else ("LSTM" if r.alerte_lstm else None)
            )
            if modele:
                alertes.append({"id": i, "modele": modele, "sequence": traces[i]})
            if len(rows) <= 10:
                bilan["apercu"].append(
                    {
                        "carte": r.cc_num,
                        "date": row["date"],
                        "montant": row["montant"],
                        "categorie": row["categorie"],
                        "ae": row["ae"],
                        "lstm": row["lstm"],
                        "modele": modele,
                    }
                )
        conn.execute(
            text("""insert into achats(cle,carte,date,montant,categorie,ae,lstm,import_id)
        values(:cle,:carte,:date,:montant,:categorie,:ae,:lstm,:lot)"""),
            rows,
        )
        mapping = dict(
            conn.execute(
                text("select cle,id from achats where import_id=:lot"), {"lot": lot}
            ).all()
        )
        ids.extend(mapping[r["cle"]] for r in rows)
        if alertes:
            conn.execute(
                text("insert into alertes values(:id,:modele,:sequence)"),
                [
                    {
                        "id": ids[a["id"]],
                        "modele": a["modele"],
                        "sequence": [ids[j] for j in a["sequence"]],
                    }
                    for a in alertes
                ],
            )
            conn.execute(
                text("update imports set alertes=:n where id=:lot"),
                {"n": len(alertes), "lot": lot},
            )
        bilan["alertes"] = len(alertes)
        return bilan
