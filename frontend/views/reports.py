import streamlit as st

from frontend.components.downloads import download, pdf
from frontend.components.filters import alert_filters, id_input
from frontend.components.layout import panel
from frontend.utils.formatters import number


def render():
    api = st.session_state.api
    with panel("pdf"):
        st.subheader("Fiche d’une alerte")
        last = api.page("alertes", size=1)
        if last["total"]:
            st.caption(
                "Le PDF reprend les scores et les principales contributions disponibles pour l’alerte sélectionnée."
            )
            identifiant = id_input("N° de l’alerte", last["items"][0]["id"])
            pdf(identifiant)
        else:
            st.info("Aucune alerte disponible pour le moment.")
    with panel("csv"):
        st.subheader("Export CSV des alertes")
        if last["total"]:
            filters = alert_filters("export")
            count = api.page("alertes", size=1, **filters)["total"]
            st.caption(
                f"{number(count)} alerte(s) dans la sélection, toutes pages comprises. L’export exclut les identifiants de carte."
            )
            if count:
                download("le CSV", "alertes.csv", "text/csv", lambda: api.csv(filters))
        else:
            st.info("Aucune alerte à exporter.")
    st.caption("Le format Excel reste à développer dans l’API.")


render()
