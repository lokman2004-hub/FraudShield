import streamlit as st

from frontend.components import tables
from frontend.components.cards import model_score
from frontend.components.filters import lot_filter, lot_from_url
from frontend.components.layout import panel

with panel("transactions"):
    lot = lot_filter(lot_from_url())
    rows = tables.page(
        "transactions", {"import_id": lot} if lot else {}, tables.transactions
    )
    if rows:
        lookup = {r["id"]: r for r in rows}
        identifiant = st.selectbox(
            "Examiner une transaction",
            list(lookup),
            format_func=lambda i: f"Transaction n° {i}",
        )
        row = lookup[identifiant]
        a, b = st.columns(2)
        with a:
            model_score(
                "LSTM", row["lstm"], row["seuil_lstm"], row["modele"] in ("LSTM", "Duo")
            )
        with b:
            model_score(
                "Autoencodeur",
                row["ae"],
                row["seuil_ae"],
                row["modele"] in ("AE", "Duo"),
            )
        if row["modele"]:
            st.page_link(
                "views/alert_detail.py",
                label="Voir l’alerte et les explications",
                icon=":material/policy:",
                query_params={"id": identifiant},
            )
