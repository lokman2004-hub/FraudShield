import os
import secrets

import pytest

if not os.environ.get("DATABASE_URL", "").endswith("/fraudshield_test"):
    pytest.skip("Base fraudshield_test requise", allow_module_level=True)
from fastapi.testclient import TestClient

from backend.app.main import app, db, text
from backend.app.services.auth import creer_analyste

credentials = {"email": "test@example.org", "password": secrets.token_urlsafe(24)}


@pytest.fixture(autouse=True)
def base_vide():
    with db.begin() as c:
        c.execute(
            text("truncate imports,achats,alertes,sessions,analystes restart identity")
        )

    creer_analyste(**credentials)


def test_imports(monkeypatch):
    with TestClient(app) as client:
        assert client.post("/auth/login", json=credentials).status_code == 200

        def send(data):
            return client.post("/analyser", files={"fichier": ("test.csv", data)})

        with open("data/raw/fraudTest.csv", "rb") as f:
            data = b"".join(next(f) for _ in range(101))
        assert client.get("/health").json() == {"statut": "ok"}
        moteur = app.state.engine
        for invalide in [b"", b"\xff", b"cc_num,amt,category,trans_date_trans_time\n"]:
            assert send(invalide).status_code == 422
        missing = send("cc_num,amt,category\n123,10,home")
        assert missing.status_code == 422
        assert "trans_date_trans_time" in missing.json()["detail"]
        r = send(data).json()
        assert len(r["apercu"]) == 10
        for ligne in r["apercu"]:
            assert "cc_num" not in ligne
            ae = ligne["ae"] > moteur.config_ae["seuil_anomalie"]
            lstm = ligne["lstm"] > moteur.config_lstm["seuil_fraude"]
            assert ligne["modele"] == (
                "Duo" if ae and lstm else "AE" if ae else "LSTM" if lstm else None
            )
        assert app.state.engine is moteur
        assert (r["transactions"], r["alertes"]) == (100, 9)
        detail = client.get(f"/imports/{r['import_id']}").json()
        assert detail["apercu"] == r["apercu"]
        assert detail["lignes"] == 100 and detail["doublons"] == 0
        assert client.get("/imports/999999").status_code == 404
        repeat = send(data).json()
        assert repeat["doublons"] == 100
        assert repeat["transactions"] == repeat["alertes"] == 0
        assert client.get(f"/imports/{repeat['import_id']}").json()["apercu"] == []
        assert client.get("/imports").json()["imports"][0]["doublons"] == 100
        with db.connect() as conn:
            assert conn.scalar(text("select count(*) from achats")) == 100
        assert client.get("/alertes").json()["total"] == 9
        header = "cc_num,trans_date_trans_time,amt,category,trans_num\n"
        line = "123,2020-01-01 12:00:00,99999,home,"
        for bad in [
            "x",
            header + line.replace("99999", "nan"),
            header + line.replace("2020", "xxxx"),
        ]:
            assert send(bad).status_code == 422
        assert send(header + line + "a\n" + line + "b").json()["alertes"] == 2

        def history():
            id = client.get("/alertes?tri=montant").json()["items"][0]["id"]
            return client.get(f"/alertes/{id}").json()["historique"]

        assert len(history()) == 1
        send(header + line.replace("12:", "13:").replace("99999", "199999") + "c")
        assert len(history()) == 3
        assert (
            len(client.get("/alertes/export.csv?import_id=1").text.splitlines()) == 10
        )
        no_id = (
            header.replace(",trans_num", "") + line.replace("123,", "456,")[:-1] + "\n"
        )
        assert send(no_id).json()["transactions"] == 1
        assert send(no_id).json()["doublons"] == 1
        batch = (
            header
            + line.replace("12:", "15:").replace("99999", "299999")
            + "e\n"
            + line.replace("12:", "14:")
            + "d"
        )
        assert send(batch).json()["transactions"] == 2
        assert len(history()) == 5
        before = client.get("/imports").json()

        def fail(*args, **kwargs):
            raise RuntimeError("panne simulée")

        monkeypatch.setattr(app.state.engine, "analyser", fail)
        with pytest.raises(RuntimeError, match="panne simulée"):
            send(header + line + "zzz")
        assert before == client.get("/imports").json()


def test_historique_mixte():
    with TestClient(app) as client:
        assert client.post("/auth/login", json=credentials).status_code == 200

        def envoyer(heures):
            csv = "cc_num,trans_date_trans_time,amt,category,trans_num\n"
            for heure, suffixe in heures:
                csv += f"00987654321,2020-02-01 {heure:02d}:00:00,99999,home,mix-{suffixe}\n"
            response = client.post("/analyser", files={"fichier": ("mix.csv", csv)})
            assert response.status_code == 200, response.text
            return response.json()

        initial = envoyer([(h, h) for h in range(13)] + [(14, 14), (18, 18)])
        lot = envoyer([(16, "fin"), (12, "simultane"), (15, "milieu"), (15, "milieu")])
        assert (lot["transactions"], lot["doublons"]) == (3, 1)
        carte = lot["apercu"][0]["carte"]
        assert carte == initial["apercu"][0]["carte"]
        assert len(carte) == 64 and carte != "00987654321"
        with db.connect() as conn:
            sequences = conn.execute(
                text("""
                SELECT a.date, array_agg(h.date order by s.pos)
                FROM achats a JOIN alertes b ON a.id=b.id
                CROSS JOIN LATERAL unnest(b.sequence) WITH ORDINALITY s(id,pos)
                JOIN achats h ON h.id=s.id
                WHERE a.import_id=:lot GROUP BY a.id ORDER BY a.date
            """),
                {"lot": lot["import_id"]},
            ).all()
        assert [[d.hour for d in history] for _, history in sequences] == [
            list(range(3, 13)),
            [6, 7, 8, 9, 10, 11, 12, 12, 14, 15],
            [7, 8, 9, 10, 11, 12, 12, 14, 15, 16],
        ]


def test_echec_ecriture():
    from sqlalchemy import event

    def refuser_alertes(conn, cursor, statement, parameters, context, executemany):
        if statement.lower().startswith("insert into alertes"):
            raise RuntimeError("écriture interrompue")

    def counts():
        with db.connect() as conn:
            return conn.execute(
                text("""select (select count(*) from imports),
            (select count(*) from achats), (select count(*) from alertes)""")
            ).one()

    with TestClient(app) as client:
        assert client.post("/auth/login", json=credentials).status_code == 200
        before = counts()
        event.listen(db, "before_cursor_execute", refuser_alertes)
        try:
            csv = "cc_num,trans_date_trans_time,amt,category,trans_num\n345,2020-01-01 12:00:00,99999,home,rollback"
            with pytest.raises(RuntimeError, match="écriture interrompue"):
                client.post("/analyser", files={"fichier": ("test.csv", csv)})
        finally:
            event.remove(db, "before_cursor_execute", refuser_alertes)
        assert counts() == before


def test_session():
    with TestClient(app) as client:
        for path in [
            "/auth/me",
            "/imports",
            "/imports/1",
            "/alertes",
            "/alertes/1",
            "/alertes/export.csv",
        ]:
            assert client.get(path).status_code == 401
        assert (
            client.post("/analyser", files={"fichier": ("x.csv", "x")}).status_code
            == 401
        )
        invalid = client.post("/auth/login", json={"password": credentials["password"]})
        assert (
            invalid.status_code == 422 and credentials["password"] not in invalid.text
        )
        bad = client.post("/auth/login", json={**credentials, "password": "incorrect"})
        assert bad.status_code == 401
        assert (
            client.post(
                "/auth/login",
                json=credentials,
                headers={"Origin": "https://example.org"},
            ).status_code
            == 403
        )
        login = client.post(
            "/auth/login", json=credentials, headers={"Origin": "http://127.0.0.1:5173"}
        )
        assert login.status_code == 200
        assert login.headers["access-control-allow-credentials"] == "true"
        assert "HttpOnly" in login.headers["set-cookie"]
        assert set(login.json()) == {"id", "email", "expiration"}
        assert client.get("/auth/me").json() == login.json()
        assert client.get("/imports").status_code == 200
        old = client.cookies["fraudshield_session"]
        assert client.post("/auth/logout").status_code == 204
        assert client.get("/imports").status_code == 401
        client.cookies.set("fraudshield_session", old)
        assert client.get("/auth/me").status_code == 401
        client.cookies.clear()
        assert client.post("/auth/login", json=credentials).status_code == 200
        with db.begin() as conn:
            conn.execute(
                text("update sessions set expiration=now()-interval '1 second'")
            )
        assert client.get("/alertes").status_code == 401
