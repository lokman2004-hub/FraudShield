import streamlit as st

from frontend.components import charts, tables
from frontend.components.cards import metrics
from frontend.components.filters import lot_filter
from frontend.components.layout import panel, picture
from frontend.utils.formatters import number


def render():
    api = st.session_state.api
    recent = api.page("imports", size=5)
    if not recent["total"]:
        st.html(f"""<div class="fs-banner"><div><strong>Commencez par importer un CSV</strong>
        Aucun lot n’a encore été enregistré. Analysez des achats par carte compatibles Sparkov pour consulter les scores et les alertes.</div>{picture("carte.svg")}</div>""")
        if st.button("Importer un CSV", type="primary", icon=":material/upload_file:"):
            st.switch_page("views/import_csv.py")
        return

    a, b, c = st.columns([1.7, 1, 1], vertical_alignment="bottom")
    with a:
        lot = lot_filter()
    if b.button(
        "Importer un CSV",
        type="primary",
        icon=":material/upload_file:",
        width="stretch",
    ):
        st.switch_page("views/import_csv.py")
    if c.button("Voir les alertes", icon=":material/policy:", width="stretch"):
        st.switch_page("views/alerts.py", query_params={"lot": lot} if lot else {})
    with st.spinner("Chargement du tableau de bord…"):
        data = api.dashboard(lot)
    metrics(
        [
            ("transactions", "Transactions", number(data["transactions"])),
            ("alertes", "Alertes", number(data["alertes"])),
            ("taux", "Taux d’alertes", number(data["taux_alertes_pct"], 2) + " %"),
            ("imports", "Imports au total", number(recent["total"])),
        ]
    )
    if lot:
        st.caption(
            f"Lot n° {lot} · Le nombre d’imports et les lots récents concernent toute la base."
        )
    if data["transactions"]:
        left, right = st.columns([1.55, 1])
        with left, panel("evolution"):
            st.subheader("Évolution des alertes")
            st.caption("Par jour d’achat avec activité")
            charts.activity(data["evolution"])
        with right, panel("distribution"):
            st.subheader("Origine des alertes")
            st.caption("Une transaction signalée compte une seule fois.")
            if data["alertes"]:
                charts.distribution(data)
            else:
                st.info("Aucune alerte sur cette sélection.")
    else:
        st.info(
            "Aucune nouvelle transaction pour cette sélection. Vérifiez le numéro du lot et les doublons."
        )
    with panel("recent"):
        st.subheader("Imports récents")
        tables.batches(recent["items"])
        st.page_link(
            "views/imports_history.py",
            label="Tout l’historique",
            icon=":material/history:",
        )
    st.caption(
        "Le taux mesure la part des transactions signalées. Une alerte appelle un examen et ne confirme aucune fraude."
    )


render()
