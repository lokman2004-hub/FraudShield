"""Conversation conservée uniquement dans la session Streamlit de l'analyste."""

import time

import streamlit as st

from frontend.components.conversation import answer
from frontend.components.layout import picture
from frontend.services.api_client import ApiError, SessionExpired

HISTORY = "assistant_history"
MAX_EXCHANGES = 10
IDLE_SECONDS = 30 * 60
PREVIOUS = 4  # Questions renvoyées à l'API pour comprendre « cette alerte ».
EXAMPLES = [
    "Combien d’alertes ont été déclenchées par le LSTM ?",
    "Que faire en cas de perte ou de vol de ma carte bancaire ?",
]


def history():
    items = st.session_state.get(HISTORY, [])
    if items and time.time() - items[-1]["at"] > IDLE_SECONDS:
        items = []
    st.session_state[HISTORY] = items[-MAX_EXCHANGES:]
    return st.session_state[HISTORY]


def clear():
    st.session_state.pop(HISTORY, None)


def show(item):
    with st.chat_message("user", avatar=":material/person:"):
        st.text(item["question"])
    with st.chat_message("assistant", avatar=":material/shield:"):
        if item["error"]:
            st.error(item["error"])
        else:
            answer(item["data"])


def ask(question, items):
    with st.chat_message("user", avatar=":material/person:"):
        st.text(question)
    item = {"question": question, "data": None, "error": None}
    with (
        st.chat_message("assistant", avatar=":material/shield:"),
        st.spinner("Consultation et rédaction en cours…"),
    ):
        try:
            previous = [i["question"] for i in items[-PREVIOUS:]]
            item["data"] = st.session_state.api.ask(question, previous)
        except SessionExpired:
            raise
        except ApiError as exc:
            item["error"] = str(exc)
    st.session_state[HISTORY] = [*items, {**item, "at": time.time()}]
    st.rerun()


def render():
    status = st.session_state.api.assistant()
    st.html(f"""<div class="fs-banner"><div><strong>Assistant IA FraudShield</strong>
    Posez une question sur les transactions, imports et alertes enregistrés, ou sur la fraude par carte à partir des documents indexés. L’assistant consulte les données sans les modifier.</div>{picture("carte.svg")}</div>""")
    if not status["disponible"]:
        clear()
        st.info(status["message"])
        st.page_link(
            "views/alerts.py",
            label="Consulter les explications des alertes",
            icon=":material/policy:",
        )
        return
    if not status.get("documents"):
        st.warning(status["message"])

    items = history()
    for item in items:
        show(item)
    question = None
    if not items:
        st.caption("Exemples de questions")
        for column, example in zip(st.columns(2), EXAMPLES, strict=True):
            if column.button(example, width="stretch"):
                question = example
    question = (
        st.chat_input(
            "Votre question, par exemple « Explique l’alerte 17 »", max_chars=1000
        )
        or question
    )
    if question and question.strip():
        ask(question.strip(), items)
    if items:
        st.button("Effacer la conversation", icon=":material/delete:", on_click=clear)
    st.caption(
        f"Réponses rédigées par un modèle local ({status.get('modele')}), à vérifier avec les sources affichées. "
        "N’écrivez pas de numéro de carte. La conversation disparaît à la déconnexion ou après 30 minutes sans question."
    )


render()
