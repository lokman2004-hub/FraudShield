"""Point d'entrée. Aucune vue métier ne s'exécute avant validation de la session."""

import streamlit as st

from frontend.components.layout import api_error, configure, header
from frontend.components.sidebar import PAGES, navigation, sidebar
from frontend.services.api_client import ApiError, SessionExpired
from frontend.services.auth_service import disconnect
from frontend.views import login


def main():
    configure()
    pages, current, key = navigation()
    api = st.session_state.get("api")
    if api is None:
        login.render()
        return
    try:
        with st.spinner("Vérification de la session…"):
            user = api.me()
        sidebar(pages, key)
        title, _, subtitle = PAGES[key]
        header(title, subtitle, user)
        current.run()
    except SessionExpired:
        disconnect(expired=True)
        st.rerun()
    except ApiError as exc:
        api_error(exc)
        st.button("Fermer la session", on_click=disconnect)
    except (KeyError, TypeError, ValueError, IndexError):
        st.error(
            "Impossible d’afficher les données reçues. Vérifiez la version de l’API."
        )
        st.button("Fermer la session", on_click=disconnect)


main()
