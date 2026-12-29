import streamlit as st

from frontend.components import tables
from frontend.components.downloads import pdf
from frontend.components.explanations import model_explanation
from frontend.components.layout import panel
from frontend.utils.formatters import (
    CATEGORIES,
    MODELS,
    date_time,
    number,
    positive_id,
)


def render():
    st.page_link(
        "views/alerts.py", label="Retour aux alertes", icon=":material/arrow_back:"
    )
    identifiant = positive_id(st.query_params.get("id"))
    if identifiant is None:
        st.info("Sélectionnez une alerte dans la liste.")
        return
    with st.spinner("Récupération des scores et calcul des explications…"):
        item = st.session_state.api.alert(identifiant)
    with panel("detail"):
        st.subheader(f"Alerte n° {identifiant} · {MODELS[item['modele']]}")
        st.write(
            f"{date_time(item['date'])} · {CATEGORIES.get(item['categorie'], item['categorie'])} · **{number(item['montant'], 2)} USD**"
        )
        st.caption(
            f"Lot n° {item['import_id']} · À examiner par un analyste. Les deux scores utilisent des échelles différentes."
        )
        pdf(identifiant)
    data = item["explication"]
    if not data:
        st.warning(
            item["indisponibilite"] or "Explications indisponibles pour cette alerte."
        )
    a, b = st.columns(2)
    with a, panel("lstm"):
        model_explanation(item, "LSTM")
    with b, panel("autoencoder"):
        model_explanation(item, "AE")
    if item["historique"]:
        with panel("sequence"):
            st.subheader("Séquence de la carte")
            st.caption(
                "Achats retenus lors de l’analyse, du plus ancien à la cible. Les positions de remplissage sont exclues."
            )
            tables.sequence(item["historique"])


render()
