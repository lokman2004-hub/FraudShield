import os
import sys
from subprocess import run

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.config import ROOT
from backend.app.db.session import make_engine
from backend.app.main import create_app


def test_ancien_lot_et_schema(postgres):
    engine = make_engine(postgres)
    with engine.begin() as db:
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.attributes["connection"] = db
        command.upgrade(cfg, "002")
        db.execute(
            text("""INSERT INTO imports (lignes, transactions, alertes, seuil_ae, seuil_lstm, version)
                        VALUES (1, 0, 0, 0.1, 0.2, 'ancien')""")
        )
        command.upgrade(cfg, "head")
        assert db.execute(text("SELECT version, analyste_id FROM imports")).one() == (
            "ancien",
            None,
        )
        command.check(cfg)
    engine.dispose()


def test_commande_et_cors(settings, credentials):
    env = {
        **os.environ,
        "DATABASE_URL": settings.database_url,
        "ANALYST_PASSWORD": credentials["password"],
    }
    args = [sys.executable, "-m", "backend.creer_analyste", credentials["email"]]
    result = run(args, env=env, capture_output=True, text=True, check=True)
    assert credentials["password"] not in result.stdout + result.stderr
    duplicate = run(args, env=env, capture_output=True, text=True, check=False)
    assert duplicate.returncode != 0 and "déjà" in duplicate.stderr
    with TestClient(create_app(settings)) as client:
        headers = {"Origin": settings.origins[0]}
        login = client.post("/auth/login", json=credentials, headers=headers)
        assert login.status_code == 200
        assert login.headers["access-control-allow-origin"] == settings.origins[0]
        assert login.headers["access-control-allow-credentials"] == "true"
        assert client.get("/imports?taille=101").status_code == 422
        assert client.get("/alertes?import_id=999999999999999999999").status_code == 422
