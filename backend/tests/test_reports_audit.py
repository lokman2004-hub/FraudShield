"""Comparer les vrais exports aux listes filtrées de l'API sur PostgreSQL temporaire."""

import csv
import io
import secrets
from datetime import date

from reportlab import rl_config

from frontend.services.detection_service import detection_page


def test_listes_et_exports(client, envoyer, monkeypatch, api):
    # 3 déclencheurs sur les mêmes dates, cartes indépendantes.
    card = str(secrets.randbits(80))
    csv_input = "cc_num,trans_date_trans_time,amt,category,trans_num\n"
    for i in range(360):
        amount, category = [
            (450, "shopping_net"),
            (240, "home"),
            (240, "shopping_net"),
        ][i % 3]
        csv_input += f"{card}{i},2020-02-{1 + i % 4:02d} 00:00:00,{amount},{category},audit-{i}\n"
    batch = envoyer(csv_input).raise_for_status().json()
    assert batch["transactions"] == batch["alertes"] == 360
    lot = batch["id"]
    assert client.get("/transactions/999").status_code == 404
    assert client.get("/alertes?modele=inconnu").status_code == 422
    assert client.get("/alertes?tri=inconnu").status_code == 422
    assert client.get("/alertes/export.xlsx").status_code in (404, 422)
    filters = {"import_id": lot, "debut": date(2020, 2, 1), "fin": date(2020, 2, 4)}
    csv_data = client.get("/alertes/export.csv", params={**filters, "tri": "date"})
    assert (
        csv_data.status_code == 200 and "text/csv" in csv_data.headers["content-type"]
    )
    rows = list(csv.DictReader(io.StringIO(csv_data.text)))
    assert len(rows) == 360 and len({r["id"] for r in rows}) == 360
    assert card not in csv_data.text and "audit-" not in csv_data.text
    assert set(rows[0]) == {
        "id",
        "date",
        "import_id",
        "montant",
        "categorie",
        "ae",
        "lstm",
        "modele",
        "seuil_ae",
        "seuil_lstm",
    }

    for detector in ("LSTM", "AE"):
        expected = [int(r["id"]) for r in rows if r["modele"] in (detector, "Duo")]
        assert len(expected) == 240
        for page in (1, 2, 8, 15, 16, 17):
            result = detection_page(
                api, detector, page, tri="date", asc=False, **filters
            )
            assert result["total"] == len(expected)
            assert [a["id"] for a in result["items"]] == expected[
                15 * (page - 1) : 15 * page
            ]
    day = date(2020, 2, 3)
    subset = api.csv({**filters, "debut": day, "fin": day, "modele": "Duo"})
    selected = list(csv.DictReader(io.StringIO(subset.decode())))
    assert len(selected) == 30
    assert selected == [
        r
        for r in rows
        if r["modele"] == "Duo" and r["date"].startswith(day.isoformat())
    ]
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    alert = api.alert(int(selected[0]["id"]))
    pdf = api.pdf(alert["id"])
    for key in ("ae", "lstm", "seuil_ae", "seuil_lstm"):
        assert f"{alert[key]:.8g}".encode() in pdf
    assert all(
        term not in pdf
        for term in (
            card.encode(),
            b"audit-",
            b"cc_num",
            b"trans_num",
            b"@example.org",
        )
    )
