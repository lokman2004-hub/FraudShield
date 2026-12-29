import streamlit as st

from frontend.components.layout import brand
from frontend.services.auth_service import disconnect

PAGES = {
    "dashboard": (
        "Tableau de bord",
        "grid_view",
        "Vue d’ensemble des analyses de cartes bancaires",
    ),
    "import_csv": (
        "Importer un CSV",
        "upload_file",
        "Contrôle du fichier et analyse des achats par carte",
    ),
    "imports_history": (
        "Historique des imports",
        "history",
        "Lots enregistrés, doublons et résultats d’analyse",
    ),
    "transactions": (
        "Transactions",
        "credit_card",
        "Achats analysés et scores enregistrés",
    ),
    "lstm": (
        "Détection de fraudes — LSTM",
        "account_tree",
        "Une alerte signale une transaction à examiner. Elle ne confirme pas une fraude.",
    ),
    "autoencoder": (
        "Détection d’anomalies — Autoencodeur",
        "monitoring",
        "Une anomalie signale une transaction à examiner. Elle ne confirme pas une fraude.",
    ),
    "alerts": (
        "Alertes et XAI",
        "notifications_active",
        "Transactions signalées à examiner par un analyste",
    ),
    "alert_detail": (
        "Détail de l’alerte",
        "policy",
        "Scores, séquence des achats et explications des modèles",
    ),
    "reports": (
        "Rapports",
        "description",
        "Fiches PDF et export des alertes au format CSV",
    ),
    "assistant": (
        "Assistant IA",
        "auto_awesome",
        "Données FraudShield et documents sur la fraude par carte",
    ),
}


def navigation():
    pages = {
        key: st.Page(
            f"views/{key}.py",
            title=title,
            icon=f":material/{icon}:",
            default=key == "dashboard",
        )
        for key, (title, icon, _) in PAGES.items()
    }
    current = st.navigation(list(pages.values()), position="hidden")
    key = current.url_path or "dashboard"
    return pages, current, key


def sidebar(pages, key):
    with st.sidebar:
        st.html(brand())
        for label, links in [
            ("Espace de travail", ["dashboard", "import_csv", "imports_history"]),
            ("Analyse", ["transactions", "lstm", "autoencoder", "alerts", "reports"]),
            ("Assistance", ["assistant"]),
        ]:
            st.html(f'<div class="fs-label">{label}</div>')
            for name in links:
                active = name == key or (key == "alert_detail" and name == "alerts")
                with st.container(key=f"{'active' if active else 'link'}_{name}"):
                    st.page_link(pages[name], width="stretch")
        st.divider()
        st.button(
            "Déconnexion",
            icon=":material/logout:",
            on_click=disconnect,
            type="tertiary",
            width="stretch",
        )
        st.caption("Données simulées Sparkov · Usage pédagogique")
