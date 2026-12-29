"""Contrôles fonctionnels sur les comptes et schémas éphémères du conftest."""

import logging
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import COOKIE, fingerprint
from backend.app.models import Analyste, SessionAnalyste


def test_session_renouvelee_et_journaux(public, credentials, caplog, capsys):
    caplog.set_level(logging.INFO)
    invalid = secrets.token_urlsafe()
    refused = public.post("/auth/login", json={**credentials, "password": invalid})
    malformed = public.post("/auth/login", json={"password": invalid})
    assert refused.status_code == 401 and malformed.status_code == 422
    assert COOKIE not in public.cookies
    first = public.post("/auth/login", json=credentials)
    assert first.status_code == 200
    previous = public.cookies[COOKIE]
    second = public.post("/auth/login", json=credentials)
    assert second.status_code == 200
    current = public.cookies[COOKIE]
    assert not secrets.compare_digest(previous, current)
    cookie = next(c for c in public.cookies.jar if c.name == COOKIE)
    assert cookie.has_nonstandard_attr("HttpOnly")
    assert cookie.get_nonstandard_attr("SameSite") == "strict"
    with Session(public.app.state.db) as db:
        assert db.get(SessionAnalyste, fingerprint(previous)) is None
        assert db.get(SessionAnalyste, fingerprint(current)) is not None
        encoded = db.scalar(select(Analyste.mot_de_passe_hash))
        assert encoded.startswith("$argon2id$")

    me = public.get("/auth/me")
    assert me.status_code == 200 and me.json() == second.json()
    assert public.post("/auth/logout").status_code == 204
    assert COOKIE not in public.cookies
    assert public.post("/auth/logout").status_code == 204
    assert (
        public.post("/analyser", files={"fichier": ("x.csv", "x")}).status_code == 401
    )
    responses = (malformed, refused, first, second, me)
    assert all(r.headers["cache-control"] == "no-store" for r in responses)
    out, err = capsys.readouterr()
    observed = caplog.text + out + err + "".join(r.text for r in responses)
    assert all(
        value not in observed
        for value in (credentials["password"], invalid, previous, current, encoded)
    )
