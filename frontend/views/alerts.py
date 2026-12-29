import streamlit as st

from frontend.components import tables
from frontend.components.filters import alert_filters
from frontend.components.layout import panel

filters = alert_filters("alerts")
with panel("alertes"):
    rows = tables.page("alertes", filters, tables.transactions)
    tables.choose_alert(rows)
st.caption(
    "Les filtres et le tri s’appliquent à l’ensemble des alertes. Une alerte signale un achat à examiner."
)
