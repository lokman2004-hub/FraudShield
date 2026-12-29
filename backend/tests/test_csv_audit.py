"""Contrat commun de l’aperçu et de l’import dans le schéma PostgreSQL de test."""

import secrets
from dataclasses import replace

import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.config import ROOT
from frontend.utils.validation import InvalidCSV, preview

HEADER = "cc_num,trans_date_trans_time,amt,category,trans_num,is_fraud\n"


def test_montants_avec_zeros_initiaux(client, envoyer):
    card = secrets.randbits(80)
    zeros = "0" * 5000
    amounts = [zeros + "12", "12.00", zeros, "0", zeros + ".50", "0.5"]
    data = (
        HEADER
        + "".join(
            f"{card},2020-06-21 12:00:00,{amount},home,,0\n" for amount in amounts
        )
    ).encode()
    assert preview(data)[0] == 6
    response = envoyer(data)
    assert response.status_code == 200
    lot = response.json()
    assert (lot["transactions"], lot["doublons"]) == (3, 3)
    assert [r["montant"] for r in lot["apercu"]] == [12, 0, 0.5]
    assert client.get("/transactions").json()["total"] == 3


def test_limite_avant_arrondi(client, envoyer):
    card = secrets.randbits(80)
    prefix = HEADER + f"{card},2020-02-29 10:00:00,"
    over = (prefix + "1000000000000000.01,home,,0\n").encode()
    with pytest.raises(InvalidCSV):
        preview(over)
    refused = envoyer(over)
    assert refused.status_code == 422
    assert client.get("/imports").json()["total"] == 0
    limit = (prefix + "1000000000000000.00,home,,0\n").encode()
    assert preview(limit)[0] == 1
    accepted = envoyer(limit)
    assert accepted.status_code == 200


def test_reference_doublons_et_etiquette(client, envoyer):
    card = secrets.randbits(80)
    row = f"{card},2020-06-21 00:00:00,"
    # Même instant, donc les deux achats ont le même historique vide.
    data = (
        HEADER
        + row
        + "240,home,abc,0\n"
        + row
        + "14,travel,abc,1\n"
        + row
        + "240,home,,1\n"
        + row
        + "240.00,home, ,0\n"
    ).encode("utf-8-sig")
    count, _ = preview(data)
    first = envoyer(data).json()
    assert first["lignes"] == count == 4
    assert (first["transactions"], first["doublons"]) == (2, 2)
    a, b = first["apercu"]
    assert a["montant"] == b["montant"] == 240
    assert a["categorie"] == b["categorie"] == "home"
    for key in ("lstm", "ae", "modele"):
        assert a[key] == b[key]
    again = envoyer(data).json()
    assert (again["transactions"], again["doublons"], again["alertes"]) == (0, 4, 0)
    assert client.get("/transactions").json()["total"] == 2


def test_limite_historique_annule_uniquement_le_nouveau_lot(client, envoyer):
    card = secrets.randbits(80)

    def lines(hours):
        return HEADER + "".join(
            f"{card},2020-02-01 {h:02d}:00:00,12,home,,0\n" for h in hours
        )

    first = envoyer(lines([7, 8, 9]))
    assert first.status_code == 200
    state = client.app.state
    state.settings = replace(state.settings, max_csv_rows=2)
    refused = envoyer(lines([10]))
    assert refused.status_code == 413 and "Historique" in refused.json()["detail"]
    assert client.get("/imports").json()["total"] == 1
    assert client.get("/transactions").json()["total"] == 3
    last = envoyer(lines([6]))
    assert last.status_code == 200


def test_reimport_refuse_ne_reaffiche_pas_le_succes_precedent(client, api):
    app = AppTest.from_file(str(ROOT / "frontend/app.py"), default_timeout=12)
    app.session_state["api"] = api
    app.switch_page("views/import_csv.py").run()
    data = (
        HEADER + f"{secrets.randbits(80)},2020-02-01 12:00:00,14,home,,0\n"
    ).encode()
    app.file_uploader[0].upload("test.csv", data, "text/csv").run()
    app.button[0].click().run()
    assert any(s.value == "Import enregistré." for s in app.success)
    state = client.app.state
    state.settings = replace(state.settings, max_csv_bytes=10)
    app.button[0].click().run()
    assert "Limite" in app.error[0].value
    app.button(key="retry").click().run()
    assert not app.exception and not app.error
    assert all(s.value != "Import enregistré." for s in app.success)
    assert client.get("/imports").json()["total"] == 1
