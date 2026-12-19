"""Sign in and out, cookies, CSRF, the login limiter and session expiry."""

from datetime import timedelta
from typing import Any

import pytest
import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.sessions import CSRF_HEADER, cookie_names, now, token_hash
from app.config import get_settings
from app.db import models as db
from app.routers import auth
from tests.api.conftest import (
    PASSWORD,
    NewClient,
    add_member,
    assert_problem,
    make_user,
    new_establishment,
    sign_in,
)


def _login(test_client: TestClient, email: str, password: str = PASSWORD) -> Any:
    return test_client.post("/auth/login", json={"email": email, "password": password})


# --- login ------------------------------------------------------------------------------


@pytest.mark.redis
def test_login_sets_hardened_cookies_and_opens_a_session(
    new_client: NewClient, session: Session, redis_client: redis.Redis
) -> None:
    make_user(session, "amel@centre.tn", "Amel")
    browser = new_client()

    response = browser.post("/auth/login", json={"email": " Amel@Centre.TN ", "password": PASSWORD})

    assert response.status_code == 200, response.text
    assert response.json()["email"] == "amel@centre.tn"
    cookies = response.headers.get_list("set-cookie")
    names = cookie_names()
    session_cookie = next(c for c in cookies if c.startswith(names.session + "="))
    csrf_cookie = next(c for c in cookies if c.startswith(names.csrf + "="))
    for cookie in (session_cookie, csrf_cookie):
        lowered = cookie.lower()
        assert "secure" in lowered and "samesite=lax" in lowered and "path=/" in lowered
        assert "domain=" not in lowered  # required by the __Host- prefix
    assert "httponly" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()  # the page reads it to echo it
    assert names.session.startswith("__Host-")
    # Only the token's hash is stored.
    token = browser.cookies[names.session]
    assert session.get(db.UserSession, token_hash(token)) is not None
    assert browser.get("/auth/me").json()["name"] == "Amel"


@pytest.mark.redis
def test_wrong_password_and_unknown_email_get_the_same_answer(
    new_client: NewClient, session: Session, redis_client: redis.Redis
) -> None:
    make_user(session, "amel@centre.tn")
    browser = new_client()

    wrong = browser.post("/auth/login", json={"email": "amel@centre.tn", "password": "nope"})
    unknown = browser.post("/auth/login", json={"email": "who@centre.tn", "password": "nope"})

    assert_problem(wrong, 401, "invalid-credentials")
    assert wrong.json() == unknown.json()
    assert wrong.status_code == unknown.status_code
    assert "set-cookie" not in wrong.headers


@pytest.mark.redis
def test_failed_logins_are_limited_per_account_and_ip(
    new_client: NewClient, session: Session, redis_client: redis.Redis
) -> None:
    make_user(session, "amel@centre.tn")
    browser = new_client()
    for _ in range(get_settings().login_max_failures):
        assert _login(browser, "amel@centre.tn", "wrong").status_code == 401

    blocked = browser.post("/auth/login", json={"email": "amel@centre.tn", "password": PASSWORD})

    body = assert_problem(blocked, 429, "too-many-attempts")
    assert body["errors"][0]["code"] == "too_many_attempts"
    assert 0 < int(blocked.headers["Retry-After"]) <= get_settings().login_window_s
    # An unknown email is limited the same way: the 429 does not reveal accounts.
    for _ in range(get_settings().login_max_failures):
        _login(browser, "ghost@centre.tn", "wrong")
    assert _login(browser, "ghost@centre.tn", "wrong").status_code == 429
    # Another account from the same IP is not blocked yet.
    make_user(session, "sami@centre.tn")
    assert _login(browser, "sami@centre.tn").status_code == 200


@pytest.mark.redis
def test_failures_per_ip_are_limited_across_accounts(
    new_client: NewClient,
    session: Session,
    redis_client: redis.Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "login_max_failures_per_ip", 3)
    make_user(session, "amel@centre.tn")
    browser = new_client()
    for email in ("a@x.tn", "b@x.tn", "c@x.tn"):
        _login(browser, email, "wrong")

    assert_problem(_login(browser, "amel@centre.tn"), 429, "too-many-attempts")


@pytest.mark.redis
def test_a_success_clears_the_account_counter(
    new_client: NewClient, session: Session, redis_client: redis.Redis
) -> None:
    make_user(session, "amel@centre.tn")
    browser = new_client()
    for _ in range(get_settings().login_max_failures - 1):
        _login(browser, "amel@centre.tn", "wrong")
    assert _login(browser, "amel@centre.tn").status_code == 200

    for _ in range(get_settings().login_max_failures - 1):
        _login(browser, "amel@centre.tn", "wrong")
    assert _login(browser, "amel@centre.tn").status_code == 200


def test_login_fails_closed_without_redis(
    app: FastAPI, new_client: NewClient, session: Session
) -> None:
    make_user(session, "amel@centre.tn")
    app.dependency_overrides[auth.get_auth_redis] = lambda: redis.Redis(
        host="127.0.0.1", port=1, socket_connect_timeout=0.2
    )

    assert_problem(_login(new_client(), "amel@centre.tn"), 503, "limiter-unavailable")


# --- session ----------------------------------------------------------------------------


def test_every_route_but_the_public_ones_needs_a_session(new_client: NewClient) -> None:
    anonymous = new_client()

    assert_problem(anonymous.get("/establishments"), 401, "not-authenticated")
    assert_problem(anonymous.get("/auth/me"), 401, "not-authenticated")
    assert_problem(anonymous.get("/excel/template"), 401, "not-authenticated")
    assert anonymous.get("/health").status_code == 200


def test_logout_revokes_the_session(
    new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    browser = sign_in(new_client(), session, superadmin)
    token = browser.cookies[cookie_names().session]

    response = browser.post("/auth/logout")

    assert response.status_code == 204
    assert session.get(db.UserSession, token_hash(token)) is None
    replay = new_client()
    replay.cookies.set(cookie_names().session, token)
    assert_problem(replay.get("/auth/me"), 401, "not-authenticated")


def _session_row(session: Session, test_client: TestClient) -> db.UserSession:
    row = session.get(db.UserSession, token_hash(test_client.cookies[cookie_names().session]))
    assert row is not None
    return row


def test_an_idle_session_expires(
    new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    browser = sign_in(new_client(), session, superadmin)
    row = _session_row(session, browser)
    row.last_seen_at = now() - timedelta(days=get_settings().session_idle_days, seconds=1)
    session.commit()

    assert_problem(browser.get("/auth/me"), 401, "not-authenticated")
    assert (
        session.scalar(select(db.UserSession).where(db.UserSession.user_id == superadmin.id))
        is None
    )


def test_use_slides_the_idle_expiry(
    new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    browser = sign_in(new_client(), session, superadmin)
    row = _session_row(session, browser)
    row.last_seen_at = now() - timedelta(days=get_settings().session_idle_days - 1)
    session.commit()

    assert browser.get("/auth/me").status_code == 200

    session.refresh(row)
    assert now() - row.last_seen_at < timedelta(minutes=1)


def test_a_session_expires_at_its_absolute_limit_however_active(
    new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    browser = sign_in(new_client(), session, superadmin)
    row = _session_row(session, browser)
    row.expires_at = now() - timedelta(seconds=1)  # last_seen_at is fresh
    session.commit()

    assert_problem(browser.get("/auth/me"), 401, "not-authenticated")


def test_me_lists_the_memberships(
    new_client: NewClient, session: Session, client: TestClient
) -> None:
    eid = new_establishment(client, "Les Berges")
    reader = make_user(session, "reader@centre.tn", "Lecteur")
    add_member(session, reader, eid, "reader")

    body = sign_in(new_client(), session, reader).get("/auth/me").json()

    assert body["is_superadmin"] is False
    assert body["memberships"] == [
        {"establishment_id": eid, "establishment_name": "Les Berges", "role": "reader"}
    ]


# --- CSRF -------------------------------------------------------------------------------


def test_a_state_changing_request_needs_the_csrf_header(client: TestClient) -> None:
    del client.headers[CSRF_HEADER]

    body = assert_problem(client.post("/establishments", json={"name": "X"}), 403, "forbidden")

    assert body["errors"][0]["code"] == "csrf_failed"
    assert client.get("/establishments").status_code == 200  # reading needs no token


def test_a_wrong_csrf_token_is_refused(client: TestClient) -> None:
    client.headers[CSRF_HEADER] = "forged"

    assert_problem(client.post("/establishments", json={"name": "X"}), 403, "forbidden")


def test_the_csrf_token_of_another_session_is_refused(
    new_client: NewClient, session: Session, client: TestClient
) -> None:
    other = sign_in(new_client(), session, make_user(session, "other@centre.tn"))
    client.headers[CSRF_HEADER] = other.headers[CSRF_HEADER]

    assert_problem(client.post("/establishments", json={"name": "X"}), 403, "forbidden")


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://evil.example"},
    ],
)
def test_a_cross_site_request_is_refused_even_with_the_token(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post("/establishments", json={"name": "X"}, headers=headers)

    assert response.json()["errors"][0]["code"] == "csrf_failed"


def test_a_same_origin_browser_request_passes(client: TestClient) -> None:
    response = client.post(
        "/establishments",
        json={"name": "X"},
        headers={"Sec-Fetch-Site": "same-origin", "Origin": "https://evil.example"},
    )

    assert response.status_code == 201  # Sec-Fetch-Site decides when the browser sends it


def test_login_from_another_site_is_refused(new_client: NewClient, session: Session) -> None:
    make_user(session, "amel@centre.tn")

    response = new_client().post(
        "/auth/login",
        json={"email": "amel@centre.tn", "password": PASSWORD},
        headers={"Sec-Fetch-Site": "cross-site"},
    )

    assert response.json()["errors"][0]["code"] == "csrf_failed"


# --- password ---------------------------------------------------------------------------


def test_change_password_signs_out_the_other_sessions(
    new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    here = sign_in(new_client(), session, superadmin)
    elsewhere = sign_in(new_client(), session, superadmin)

    response = here.post(
        "/auth/password",
        json={"current_password": PASSWORD, "new_password": "a brand new secret"},
    )

    assert response.status_code == 204, response.text
    assert here.get("/auth/me").status_code == 200
    assert elsewhere.get("/auth/me").status_code == 401


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"current_password": "wrong", "new_password": "a brand new secret"}, "wrong_password"),
        ({"current_password": PASSWORD, "new_password": "short"}, "password_too_short"),
        ({"current_password": PASSWORD, "new_password": "owner@edt.tn"}, "password_is_email"),
    ],
)
def test_change_password_is_checked(client: TestClient, body: dict[str, str], code: str) -> None:
    response = client.post("/auth/password", json=body)

    assert assert_problem(response, 422, "invalid-data")["errors"][0]["code"] == code


# --- sign-up ----------------------------------------------------------------------------

_SIGNUP = {"email": "new@centre.tn", "name": "New", "password": "a long enough secret"}


def test_signup_is_disabled_by_default(new_client: NewClient) -> None:
    assert_problem(new_client().post("/auth/signup", json=_SIGNUP), 404, "not-found")


def test_signup_when_enabled_creates_an_account_without_establishment(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "allow_signup", True)
    browser = new_client()

    response = browser.post("/auth/signup", json=_SIGNUP)

    assert response.status_code == 201, response.text
    assert browser.get("/auth/me").json()["memberships"] == []
    assert browser.get("/establishments").json() == []
    assert browser.post("/auth/signup", json=_SIGNUP).json()["errors"][0]["code"] == "email_taken"
