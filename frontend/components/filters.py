from datetime import date

import streamlit as st

from frontend.utils.formatters import MODELS, positive_id


def id_input(label, default=None, *, optional=False):
    placeholder = "Tous les lots" if optional else None
    # Garder le texte jusqu'à la validation Python, y compris en saisie manuelle.
    # Un widget numérique JavaScript peut arrondir un BIGINT au-delà de 2**53 - 1.
    initial = "" if default is None else str(default)
    raw = st.text_input(label, value=initial, placeholder=placeholder).strip()
    if optional and not raw:
        return None
    value = positive_id(raw)
    if value is None:
        st.warning("Saisissez un numéro entier entre 1 et 9223372036854775807.")
        st.stop()
    return value


def lot_filter(default=None):
    return id_input("N° de lot", default, optional=True)


def lot_from_url():
    raw = st.query_params.get("lot")
    lot = positive_id(raw)
    if raw is not None and lot is None:
        st.warning("Le numéro de lot dans le lien est invalide.")
        if st.button("Retirer le filtre de lot"):
            del st.query_params["lot"]
            st.rerun()
        st.stop()
    return lot


def alert_filters(key, *, detector=None):
    triggers = {"": "Tous les modèles", **{m: MODELS[m] for m in ("LSTM", "AE", "Duo")}}
    sort_options = {
        "date": "Date d’achat",
        "montant": "Montant",
        "lstm": "Score LSTM",
        "ae": "Score d’anomalie",
    }
    if detector:
        triggers = {
            "": "Toutes les détections",
            detector: f"{MODELS[detector]} seul",
            "Duo": "Les deux modèles",
        }
        del sort_options["ae" if detector == "LSTM" else "lstm"]
    with st.expander("Filtres et tri", expanded=True, icon=":material/tune:"):
        a, b, c = st.columns(3)
        with a:
            lot = lot_filter(lot_from_url())
        model = b.selectbox(
            "Déclencheur",
            list(triggers),
            format_func=triggers.get,
            key=key + "_model",
        )
        order = c.selectbox(
            "Trier par",
            list(sort_options),
            format_func=sort_options.get,
            key=key + "_order",
        )
        a, b, c = st.columns(3)
        dates = {
            "value": None,
            "min_value": date(1900, 1, 1),
            "max_value": date(2100, 12, 31),
            "format": "DD/MM/YYYY",
        }
        begin = a.date_input("Du", key=key + "_begin", **dates)
        end = b.date_input("Au", key=key + "_end", **dates)
        asc = (
            c.selectbox("Ordre", ["Décroissant", "Croissant"], key=key + "_asc")
            == "Croissant"
        )
    if begin and end and begin > end:
        st.warning("La date de fin doit être égale ou postérieure à la date de début.")
        st.stop()
    filters = {
        "import_id": lot,
        "modele": model,
        "debut": begin,
        "fin": end,
        "tri": order,
        "asc": asc,
    }
    return {k: v for k, v in filters.items() if v is not None and v != ""}
