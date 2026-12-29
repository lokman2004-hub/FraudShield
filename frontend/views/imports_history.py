import streamlit as st

from frontend.components import tables
from frontend.components.filters import id_input
from frontend.components.layout import panel

with panel("lots"):
    st.subheader("Lots enregistrés")
    rows = tables.page("imports", {}, tables.batches)
    if not rows:
        st.page_link(
            "views/import_csv.py", label="Importer un CSV", icon=":material/upload:"
        )
if rows:
    with panel("batch"):
        lot = id_input("Consulter un lot par son numéro", rows[0]["id"])
        tables.batch_detail(st.session_state.api.batch(lot))
