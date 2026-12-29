from sqlalchemy import text

from backend.app.core.security import COOKIE


def test_session(public, credentials):
    for path in (
        "/auth/me",
        "/imports",
        "/alertes",
        "/transactions",
        "/dashboard",
        "/assistant",
    ):
        assert public.get(path).status_code == 401
    assert public.post("/imports", files={"fichier": ("x.csv", "x")}).status_code == 401
    for path in (
        "/imports/1",
        "/alertes/1",
        "/alertes/1/pdf",
        "/alertes/export.csv",
        "/transactions/1",
    ):
        assert public.get(path).status_code == 401
    login = "/auth/login"
    bad = public.post(login, json={"password": credentials["password"]})
    assert bad.status_code == 422 and credentials["password"] not in bad.text
    assert (
        public.post(login, json={**credentials, "password": "incorrect"}).status_code
        == 401
    )
    assert (
        public.post(
            login, json=credentials, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    res = public.post(login, json=credentials)
    assert res.status_code == 200 and "HttpOnly" in res.headers["set-cookie"]
    assert public.get("/auth/me").json() == res.json()
    token = public.cookies[COOKIE]
    assert public.post("/auth/logout").status_code == 204
    public.cookies.set(COOKIE, token)
    assert public.get("/auth/me").status_code == 401


def test_expiration(client):
    with client.app.state.db.begin() as conn:
        conn.execute(text("UPDATE sessions SET expiration = now()"))
    assert client.get("/auth/me").status_code == 401
