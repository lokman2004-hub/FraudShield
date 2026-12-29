"""Colonnes explicitement autorisées pour l'affichage et pagination serveur."""

import streamlit as st

from frontend.services.detection_service import detection_page
from frontend.utils.formatters import CATEGORIES, MODELS, date_time, number, score


def batches(rows):
    st.dataframe(
        [
            {
                "Lot": f"#{r['id']}",
                "Date d’import": date_time(r["date"]),
                "Lignes": r["lignes"],
                "Nouveaux achats": r["transactions"],
                "Doublons": r["doublons"],
                "Alertes": r["alertes"],
            }
            for r in rows
        ],
        hide_index=True,
        width="stretch",
    )


def transactions(rows):
    if not rows:
        st.info("Aucune nouvelle transaction dans ce lot.")
        return
    st.dataframe(
        [
            {
                "Transaction": f"#{r['id']}",
                "Lot": f"#{r['import_id']}",
                "Date d’achat": date_time(r["date"]),
                "Montant (USD)": r["montant"],
                "Catégorie": CATEGORIES.get(r["categorie"], r["categorie"]),
                "Score LSTM": r["lstm"],
                "Score AE": r["ae"],
                "Alerte": MODELS[r["modele"]],
            }
            for r in rows
        ],
        column_config={
            "Montant (USD)": st.column_config.NumberColumn(format="%.2f"),
            "Score LSTM": st.column_config.NumberColumn(format="%.6f"),
            "Score AE": st.column_config.NumberColumn(format="%.6g"),
        },
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "AE désigne l’autoencodeur. Le tri des colonnes s’applique à la page affichée."
    )


def sequence(rows):
    formatted = []
    for i, r in enumerate(rows, 1 - len(rows)):
        formatted.append(
            {
                "Position": "Cible" if i == 0 else str(i),
                "Transaction": f"#{r['id']}",
                "Date d’achat": date_time(r["date"]),
                "Montant (USD)": number(r["montant"], 2),
                "Catégorie": CATEGORIES.get(r["categorie"], r["categorie"]),
            }
        )
    st.dataframe(formatted, hide_index=True, width="stretch")


def page(resource, filters, display, *, detector=None):
    key = f"page_{resource}" + (f"_{detector}" if detector else "")
    signature = (resource, filters)
    if st.session_state.get(key + "_filters") != signature:
        st.session_state[key] = 1
        st.session_state[key + "_filters"] = signature
    current = st.session_state.get(key, 1)
    with st.spinner("Chargement des résultats…"):
        api = st.session_state.api
        if detector:
            data = detection_page(api, detector, current, **filters)
        else:
            data = api.page(resource, current, **filters)
    if not data["items"]:
        if current > 1:
            st.session_state[key] = 1
            st.rerun()
        st.info("Aucun résultat pour cette sélection.")
        return []
    display(data["items"])
    pages = (data["total"] + data["taille"] - 1) // data["taille"]
    a, b, c = st.columns([3, 1, 1], vertical_alignment="center")
    a.caption(f"{number(data['total'])} résultat(s)  ·  Page {current} sur {pages}")
    if b.button(
        "Précédente", key=key + "_prev", disabled=current <= 1, width="stretch"
    ):
        st.session_state[key] = current - 1
        st.rerun()
    if c.button(
        "Suivante", key=key + "_next", disabled=current >= pages, width="stretch"
    ):
        st.session_state[key] = current + 1
        st.rerun()
    return data["items"]


def choose_alert(rows):
    choices = {r["id"]: r for r in rows if r["modele"]}
    if not choices:
        return
    a, b = st.columns([3, 2], vertical_alignment="bottom")
    selected = a.selectbox(
        "Alerte à examiner",
        list(choices),
        format_func=lambda i: (
            f"#{i} · {MODELS[choices[i]['modele']]} · {date_time(choices[i]['date'])}"
        ),
    )
    if b.button(
        "Consulter l’alerte", type="primary", icon=":material/policy:", width="stretch"
    ):
        st.switch_page("views/alert_detail.py", query_params={"id": selected})


def batch_detail(batch):
    from frontend.components.cards import batch_metrics

    st.subheader(f"Lot n° {batch['id']}")
    st.caption(date_time(batch["date"]))
    batch_metrics(batch)
    st.caption(
        f"Seuil LSTM {score(batch['seuil_lstm'])} · Seuil autoencodeur {score(batch['seuil_ae'])}"
    )
    if batch["apercu"]:
        st.write("**Aperçu des nouveaux achats**")
    transactions(batch["apercu"])
    with st.container(horizontal=True):
        st.page_link(
            "views/transactions.py",
            label="Transactions du lot",
            icon=":material/credit_card:",
            query_params={"lot": batch["id"]},
        )
        st.page_link(
            "views/alerts.py",
            label="Alertes du lot",
            icon=":material/policy:",
            query_params={"lot": batch["id"]},
        )
