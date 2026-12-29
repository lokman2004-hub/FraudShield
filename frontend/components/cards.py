from base64 import b64encode
from html import escape

import streamlit as st

from frontend.utils.formatters import number, score

# Les pictogrammes sont dessinés localement, sans service externe.
ICONS = {
    "transactions": (
        "#195ade",
        "#e8f1ff",
        '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M2 10h20M6 15h4"/>',
    ),
    "alertes": (
        "#c65a21",
        "#ffefe2",
        '<path d="M10 4q2-3 4 0l8 14q1 2-2 2H4q-3 0-2-2Z M12 9v4m0 3v.2"/>',
    ),
    "taux": (
        "#6651c7",
        "#f0ecff",
        '<path d="M5 19 19 5"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    ),
    "imports": ("#067e86", "#e3f7f6", '<path d="M4 14v5h16v-5M12 15V3m-5 5 5-5 5 5"/>'),
    "doublons": (
        "#6651c7",
        "#f0ecff",
        '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V3H3v12h2"/>',
    ),
}


def metrics(items):
    cards = []
    for icon, label, value in items:
        accent, light, shape = ICONS[icon]
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="{accent}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">{shape}</svg>'
        encoded = b64encode(svg.encode()).decode()
        cards.append(f"""<div class="fs-metric">
        <div class="fs-icon" style="--accent:{accent};--light:{light}">
        <img alt="" src="data:image/svg+xml;base64,{encoded}"></div>
        <div><small>{escape(label)}</small><b>{escape(str(value))}</b></div></div>""")
    st.html('<div class="fs-metrics">' + "".join(cards) + "</div>")


def batch_metrics(lot):
    metrics(
        [
            ("imports", "Lignes", number(lot["lignes"])),
            ("transactions", "Nouveaux achats", number(lot["transactions"])),
            ("doublons", "Doublons", number(lot["doublons"])),
            ("alertes", "Alertes", number(lot["alertes"])),
        ]
    )


def model_score(label, value, threshold, triggered):
    tone = "signal" if triggered else ""
    status = "Alerte déclenchée" if triggered else "Sans déclenchement"
    st.html(f"""<div class="fs-score"><b>{label}</b><span class="fs-chip {tone}">{status}</span></div>
        <div class="fs-scores"><div><small>Score</small><b>{score(value)}</b></div>
        <div><small>Seuil</small><b>{score(threshold)}</b></div></div>""")
