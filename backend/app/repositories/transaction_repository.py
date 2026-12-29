from sqlalchemy import any_, insert, select, text
from sqlalchemy.orm import Session

from deep_learning.preprocessing import COLONNE_DATE

from ..models import Alerte, ImportBatch, Transaction


def resultats():
    # Projection explicite pour ne jamais sortir les pseudonymes ou les clés.
    return (
        select(
            Transaction.id,
            Transaction.date,
            Transaction.import_id,
            Transaction.montant,
            Transaction.categorie,
            Transaction.ae,
            Transaction.lstm,
            Alerte.modele,
            ImportBatch.seuil_ae,
            ImportBatch.seuil_lstm,
        )
        .select_from(Transaction)
        .join(ImportBatch)
        .outerjoin(Alerte)
    )


def apercu(db: Session, lot: int):
    query = (
        resultats()
        .where(Transaction.import_id == lot)
        .order_by(Transaction.id)
        .limit(10)
    )
    return db.execute(query).mappings().all()


def cles_connues(db: Session, cles: list[str]) -> set[str]:
    return set(db.scalars(select(Transaction.cle).where(Transaction.cle == any_(cles))))


def enregistrer(db: Session, rows: list[dict]) -> list[int]:
    # L'ordre de RETURNING n'est pas garanti sans tri explicite.
    db.execute(insert(Transaction), rows)
    mapping = dict(
        db.execute(
            select(Transaction.cle, Transaction.id).where(
                Transaction.import_id == rows[0]["import_id"]
            )
        ).all()
    )
    return [mapping[r["cle"]] for r in rows]


def historique_utile(db: Session, nouveaux, limite, max_rows):
    """Pour chaque carte, conserver les antécédents du premier achat et les achats intercalés."""
    bornes = nouveaux.groupby("cc_num")[COLONNE_DATE].agg(["min", "max"])
    # Les ex æquo du premier achat peuvent précéder une autre cible du lot.
    # Le tri par id préserve leur ordre d'insertion lors du tri stable du moteur.
    return (
        db.execute(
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
        ORDER BY a.id LIMIT :max_rows
    """),
            {
                "cartes": bornes.index.tolist(),
                "debuts": [d.to_pydatetime() for d in bornes["min"]],
                "fins": [d.to_pydatetime() for d in bornes["max"]],
                "limite": limite,
                "max_rows": max_rows + 1,
            },
        )
        .mappings()
        .all()
    )
