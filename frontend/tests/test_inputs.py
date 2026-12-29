"""Navigation privée avec une API locale simulée, sans accès réseau."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app():
    at = AppTest.from_file(str(APP), default_timeout=12).run()
    api = Mock()
    api.me.return_value = {"email": "test@example.org"}
    api.page.return_value = {"total": 0, "items": []}
    at.session_state["api"] = api
    return at, api


@pytest.mark.parametrize(
    ("view", "lot"),
    [
        ("transactions", 42),
        ("alerts", 2**53 - 1),
        ("transactions", 2**53),
        ("alerts", 2**63 - 1),
    ],
)
def test_lien_de_lot_sans_arrondi(app, view, lot):
    at, api = app
    at.switch_page(f"views/{view}.py")
    at.query_params["lot"] = str(lot)
    at.run()
    assert not at.exception and not at.error
    assert api.page.call_args.kwargs["import_id"] == lot
    assert at.text_input[0].value == str(lot)
    at.text_input[0].set_value("").run()
    assert "import_id" not in api.page.call_args.kwargs


def test_saisie_manuelle_grand_lot_et_erreur(app):
    at, api = app
    at.switch_page("views/transactions.py").run()
    lot = 2**53 + 1
    at.text_input[0].set_value(str(lot)).run()
    assert api.page.call_args.kwargs["import_id"] == lot
    api.page.reset_mock()
    at.text_input[0].set_value("1.2").run()
    assert at.warning and not at.exception
    api.page.assert_not_called()


@pytest.mark.parametrize("raw", ["invalide", "0", str(2**63)])
def test_lien_invalide_ne_charge_pas_tous_les_lots(app, raw):
    at, api = app
    at.switch_page("views/alerts.py")
    at.query_params["lot"] = raw
    at.run()
    assert not at.exception and "invalide" in at.warning[0].value
    api.page.assert_not_called()
    at.button[0].click().run()
    assert not at.exception and "lot" not in at.query_params
    api.page.assert_called_once_with("alertes", 1, tri="date", asc=False)


@pytest.mark.parametrize("view", ["imports_history", "reports"])
def test_grand_identifiant_fourni_par_api(app, view):
    at, api = app
    identifiant = 2**53 + 1
    item = {
        "id": identifiant,
        "date": "2020-06-21T14:00:00",
        "lignes": 1,
        "transactions": 1,
        "doublons": 0,
        "alertes": 1,
        "seuil_lstm": 0.65,
        "seuil_ae": 0.07,
        "apercu": [],
    }
    api.page.return_value = {"total": 1, "page": 1, "taille": 15, "items": [item]}
    api.batch.return_value = item
    api.pdf.return_value = b"%PDF-1.4"
    at.switch_page(f"views/{view}.py").run()
    assert not at.exception and not at.error
    assert at.text_input[0].value == str(identifiant)
    if view == "imports_history":
        api.batch.assert_called_once_with(identifiant)
    else:
        at.button[0].click().run()
        api.pdf.assert_called_once_with(identifiant)
    at.text_input[0].set_value(str(2**63)).run()
    assert at.warning and not at.exception
    assert api.batch.call_count + api.pdf.call_count == 1
