import secrets
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from frontend.services import auth_service
from frontend.services.api_client import ApiError, SessionExpired

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app(monkeypatch):
    api = Mock()
    api.me.return_value = {"email": "test@example.org"}
    api.page.return_value = {"total": 0, "items": []}
    monkeypatch.setattr(auth_service, "ApiClient", lambda: api)
    at = AppTest.from_file(str(APP), default_timeout=12).run()
    assert not at.exception
    return at, api


def connect(at):
    at.text_input[0].set_value("test@example.org")
    at.text_input[1].set_value(secrets.token_hex())
    at.button[0].click().run()
    assert not at.exception
    assert (
        "login_password" not in at.session_state
        or not at.session_state["login_password"]
    )


def test_protection_et_refus(app):
    at, api = app
    assert at.button[0].label == "Se connecter"
    assert at.text_input[1].proto.type == 1
    at.switch_page("views/alerts.py").run()
    assert not at.sidebar.page_link and not api.page.called
    api.login.side_effect = ApiError("Adresse e-mail ou mot de passe incorrect.", 401)
    connect(at)
    assert "incorrect" in at.error[0].value and "api" not in at.session_state
    api.close.assert_called_once()


def test_api_indisponible(app):
    at, api = app
    api.login.side_effect = ApiError("Impossible de joindre FastAPI.")
    connect(at)
    assert "FastAPI" in at.error[0].value
    assert "api" not in at.session_state


def test_tableau_vide_navigation_expiration(app):
    at, api = app
    connect(at)
    assert at.button[0].label == "Importer un CSV"
    assert not at.get("plotly_chart")
    labels = [link.proto.label for link in at.sidebar.page_link]
    assert len(labels) == 9
    assert "Détection de fraudes — LSTM" in labels
    assert "Détection d’anomalies — Autoencodeur" in labels
    at.switch_page("views/import_csv.py").run()
    at.file_uploader[0].upload("vide.csv", b"amt,category\n", "text/csv").run()
    assert "Colonnes manquantes" in at.error[0].value
    api.upload.assert_not_called()
    api.me.side_effect = SessionExpired("Session expirée.", 401)
    at.run()
    assert "expirée" in at.error[0].value
    assert "api" not in at.session_state and not at.sidebar.page_link
    api.close.assert_called_once()


def test_deconnexion_hors_ligne(app):
    at, api = app
    connect(at)
    api.logout.side_effect = ApiError("Serveur indisponible.")
    at.sidebar.button[0].click().run()
    assert "Session locale fermée" in at.error[0].value
    assert "api" not in at.session_state
    api.close.assert_called_once()


def test_dashboard_et_filtres(app):
    at, api = app
    api.page.return_value = {
        "total": 1,
        "items": [
            {
                "id": 7,
                "lignes": 20,
                "transactions": 20,
                "doublons": 0,
                "alertes": 3,
                "date": "2020-06-21T10:00:00Z",
            }
        ],
    }
    api.dashboard.return_value = {
        "transactions": 20,
        "alertes": 3,
        "taux_alertes_pct": 15,
        "ae_seul": 1,
        "lstm_seul": 2,
        "duo": 0,
        "evolution": [{"jour": "2020-06-21", "alertes": 3, "transactions": 20}],
    }
    connect(at)
    assert len(at.get("plotly_chart")) == 2
    assert at.dataframe[0].value.iloc[0]["Lot"] == "#7"
    at.text_input[0].set_value("7").run()
    api.dashboard.assert_called_with(7)
    api.page.return_value = {"total": 0, "items": []}
    at.switch_page("views/alerts.py").run()
    at.selectbox[0].select("LSTM").run()
    assert api.page.call_args.kwargs["modele"] == "LSTM"


def test_alerte_sans_xai_et_pdf(app):
    at, api = app
    connect(at)
    api.alert.return_value = {
        "id": 5,
        "import_id": 4,
        "date": "2020-06-21T14:00:00",
        "modele": "LSTM",
        "ae": 0.01,
        "lstm": 0.8,
        "seuil_lstm": 0.65,
        "seuil_ae": 0.07,
        "categorie": "home",
        "montant": 30,
        "historique": [],
        "explication": None,
        "indisponibilite": "Artefacts indisponibles.",
    }
    at.switch_page("views/alert_detail.py")
    at.query_params["id"] = "5"
    at.run()
    assert not at.exception
    assert "Artefacts" in at.warning[0].value
    assert not at.get("plotly_chart")
    api.pdf.return_value = b"%PDF-1.4"
    at.button[0].click().run()
    assert at.get("download_button")
    api.pdf.assert_called_once_with(5)


def test_import_refuse_par_serveur(app):
    at, api = app
    connect(at)
    api.upload.side_effect = ApiError("Historique trop volumineux.", 413)
    at.switch_page("views/import_csv.py").run()
    data = f"cc_num,trans_date_trans_time,amt,category\n{secrets.randbits(80)},2020-06-21 10:00:00,20,home\n".encode()
    at.file_uploader[0].upload("test.csv", data, "text/csv").run()
    assert not api.upload.called
    assert list(at.dataframe[0].value.columns) == [
        "Date et heure",
        "Montant (USD)",
        "Catégorie",
    ]
    at.button[0].click().run()
    assert not at.exception
    assert "Historique trop volumineux" in at.error[0].value
    assert "last_import" not in at.session_state


def test_alerte_introuvable(app):
    at, api = app
    connect(at)
    api.alert.side_effect = ApiError("Alerte introuvable.", 404)
    at.switch_page("views/alert_detail.py")
    at.query_params["id"] = "99"
    at.run()
    assert not at.exception
    assert "introuvable" in at.error[0].value
    assert not at.get("download_button")


def test_assistant_sans_conversation(app):
    at, api = app
    connect(at)
    api.assistant.return_value = {
        "disponible": False,
        "message": "Assistant indisponible.",
    }
    at.switch_page("views/assistant.py").run()
    assert "indisponible" in at.info[0].value
    assert not at.chat_input


@pytest.mark.parametrize(
    ("view", "detector", "score_label", "threshold_label", "other_score", "method"),
    [
        (
            "lstm",
            "LSTM",
            "Score LSTM",
            "Seuil LSTM",
            "Score d’anomalie",
            "Integrated Gradients · Captum",
        ),
        (
            "autoencoder",
            "AE",
            "Score d’anomalie",
            "Seuil AE",
            "Score LSTM",
            "Erreur de reconstruction",
        ),
    ],
)
def test_detections_duo(
    app, view, detector, score_label, threshold_label, other_score, method
):
    at, api = app
    at.switch_page(f"views/{view}.py").run()
    assert not api.page.called
    connect(at)
    row = {
        "id": 42,
        "import_id": 4,
        "date": "2020-06-21T14:00:00",
        "modele": "Duo",
        "ae": 0.12,
        "lstm": 0.8,
        "seuil_lstm": 0.65,
        "seuil_ae": 0.07,
        "categorie": "home",
        "montant": 30,
    }

    def alerts(resource, page, size, **filters):
        assert resource == "alertes"
        assert filters["modele"] in (detector, "Duo")
        items = [row] if filters["modele"] == "Duo" else []
        return {"total": len(items), "items": items, "page": page, "taille": size}

    api.page.side_effect = alerts
    at.switch_page(f"views/{view}.py").run()
    assert not at.exception and not at.error
    table = at.dataframe[0].value
    assert list(table["Détection"]) == ["Détectée par les deux modèles"]
    assert list(table[score_label]) == [row[detector.lower()]]
    assert list(table[threshold_label]) == [row["seuil_" + detector.lower()]]
    assert other_score not in table and other_score not in at.selectbox[1].options
    api.alert.assert_not_called()
    api.alert.return_value = {
        **row,
        "explication": None,
        "indisponibilite": "Rejeu impossible.",
    }
    at.selectbox[-1].select(42).run()
    api.alert.assert_called_once_with(42)
    assert at.warning[0].value == "Rejeu impossible."
    assert not at.get("plotly_chart")
    contribution = {
        "variable": "heure",
        "position_relative": 0,
        "contribution": 0.2,
        "signe": "positif",
    }
    variable = {
        "variable": "heure",
        "entree": 0.5,
        "reconstruction": 0.2,
        "erreur_carree": 0.09,
        "contribution": 0.09,
    }
    api.alert.return_value["explication"] = {
        "detail_lstm": {
            "etapes": 20,
            "longueur": 1,
            "longueur_max": 10,
            "reference": "Zéros",
            "logit_reference": 0,
            "logit": 0.2,
            "delta_convergence": 0,
            "contributions": [contribution],
            "limite": "Référence artificielle.",
        },
        "lstm": [contribution],
        "detail_autoencodeur": {
            "methode": "Erreur moyenne",
            "limite": "Limite",
            "variables": [variable],
        },
        "autoencodeur": [variable],
    }
    at.run()
    assert not at.exception and not at.error
    assert len(at.get("plotly_chart")) == 1
    assert any(method in m.value for m in at.markdown)
    api.page.reset_mock()
    at.selectbox[0].select(detector).run()
    api.page.assert_called_once_with(
        "alertes", 1, 15, modele=detector, tri="date", asc=False
    )
    assert at.info and not at.dataframe and not at.get("plotly_chart")
