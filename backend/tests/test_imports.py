from dataclasses import replace

from sqlalchemy import text

HEADER = "cc_num,trans_date_trans_time,amt,category\n"
LINE = "00123,2020-01-01 00:00:00,12.50,home\n"


def test_validation(client, envoyer):
    for data in [
        b"",
        b"\xff",
        HEADER,
        "cc_num,amt,category\n",
        HEADER + LINE + "x",
        HEADER + LINE.replace("00123", ""),
        HEADER + LINE.replace("00:00:00", "23:59:60"),
        HEADER + LINE.replace("2020", "0000"),
        HEADER + LINE.replace("2020-01-01", "2020-02-30"),
        HEADER + LINE.replace("home", "inconnu"),
        HEADER + LINE.replace("12.50", "-1"),
        HEADER + LINE.replace("12.50", "NaN"),
        HEADER + LINE.replace("home", '"home'),
        HEADER.replace("amt", "amt,amt") + LINE,
    ]:
        res = envoyer(data)
        assert res.status_code == 422 and "00123" not in res.text
    assert envoyer(HEADER + LINE, "test.exe").status_code == 422
    state = client.app.state
    state.settings = replace(state.settings, max_csv_rows=1)
    assert envoyer(HEADER + LINE * 2).status_code == 413
    state.settings = replace(state.settings, max_csv_bytes=10)
    assert envoyer(HEADER + LINE).status_code == 413
    assert envoyer(b"x" * 70000).status_code == 413
    assert client.get("/imports").json()["total"] == 0


def test_imports(client, envoyer):
    data = HEADER + LINE + LINE.replace("12.50", "12.5") + LINE.replace("00123", "123")
    response = envoyer(data)
    assert response.status_code == 200, response.text
    lot = response.json()
    assert (lot["transactions"], lot["doublons"]) == (2, 1)
    assert "carte" not in response.text and "cc_num" not in response.text
    assert client.get(f"/imports/{lot['id']}").json()["apercu"] == lot["apercu"]
    assert client.get("/imports/999").status_code == 404
    assert envoyer(data).json()["doublons"] == 3
    assert client.get("/imports?taille=1").json()["items"][0]["transactions"] == 0
    assert (
        client.get("/transactions?import_id=1&taille=1&page=2").json()["items"]
        == lot["apercu"][:1]
    )
    assert client.get("/transactions/1").json() == lot["apercu"][0]
    with client.app.state.db.connect() as db:
        cartes = db.scalars(text("SELECT carte FROM achats")).all()
    assert len(set(cartes)) == 2 and all(len(c) == 64 for c in cartes)


def test_echec_calcul(client, envoyer, monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise RuntimeError("00123")

    monkeypatch.setattr(client.app.state.moteur.analyseur, "analyser", fail)
    response = envoyer(HEADER + LINE)
    assert response.status_code == 500
    assert "00123" not in response.text + caplog.text
    assert client.get("/imports").json()["total"] == 0


def test_rollback_ecriture(client, envoyer):
    with client.app.state.db.begin() as db:
        db.execute(text("ALTER TABLE alertes ADD CONSTRAINT panne CHECK (false)"))
    res = envoyer(HEADER + LINE.replace("12.50", "99999"))
    assert res.status_code == 503
    with client.app.state.db.connect() as db:
        for table in ("imports", "achats", "alertes"):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
