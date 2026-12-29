"""Page Assistant IA avec une API simulée. Les contenus sont fictifs."""

import secrets
import time
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from frontend.services import auth_service
from frontend.services.api_client import ApiClient, ApiError, SessionExpired

APP = Path(__file__).resolve().parents[1] / "app.py"
READY = {"disponible": True, "documents": True, "message": "", "modele": "test"}
SOURCE = {
    "numero": 1,
    "reference": "test-1",
    "fichier": "guide_test.pdf",
    "titre": "Guide fictif",
    "organisme": None,
    "date": None,
    "origine": None,
    "page": 8,
    "extrait": "Faites opposition.",
    "score": 0.7,
    "citee": True,
}
MIXED = {
    "type": "mixte",
    "reponse": "Achat de 450 USD. Faites opposition [1].",
    "donnees": [
        {
            "outil": "get_alert_details",
            "parametres": {"alert_id": 1},
            "resultat": {"montant_usd": 450, "lstm": {"seuil_depasse": True}},
        }
    ],
    "sources": [SOURCE, {**SOURCE, "numero": 2, "citee": False}],
    "limites": ["À examiner."],
    "modele": "test",
}


def open_page(monkeypatch, api):
    monkeypatch.setattr(auth_service, "ApiClient", lambda: api)
    at = AppTest.from_file(str(APP), default_timeout=12).run()
    at.text_input[0].set_value("test@example.org")
    at.text_input[1].set_value(secrets.token_hex())
    at.button[0].click().run()
    at.switch_page("views/assistant.py").run()
    assert not at.exception
    return at


def fake_api():
    api = Mock()
    api.me.return_value = {"email": "test@example.org"}
    api.page.return_value = {"total": 0, "items": []}
    api.assistant.return_value = READY
    api.ask.return_value = MIXED
    return api


def test_reponse_sources_et_origine(monkeypatch):
    api = fake_api()
    at = open_page(monkeypatch, api)
    at.chat_input[0].set_value("Explique l’alerte 1").run()
    assert not at.exception and not at.error
    api.ask.assert_called_once_with("Explique l’alerte 1", [])
    assert any("Faites opposition [1]" in m.value for m in at.markdown)
    assert any("Guide fictif" in m.value for m in at.markdown)
    assert any("page 8 du PDF" in c.value for c in at.caption)
    labels = [e.label for e in at.expander]
    assert labels[0] == "Sources citées (1)" and "non cités (1)" in labels[1]
    origin = "".join(h.proto.body for h in at.get("html"))
    assert "Données FraudShield</span>" in origin and "Documents</span>" in origin
    table = dict(at.dataframe[0].value.itertuples(index=False, name=None))
    assert table == {"Montant usd": "450", "Lstm · seuil depasse": "oui"}
    # La question suivante transmet seulement les questions précédentes.
    at.chat_input[0].set_value("Et son seuil ?").run()
    api.ask.assert_called_with("Et son seuil ?", ["Explique l’alerte 1"])


def test_effacement_et_expiration_de_l_historique(monkeypatch):
    at = open_page(monkeypatch, fake_api())
    for i in range(12):
        at.chat_input[0].set_value(f"Question {i}").run()
    assert len(at.session_state["assistant_history"]) <= 11
    at.run()
    assert len(at.session_state["assistant_history"]) == 10
    clear = next(b for b in at.button if b.label == "Effacer la conversation")
    clear.click().run()
    assert not at.chat_message
    at.chat_input[0].set_value("Question").run()
    at.session_state["assistant_history"][-1]["at"] = time.time() - 3600
    at.run()
    assert not at.chat_message
    at.chat_input[0].set_value("Question").run()
    at.sidebar.button[0].click().run()
    assert "assistant_history" not in at.session_state


def test_erreur_puis_session_expiree(monkeypatch):
    api = fake_api()
    at = open_page(monkeypatch, api)
    api.ask.side_effect = ApiError("Le modèle de langage ne répond pas.", 503)
    at.chat_input[0].set_value("Que faire ?").run()
    assert not at.exception and "modèle de langage" in at.error[0].value
    assert at.chat_input
    api.ask.side_effect = SessionExpired("Session expirée.", 401)
    at.chat_input[0].set_value("Encore ?").run()
    assert (
        "expirée" in at.error[0].value and "assistant_history" not in at.session_state
    )


def test_documents_indisponibles(monkeypatch):
    api = fake_api()
    api.assistant.return_value = {
        **READY,
        "documents": False,
        "message": "Qdrant éteint",
    }
    at = open_page(monkeypatch, api)
    assert "Qdrant" in at.warning[0].value and at.chat_input


def test_historique_isole_entre_utilisateurs(monkeypatch):
    first = open_page(monkeypatch, fake_api())
    second = open_page(monkeypatch, fake_api())
    first.chat_input[0].set_value("Question privée").run()
    assert len(first.session_state["assistant_history"]) == 1
    second.run()
    assert not second.chat_message
    assert "Question privée" not in str(second.session_state["assistant_history"])


@pytest.mark.parametrize(
    ("status", "error"), [(503, "Modèle arrêté."), (401, "Session expirée")]
)
def test_client_http(status, error):
    def server(request):
        assert request.url.path == "/assistant/questions"
        return httpx.Response(status, json={"detail": "Modèle arrêté."})

    client = ApiClient(httpx.MockTransport(server))
    with pytest.raises(ApiError, match=error):
        client.ask("Question ?")
    client.close()
