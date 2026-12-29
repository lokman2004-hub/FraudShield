"""Affichage d'une réponse de l'assistant : origine, texte, sources et données."""

from html import escape

import streamlit as st

ORIGINS = {
    "donnees": [("", "Données FraudShield")],
    "documents": [("docs", "Documents")],
    "mixte": [("", "Données FraudShield"), ("docs", "Documents")],
}
NO_ORIGIN = [("none", "Aucune donnée ni source utilisée")]
TOOLS = {
    "get_dashboard_stats": "Statistiques",
    "get_import_details": "Import",
    "get_transaction_details": "Transaction",
    "get_alert_details": "Alerte",
    "get_alert_explanation": "Explication XAI",
}


def _rows(value, prefix=""):
    """Aplatir un résultat JSON en lignes lisibles."""
    if isinstance(value, dict):
        for key, item in value.items():
            label = key.replace("_", " ")
            yield from _rows(item, f"{prefix} · {label}" if prefix else label)
    elif isinstance(value, list):
        for i, item in enumerate(value, 1):
            yield from _rows(item, f"{prefix} {i}")
    elif value is not None:
        if isinstance(value, bool):
            value = "oui" if value else "non"
        yield {"Information": prefix.capitalize(), "Valeur": str(value)}


def _source(source):
    title = source["titre"] or source["fichier"]
    details = [source["organisme"], source["date"], f"page {source['page']} du PDF"]
    st.write(f"**[{source['numero']}] {title}**")
    st.caption(" · ".join(d for d in details if d))
    st.text(source["extrait"])
    st.caption(
        " · ".join(d for d in (f"Fichier {source['fichier']}", source["origine"]) if d)
    )


def answer(data):
    chips = "".join(
        f'<span class="fs-chip {tone}">{escape(label)}</span>'
        for tone, label in ORIGINS.get(data["type"], NO_ORIGIN)
    )
    st.html(f'<div class="fs-origin">{chips}</div>')
    # Le dollar ouvrirait une formule LaTeX.
    st.markdown(data["reponse"].replace("$", "\\$"))
    cited = [s for s in data["sources"] if s["citee"]]
    others = [s for s in data["sources"] if not s["citee"]]
    if cited:
        with st.expander(f"Sources citées ({len(cited)})", icon=":material/menu_book:"):
            for source in cited:
                _source(source)
    if others:
        with st.expander(f"Passages consultés mais non cités ({len(others)})"):
            for source in others:
                _source(source)
    if data["donnees"]:
        with st.expander("Données FraudShield consultées", icon=":material/database:"):
            for item in data["donnees"]:
                st.write(f"**{TOOLS.get(item['outil'], item['outil'])}**")
                st.dataframe(
                    list(_rows(item["resultat"])), hide_index=True, width="stretch"
                )
    for limit in data["limites"]:
        st.caption(limit)
