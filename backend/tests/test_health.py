from dataclasses import replace

from fastapi.testclient import TestClient

from backend.app.main import create_app


def test_sante_et_documentation(settings, tmp_path):
    with TestClient(create_app(replace(settings, artifacts=tmp_path))) as client:
        assert client.app.state.moteur is None
        assert client.get("/health").json() == {"statut": "ok"}
        assert client.get("/docs").status_code == 200
        assert "/auth/login" in client.get("/openapi.json").json()["paths"]
