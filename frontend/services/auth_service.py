"""Seul le client authentifié reste en mémoire entre les exécutions d'une session."""

import streamlit as st

from frontend.services.api_client import ApiClient, ApiError


def connect():
    password = st.session_state.pop("login_password", "")
    email = st.session_state.get("login_email", "").strip()
    if not password or not email:
        st.session_state.notice = (
            "Renseignez votre adresse e-mail et votre mot de passe."
        )
        return
    client = None
    try:
        client = ApiClient()
        with st.spinner("Connexion en cours…"):
            client.login(email, password)
        st.session_state.api = client
    except ApiError as exc:
        if client:
            client.close()
        st.session_state.notice = str(exc)


def disconnect(expired=False):
    client = st.session_state.get("api")
    message = "Session expirée. Reconnectez-vous pour continuer." if expired else ""
    try:
        if client and not expired:
            client.logout()
    except ApiError:
        message = (
            "Session locale fermée. Le serveur n’a pas pu confirmer la révocation."
        )
    finally:
        if client:
            client.close()
        st.session_state.clear()
        st.session_state.notice = message
