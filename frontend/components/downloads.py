"""Seuls les fichiers renvoyés par le serveur sont proposés au téléchargement."""

import streamlit as st

from frontend.services.api_client import ApiError, SessionExpired


def download(label, filename, mime, fetch):
    if not st.button(
        f"Préparer {label}", icon=":material/file_download:", key=f"prepare_{filename}"
    ):
        return
    try:
        with st.spinner("Préparation du fichier…"):
            content = fetch()
    except SessionExpired:
        raise
    except ApiError as exc:
        st.error(f"Téléchargement indisponible. {exc}")
        return
    st.download_button(
        f"Télécharger {label}",
        data=content,
        file_name=filename,
        mime=mime,
        icon=":material/download:",
        type="primary",
        on_click="ignore",
    )


def pdf(identifiant):
    download(
        "le PDF",
        f"alerte-{identifiant}.pdf",
        "application/pdf",
        lambda: st.session_state.api.pdf(identifiant),
    )
