import io
import secrets

import pandas as pd
import pytest

from backend.app.core.config import ROOT


def test_sparkov(client, envoyer):
    with (ROOT / "data/raw/fraudTest.csv").open("rb") as source:
        data = b"".join(next(source) for _ in range(101))
    moteur = client.app.state.moteur.analyseur
    direct = moteur.analyser(pd.read_csv(io.BytesIO(data), dtype={"cc_num": str}))
    res = envoyer(data)
    assert res.status_code == 200, res.text
    assert res.json()["transactions"] == 100
    assert res.json()["alertes"] == int(direct.alerte.sum())
    assert envoyer(data).json()["doublons"] == 100
    rows = client.get("/transactions?taille=100").json()["items"]
    assert len(rows) == 100
    for row, previous in zip(
        sorted(rows, key=lambda r: r["id"]), direct.itertuples(), strict=True
    ):
        assert row["ae"] == pytest.approx(previous.score_anomalie)
        assert row["lstm"] == pytest.approx(previous.score_fraude)
        assert (row["modele"] in ("AE", "Duo")) == previous.alerte_autoencodeur
        assert (row["modele"] in ("LSTM", "Duo")) == previous.alerte_lstm
    print(
        f"Sparkov 100, AE {direct.alerte_autoencodeur.sum()}, LSTM {direct.alerte_lstm.sum()}, total {direct.alerte.sum()}"
    )
    stats = client.get("/dashboard").json()
    assert stats["transactions"] == 100 and stats["alertes"] == int(direct.alerte.sum())
    assert stats["ae_seul"] + stats["duo"] == int(direct.alerte_autoencodeur.sum())
    assert stats["lstm_seul"] + stats["duo"] == int(direct.alerte_lstm.sum())
    assert stats["taux_alertes_pct"] == stats["alertes"]
    assert sum(j["alertes"] for j in stats["evolution"]) == stats["alertes"]
    assert client.get("/dashboard?import_id=2").json()["transactions"] == 0
    assert client.get("/assistant").json()["disponible"] is False
    for alerte in client.get("/alertes?taille=100").json()["items"]:
        detail = client.get(f"/alertes/{alerte['id']}").json()
        assert detail["explication"] is not None, detail["indisponibilite"]
        assert detail["explication"]["detail_lstm"]["score_rejoue"] == pytest.approx(
            alerte["lstm"], abs=1e-5
        )


def test_sequences_et_xai(client, envoyer):
    carte = str(secrets.randbits(80))

    def lot(heures):
        data = "cc_num,trans_date_trans_time,amt,category,trans_num\n"
        for heure, ref in heures:
            data += f"{carte},2020-02-01 {heure:02d}:00:00,99999,home,mix-{ref}\n"
        response = envoyer(data)
        assert response.status_code == 200, response.text
        return response.json()

    assert client.get("/dashboard").json()["taux_alertes_pct"] == 0
    first = lot([(h, h) for h in range(13)] + [(14, 14), (18, 18)])
    assert first["alertes"] == 15
    initial = client.get("/alertes/15").json()
    assert len(client.get("/alertes/1").json()["historique"]) == 1
    second = lot([(16, "fin"), (12, "simultane"), (15, "milieu"), (15, "milieu")])
    assert (second["transactions"], second["doublons"]) == (3, 1)
    apres = client.get("/alertes/15").json()
    assert apres["historique"] == initial["historique"]
    assert initial["explication"] is not None
    assert apres["explication"] == initial["explication"]
    result = client.get(
        "/alertes?import_id=2&asc=true&debut=2020-02-01&fin=2020-02-01"
    ).json()
    assert result["total"] == 3
    expected = [
        list(range(3, 13)),
        [6, 7, 8, 9, 10, 11, 12, 12, 14, 15],
        [7, 8, 9, 10, 11, 12, 12, 14, 15, 16],
    ]
    for row, heures in zip(result["items"], expected, strict=True):
        path = f"/alertes/{row['id']}"
        detail = client.get(path).json()
        assert [int(a["date"][11:13]) for a in detail["historique"]] == heures
        assert "carte" not in str(detail) and "cc_num" not in str(detail)
        xai = detail["explication"]
        assert xai is not None, detail["indisponibilite"]
        assert len(xai["autoencodeur"]) == 5 and len(xai["lstm"]) == 8
        assert all(-9 <= c["position_relative"] <= 0 for c in xai["lstm"])
        assert xai["ecart_approximation"] >= 0
    pdf = client.get(path + "/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-") and pdf.content.strip().endswith(b"%%EOF")
    assert client.get("/alertes?modele=" + row["modele"]).json()["total"] > 0
    assert client.get("/alertes?debut=2021-02-01&fin=2020-01-01").status_code == 422
    assert client.get("/alertes/999").status_code == 404
    assert len(client.get("/alertes/export.csv?import_id=2").text.splitlines()) == 4
    client.app.state.moteur = None
    assert client.get(path).json()["explication"] is None
    assert client.get(path + "/pdf").status_code == 200
    assert envoyer("x").status_code == 503
