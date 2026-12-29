import streamlit as st

from frontend.components import charts
from frontend.components.cards import model_score
from frontend.utils.formatters import MODELS, feature, score


def lstm_block(data):
    details = data["detail_lstm"]
    st.write("**Integrated Gradients · Captum**")
    st.caption(
        f"{details['etapes']} étapes · {details['longueur']} achat(s) sur {details['longueur_max']} positions. La cible est le dernier achat réel."
    )
    charts.attributions(data["lstm"], sequence=True)
    st.caption(
        "Les contributions positives augmentent le logit, les négatives le diminuent par rapport à la référence. Les positions négatives indiquent les achats précédents."
    )
    st.write("**Référence**")
    st.write(details["reference"])
    st.caption(
        f"Logit de référence {score(details['logit_reference'])} · Logit de la séquence {score(details['logit'])}"
    )
    st.write(f"**Delta de convergence** · {score(details['delta_convergence'])}")
    st.caption(
        "Le delta mesure l’écart entre la somme complète des attributions et la variation du logit. Un petit écart ne valide pas chaque contribution."
    )
    st.caption(details["limite"])
    with st.expander("Toutes les contributions du LSTM"):
        st.dataframe(
            [
                {
                    "Position": str(c["position_relative"])
                    if c["position_relative"]
                    else "0 · cible",
                    "Variable": feature(c["variable"]),
                    "Contribution au logit": c["contribution"],
                    "Signe": c["signe"],
                }
                for c in details["contributions"]
            ],
            hide_index=True,
            width="stretch",
        )


def ae_block(data):
    details = data["detail_autoencodeur"]
    st.write("**Erreur de reconstruction**")
    st.caption(details["methode"])
    charts.attributions(data["autoencodeur"])
    n = len(details["variables"])
    st.write(f"**{n} variables transformées**")
    st.caption(
        f"Chaque contribution correspond à l’erreur carrée divisée par {n}. Les cinq plus fortes sont affichées. La somme complète redonne le score moyen, aux arrondis près."
    )
    st.caption(details["limite"])
    with st.expander("Toutes les variables de l’autoencodeur"):
        st.dataframe(
            [
                {
                    "Variable": feature(v["variable"]),
                    "Entrée": v["entree"],
                    "Reconstruction": v["reconstruction"],
                    "Erreur carrée": v["erreur_carree"],
                    "Contribution": v["contribution"],
                }
                for v in details["variables"]
            ],
            hide_index=True,
            width="stretch",
        )


def model_explanation(item, detector):
    field = detector.lower()
    model_score(
        MODELS[detector],
        item[field],
        item[f"seuil_{field}"],
        item["modele"] in (detector, "Duo"),
    )
    data = item["explication"]
    if detector == "LSTM":
        st.caption("Score de détection après sigmoïde, sans calibration démontrée.")
        if data:
            lstm_block(data)
    else:
        st.caption("Score d’anomalie exprimé en erreur moyenne de reconstruction.")
        if data:
            ae_block(data)
