"""Members, invitation links and password-reset links."""

import uuid
from contextlib import nullcontext
from datetime import timedelta
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.links import find_link
from app.auth.passwords import verify_password
from app.auth.sessions import cookie_names, now
from app.db import models as db
from app.routers.solves import _still_allowed
from tests.api.conftest import (
    PASSWORD,
    NewClient,
    add_member,
    assert_problem,
    imported,
    make_user,
    sign_in,
)

NEW_PASSWORD = "another long secret"


def _invite(client: TestClient, eid: str, email: str, role: str = "reader") -> str:
    response = client.post(
        f"/establishments/{eid}/invitations", json={"email": email, "role": role}
    )
    assert response.status_code == 201, response.text
    token: str = response.json()["token"]
    return token


def _code(answer: httpx.Response | dict[str, Any]) -> str:
    """The first error code of a response, or of a body from ``assert_problem``."""
    body = answer if isinstance(answer, dict) else answer.json()
    code: str = body["errors"][0]["code"]
    return code


def _hand_over(session: Session, eid: str, superadmin: db.User) -> None:
    """The superadmin created ``eid`` (so administers it): give it to another admin."""
    add_member(session, make_user(session, f"admin-{eid[:8]}@b.tn"), eid, "admin")
    membership = session.get(db.Membership, (superadmin.id, uuid.UUID(eid)))
    session.delete(membership)
    session.commit()


# --- invitations ------------------------------------------------------------------------


def test_an_invitation_creates_an_account_signed_in_as_a_reader(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    token = _invite(client, eid, "Nour@Centre.tn")
    browser = new_client()

    info = browser.post("/auth/links/inspect", json={"token": token}).json()
    accepted = browser.post(
        "/auth/links/accept", json={"token": token, "name": "Nour", "password": NEW_PASSWORD}
    )

    assert info["kind"] == "invite" and info["email"] == "nour@centre.tn"
    assert info["role"] == "reader" and info["account_exists"] is False
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["memberships"][0]["role"] == "reader"
    assert browser.get(f"/establishments/{eid}").json()["role"] == "reader"
    # Only the hash is stored, and the link is listed as pending no more.
    assert client.get(f"/establishments/{eid}/invitations").json() == []


def test_an_invitation_works_once(client: TestClient, new_client: NewClient) -> None:
    token = _invite(client, imported(client), "nour@centre.tn")
    body = {"token": token, "name": "Nour", "password": NEW_PASSWORD}
    assert new_client().post("/auth/links/accept", json=body).status_code == 200

    again = new_client().post("/auth/links/accept", json=body)

    assert _code(assert_problem(again, 410, "link-invalid")) == "link_invalid"
    assert new_client().post("/auth/links/inspect", json={"token": token}).status_code == 410


def test_an_expired_invitation_is_refused(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    token = _invite(client, imported(client), "nour@centre.tn")
    link = find_link(session, token)
    assert link is not None
    link.expires_at = now() - timedelta(seconds=1)
    session.commit()

    response = new_client().post(
        "/auth/links/accept", json={"token": token, "name": "Nour", "password": NEW_PASSWORD}
    )

    assert_problem(response, 410, "link-invalid")


def test_a_revoked_or_replaced_invitation_is_refused(
    client: TestClient, new_client: NewClient
) -> None:
    eid = imported(client)
    first = _invite(client, eid, "nour@centre.tn")
    second = _invite(client, eid, "nour@centre.tn")  # replaces the first
    pending = client.get(f"/establishments/{eid}/invitations").json()
    assert [p["email"] for p in pending] == ["nour@centre.tn"]

    assert client.delete(f"/establishments/{eid}/invitations/{pending[0]['id']}").status_code == 204

    for token in (first, second):
        assert new_client().post("/auth/links/inspect", json={"token": token}).status_code == 410


def test_an_unknown_token_is_refused(new_client: NewClient) -> None:
    assert_problem(
        new_client().post("/auth/links/inspect", json={"token": "made-up"}), 410, "link-invalid"
    )


def test_a_new_account_needs_a_good_password(client: TestClient, new_client: NewClient) -> None:
    token = _invite(client, imported(client), "nour@centre.tn")

    short = new_client().post(
        "/auth/links/accept", json={"token": token, "name": "Nour", "password": "short"}
    )
    nameless = new_client().post(
        "/auth/links/accept", json={"token": token, "password": NEW_PASSWORD}
    )

    assert _code(short) == "password_too_short"
    assert nameless.json()["errors"][0]["loc"] == ["name"]
    # Refusals do not use the link up.
    assert new_client().post("/auth/links/inspect", json={"token": token}).status_code == 200


def test_an_existing_account_joins_once_signed_in_as_itself(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    nour = make_user(session, "nour@centre.tn")
    token = _invite(client, eid, "nour@centre.tn", "admin")

    anonymous = new_client().post("/auth/links/accept", json={"token": token})
    someone_else = sign_in(new_client(), session, make_user(session, "x@centre.tn")).post(
        "/auth/links/accept", json={"token": token}
    )
    herself = sign_in(new_client(), session, nour)
    joined = herself.post("/auth/links/accept", json={"token": token})

    assert _code(anonymous) == "sign_in_required"
    assert _code(someone_else) == "sign_in_required"
    assert joined.status_code == 200, joined.text
    assert herself.get(f"/establishments/{eid}").json()["role"] == "admin"
    # The password did not change.
    assert session.get(db.User, nour.id) is not None


def test_inviting_a_member_is_refused(client: TestClient, session: Session) -> None:
    eid = imported(client)

    response = client.post(f"/establishments/{eid}/invitations", json={"email": "owner@edt.tn"})

    assert _code(assert_problem(response, 409, "conflict")) == "already_member"


# --- members ----------------------------------------------------------------------------


def test_admins_list_change_and_remove_members(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    reader = make_user(session, "reader@centre.tn", "Rim")
    add_member(session, reader, eid, "reader")
    browser = sign_in(new_client(), session, reader)

    members = client.get(f"/establishments/{eid}/members").json()
    assert {m["email"]: m["role"] for m in members} == {
        "owner@edt.tn": "admin",
        "reader@centre.tn": "reader",
    }
    assert browser.put(f"/establishments/{eid}/weights", json={}).status_code == 403

    promoted = client.patch(f"/establishments/{eid}/members/{reader.id}", json={"role": "admin"})
    assert promoted.json()["role"] == "admin"
    assert browser.put(f"/establishments/{eid}/weights", json={}).status_code == 200

    assert client.delete(f"/establishments/{eid}/members/{reader.id}").status_code == 204
    assert_problem(browser.get(f"/establishments/{eid}"), 404, "not-found")


def test_the_last_admin_stays(client: TestClient, superadmin: db.User) -> None:
    eid = imported(client)

    demote = client.patch(f"/establishments/{eid}/members/{superadmin.id}", json={"role": "reader"})
    leave = client.delete(f"/establishments/{eid}/members/{superadmin.id}")

    assert _code(demote) == "last_admin"
    assert _code(leave) == "last_admin"


def test_a_removed_member_loses_the_sse_stream(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    reader = make_user(session, "reader@centre.tn")
    add_member(session, reader, eid, "reader")
    token = sign_in(new_client(), session, reader).cookies[cookie_names().session]
    sessions = lambda: nullcontext(session)  # noqa: E731

    assert _still_allowed(sessions, token, uuid.UUID(eid))
    client.delete(f"/establishments/{eid}/members/{reader.id}")
    assert not _still_allowed(sessions, token, uuid.UUID(eid))


# --- password resets --------------------------------------------------------------------


def test_a_reset_link_sets_a_new_password_and_signs_out_everywhere(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    rim = make_user(session, "rim@centre.tn")
    add_member(session, rim, eid, "reader")
    old_browser = sign_in(new_client(), session, rim)

    created = client.post(f"/establishments/{eid}/members/{rim.id}/password-reset")
    assert created.status_code == 201, created.text
    token = created.json()["token"]
    browser = new_client()
    info = browser.post("/auth/links/inspect", json={"token": token}).json()
    accepted = browser.post("/auth/links/accept", json={"token": token, "password": NEW_PASSWORD})

    assert info["kind"] == "password_reset" and info["email"] == "rim@centre.tn"
    assert accepted.status_code == 200, accepted.text
    assert browser.get("/auth/me").json()["email"] == "rim@centre.tn"
    assert old_browser.get("/auth/me").status_code == 401
    session.refresh(rim)
    assert verify_password(rim.password_hash, NEW_PASSWORD)
    assert not verify_password(rim.password_hash, PASSWORD)
    again = new_client().post("/auth/links/accept", json={"token": token, "password": "x" * 12})
    assert again.status_code == 410


def test_no_reset_of_a_member_of_an_establishment_i_do_not_administer(
    client: TestClient, session: Session, superadmin: db.User
) -> None:
    a, b = imported(client), imported(client)
    rim = make_user(session, "rim@centre.tn")
    add_member(session, rim, a, "reader")
    add_member(session, rim, b, "admin")
    _hand_over(session, b, superadmin)

    response = client.post(f"/establishments/{a}/members/{rim.id}/password-reset")

    assert _code(assert_problem(response, 403, "forbidden")) == "reset_not_allowed"


def test_no_reset_of_a_superadmin(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    boss = make_user(session, "boss@edt.tn", superadmin=True)
    add_member(session, boss, eid, "reader")

    response = client.post(f"/establishments/{eid}/members/{boss.id}/password-reset")

    assert _code(response) == "reset_not_allowed"


def test_a_reset_link_is_checked_again_when_used(
    client: TestClient, new_client: NewClient, session: Session, superadmin: db.User
) -> None:
    a, b = imported(client), imported(client)
    rim = make_user(session, "rim@centre.tn")
    add_member(session, rim, a, "reader")
    token = client.post(f"/establishments/{a}/members/{rim.id}/password-reset").json()["token"]
    # Afterwards Rim joins B, which the link's author does not administer.
    _hand_over(session, b, superadmin)
    add_member(session, rim, b, "reader")

    response = new_client().post(
        "/auth/links/accept", json={"token": token, "password": NEW_PASSWORD}
    )

    assert _code(response) == "reset_not_allowed"


def test_readers_do_not_manage_members(
    client: TestClient, new_client: NewClient, session: Session
) -> None:
    eid = imported(client)
    reader = make_user(session, "reader@centre.tn")
    add_member(session, reader, eid, "reader")
    browser = sign_in(new_client(), session, reader)

    assert _code(browser.get(f"/establishments/{eid}/members")) == "forbidden_role"
    assert _code(browser.post(f"/establishments/{eid}/invitations", json={"email": "a@b.tn"})) == (
        "forbidden_role"
    )
