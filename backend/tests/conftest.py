"""Chaque exécution utilise un conteneur éphémère sans accès au volume pgdata."""

import secrets
import subprocess
import time
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.app.core.config import ROOT, ReglagesAssistant, Settings
from backend.app.db.session import make_engine
from backend.app.main import create_app
from backend.app.services.auth_service import creer_analyste
from backend.tests.demo_locale import postgres_temporaire
from frontend.services.api_client import ApiClient


@pytest.fixture(scope="session")
def postgres():
    with postgres_temporaire() as url:
        yield url


@pytest.fixture(scope="session")
def qdrant():
    """Serveur Qdrant éphémère, sans volume ni lien avec l'index de l'application."""
    container = subprocess.check_output(
        ["docker", "run", "--rm", "-d", "-p", "127.0.0.1::6333"]
        + ["-e", "QDRANT__TELEMETRY_DISABLED=true", "qdrant/qdrant:v1.21.0"],
        text=True,
    ).strip()
    try:
        port = subprocess.check_output(
            ["docker", "port", container, "6333/tcp"], text=True
        )
        url = "http://127.0.0.1:" + port.strip().split(":")[-1]
        for _ in range(80):
            try:
                if httpx.get(url + "/readyz", trust_env=False).is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Qdrant de test indisponible.")
        yield url
    finally:
        subprocess.run(
            ["docker", "stop", "-t", "2", container],
            check=True,
            stdout=subprocess.DEVNULL,
        )


@pytest.fixture
def settings(postgres):
    schema = "test_" + uuid4().hex
    engine = make_engine(postgres)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        conn.execute(text(f"SET LOCAL search_path TO {schema}"))
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    engine.dispose()
    url = make_url(postgres).update_query_dict({"options": f"-csearch_path={schema}"})
    return Settings(
        database_url=url.render_as_string(hide_password=False),
        card_secret=secrets.token_bytes(32),
        # Port fermé : les tests n'utilisent ni l'Ollama ni l'index de la machine.
        assistant=ReglagesAssistant(
            ollama_url="http://127.0.0.1:9", qdrant_url="http://127.0.0.1:9"
        ),
    )


@pytest.fixture
def credentials():
    return {"email": "test@example.org", "password": secrets.token_urlsafe(24)}


@pytest.fixture
def public(settings, credentials):
    with TestClient(create_app(settings)) as client:
        with Session(client.app.state.db) as session:
            creer_analyste(session, **credentials)
        yield client


@pytest.fixture
def client(public, credentials):
    assert public.post("/auth/login", json=credentials).status_code == 200
    return public


@pytest.fixture
def api(client):
    """Relier HTTPX côté Streamlit au TestClient HTTPX2 déjà authentifié."""

    def forward(request):
        response = client.request(
            request.method,
            request.url.raw_path.decode("ascii"),
            headers={"content-type": request.headers.get("content-type", "")},
            content=request.content,
        )
        return httpx.Response(
            response.status_code,
            headers=response.headers.multi_items(),
            content=response.content,
        )

    frontend = ApiClient(httpx.MockTransport(forward))
    try:
        yield frontend
    finally:
        frontend.close()


@pytest.fixture
def envoyer(client):
    def send(data, name="test.csv"):
        return client.post("/imports", files={"fichier": (name, data, "text/csv")})

    return send
