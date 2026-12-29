import streamlit as st

from frontend.components.layout import brand, picture
from frontend.services.auth_service import connect


def render():
    with st.container(key="login_shell"):
        hero, form = st.columns([1.08, 1], gap=None, vertical_alignment="center")
        with hero:
            st.html(f"""<section class="fs-hero">
              {brand()}
              <h1>Plateforme intelligente de détection des fraudes par carte bancaire et des anomalies transactionnelles</h1>
              <div class="fs-illustration">{picture("carte.svg")}</div>
            </section>""")
        with form, st.container(key="login_body"):
            st.html("""<div class="fs-login-title">
                <span class="fs-label">Espace analyste</span>
                <h2>Connexion</h2>
                <div>Connectez-vous pour consulter vos analyses et examiner les alertes.</div>
              </div>""")
            with st.form("login", clear_on_submit=True, border=False):
                st.text_input(
                    "Adresse e-mail",
                    placeholder="nom@exemple.fr",
                    icon=":material/mail:",
                    key="login_email",
                    autocomplete="email",
                )
                st.text_input(
                    "Mot de passe",
                    placeholder="Saisissez votre mot de passe",
                    type="password",
                    icon=":material/lock:",
                    key="login_password",
                    autocomplete="current-password",
                )
                st.form_submit_button(
                    "Se connecter",
                    icon=":material/arrow_forward:",
                    icon_position="right",
                    type="primary",
                    on_click=connect,
                    width="stretch",
                )
            if notice := st.session_state.pop("notice", None):
                st.error(notice)
            st.html(
                '<div class="fs-footnote">Accès réservé aux analystes autorisés</div>'
            )
