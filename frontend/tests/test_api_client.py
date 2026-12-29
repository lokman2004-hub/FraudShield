"""Contrats HTTP simulés. Aucun appel à la base ou au serveur personnel."""

import secrets

import httpx
import pytest

from frontend.services.api_client import ApiClient, ApiError, SessionExpired


def test_sessions_distinctes_et_revocation():
    owner = {}

    def server(request):
        if request.url.path == "/auth/login":
            token = secrets.token_hex()
            owner[token] = len(owner) + 1
            return httpx.Response(
                200,
                json={"id": owner[token]},
                headers={"Set-Cookie": f"session={token}; HttpOnly; Path=/"},
            )
        token = request.headers.get("cookie", "").removeprefix("session=")
        if request.url.path == "/auth/logout":
            owner.pop(token, None)
            return httpx.Response(204)
        if token not in owner:
            return httpx.Response(401)
        return httpx.Response(200, json={"id": owner[token]})

    a, b = (ApiClient(httpx.MockTransport(server)) for _ in range(2))
    a.login("a@example.org", secrets.token_urlsafe())
    with pytest.raises(SessionExpired):
        b.me()
    b.login("b@example.org", secrets.token_urlsafe())
    assert a.me()["id"] == 1 and b.me()["id"] == 2
    a.logout()
    with pytest.raises(SessionExpired):
        a.me()
    a.close()
    assert b.me()["id"] == 2
    b.close()


def test_erreurs_sans_details_internes():
    def down(request):
        raise httpx.ConnectError("information interne")

    api = ApiClient(httpx.MockTransport(down))
    with pytest.raises(ApiError, match="joindre FastAPI") as err:
        api.login("test@example.org", secrets.token_hex())
    assert "interne" not in str(err.value)
    api.close()


def test_upload_et_exports():
    def server(request):
        if request.url.path == "/imports":
            assert request.method == "POST" and b'name="fichier"' in request.content
            return httpx.Response(422, json={"detail": "Fichier CSV vide."})
        if request.url.path == "/alertes/5/pdf":
            return httpx.Response(
                200, headers={"content-type": "application/pdf"}, content=b"%PDF-1.4"
            )
        if request.url.path == "/alertes/export.csv":
            assert (
                request.url.params["modele"] == "Duo"
                and "page" not in request.url.params
            )
            return httpx.Response(
                200, headers={"content-type": "text/csv"}, content=b"id,modele\n5,Duo\n"
            )
        return httpx.Response(200, json={"detail": "aucun fichier"})

    api = ApiClient(httpx.MockTransport(server))
    with pytest.raises(ApiError, match="CSV vide"):
        api.upload(b"")
    assert api.pdf(5).startswith(b"%PDF-")
    assert b"Duo" in api.csv({"modele": "Duo"})
    with pytest.raises(ApiError, match="indisponible"):
        api.pdf(6)
    api.close()
