from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def picture(name):
    svg = b64encode((ASSETS / name).read_bytes()).decode()
    return f'<img alt="" src="data:image/svg+xml;base64,{svg}">'


def brand():
    return f'<div class="fs-brand">{picture("logo.svg")}<span>Fraud<span>Shield</span></span></div>'


def configure():
    st.set_page_config(
        page_title="FraudShield",
        page_icon=":material/shield:",
        layout="wide",
        initial_sidebar_state="auto",
    )
    st.html(ASSETS / "style.css")


def header(title, subtitle, user):
    email = escape(user["email"])
    initials = escape(user["email"][:2].upper())
    st.html(f"""<div class="fs-heading">
      <div><h1>{escape(title)}</h1><div>{escape(subtitle)}</div></div>
      <div class="fs-profile"><span>{initials}</span><div><b>Analyste</b><small>{email}</small></div></div>
    </div>""")


def panel(key):
    return st.container(border=True, key=f"panel_{key}")


def api_error(exc):
    st.error(str(exc), icon=":material/error_outline:")
    st.button("Réessayer", icon=":material/refresh:", key="retry")
