"""Deux applications Streamlit, clients HTTP réels et transport local en mémoire."""

import json
import secrets
from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest

from frontend.services import auth_service
from frontend.services.api_client import ApiClient

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_sessions_streamlit_independantes(monkeypatch):
    owners = {}

    def server(request):
        path = request.url.path
        if path == "/auth/login":
            cookie = "session=" + secrets.token_urlsafe()
            owners[cookie] = json.loads(request.content)["email"]
            return httpx.Response(
                200,
                json={"email": owners[cookie]},
                headers={"Set-Cookie": cookie + "; Path=/; HttpOnly"},
            )
        cookie = request.headers.get("cookie")
        if cookie not in owners:
            return httpx.Response(401)
        if path == "/auth/me":
            return httpx.Response(200, json={"email": owners[cookie]})
        if path == "/imports":
            return httpx.Response(200, json={"total": 0, "items": []})
        assert path == "/auth/logout"
        del owners[cookie]
        return httpx.Response(204)

    monkeypatch.setattr(
        auth_service, "ApiClient", lambda: ApiClient(httpx.MockTransport(server))
    )
    first, second = (
        AppTest.from_file(str(APP), default_timeout=12).run() for _ in range(2)
    )
    for app, email in [(first, "a@example.org"), (second, "b@example.org")]:
        assert not app.run().sidebar.page_link
        app.text_input[0].set_value(email)
        app.text_input[1].set_value(secrets.token_urlsafe())
        app.button[0].click().run()
        assert app.sidebar.page_link and not app.exception and not app.error
        assert "login_password" not in app.session_state

    assert first.session_state["api"] is not second.session_state["api"]
    assert first.run().session_state["api"].me()["email"] == "a@example.org"
    first.session_state["last_import"] = (1, {})
    assert "last_import" not in second.session_state
    first.sidebar.button[0].click().run()
    assert not first.sidebar.page_link and len(owners) == 1
    assert "last_import" not in first.session_state and "api" not in first.session_state
    assert second.run().session_state["api"].me()["email"] == "b@example.org"
    owners.clear()  # Invalidation distante de la seconde session.
    second.run()
    assert "api" not in second.session_state and not second.sidebar.page_link
    assert "expirée" in second.error[0].value
