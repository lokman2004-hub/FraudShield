import streamlit as st

from frontend.components import tables
from frontend.components.explanations import model_explanation
from frontend.components.filters import alert_filters
from frontend.components.layout import panel
from frontend.utils.formatters import CATEGORIES, MODELS, date_time

DUO = "Détectée par les deux modèles"


def detection_table(rows, detector):
    field = detector.lower()
    score = "Score LSTM" if detector == "LSTM" else "Score d’anomalie"
    threshold = "Seuil LSTM" if detector == "LSTM" else "Seuil AE"
    st.dataframe(
        [
            {
                "Transaction": f"#{r['id']}",
                score: r[field],
                threshold: r[f"seuil_{field}"],
                "Détection": DUO
                if r["modele"] == "Duo"
                else f"{MODELS[detector]} seul",
                "Date d’achat": date_time(r["date"]),
                "Montant (USD)": r["montant"],
                "Catégorie": CATEGORIES.get(r["categorie"], r["categorie"]),
                "Lot": f"#{r['import_id']}",
            }
            for r in rows
        ],
        column_config={
            score: st.column_config.NumberColumn(format="%.6g"),
            threshold: st.column_config.NumberColumn(format="%.6g"),
            "Montant (USD)": st.column_config.NumberColumn(format="%.2f"),
        },
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Le seuil dépend du lot. Utilisez « Trier par » pour classer tous les résultats. "
        "Un clic sur une colonne trie uniquement la page visible."
    )


def render(detector):
    filters = alert_filters(detector, detector=detector)
    with panel("detections"):
        rows = tables.page(
            "alertes",
            filters,
            lambda rows: detection_table(rows, detector),
            detector=detector,
        )
        if not rows:
            return
        choices = {r["id"]: r for r in rows}
        selected = st.selectbox(
            "Examiner une transaction",
            list(choices),
            index=None,
            placeholder="Choisir une transaction pour afficher son explication",
            format_func=lambda i: (
                f"#{i} · {date_time(choices[i]['date'])} · {MODELS[choices[i]['modele']]}"
            ),
        )
    if selected is None:
        return
    with st.spinner("Chargement de l’explication…"):
        item = st.session_state.api.alert(selected)
    if item["id"] != selected or item["modele"] != choices[selected]["modele"]:
        st.warning(
            "La transaction reçue ne correspond plus à la sélection. Actualisez la liste."
        )
        return
    with panel("explanation"):
        st.subheader(f"Transaction n° {selected} · Lot n° {item['import_id']}")
        if item["modele"] == "Duo":
            st.badge(DUO, icon=":material/done_all:")
        model_explanation(item, detector)
        if not item["explication"]:
            st.warning(
                item["indisponibilite"] or "Explication indisponible pour cette alerte."
            )
        st.page_link(
            "views/alert_detail.py",
            label="Ouvrir la fiche complète et le PDF",
            icon=":material/policy:",
            query_params={"id": selected},
        )
