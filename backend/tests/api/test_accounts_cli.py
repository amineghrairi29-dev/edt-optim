"""Account administration from the command line (python -m app.cli)."""

import io
import uuid

import pytest
from sqlalchemy.orm import Session

from app.auth.passwords import verify_password
from app.auth.sessions import open_session, user_by_email
from app.cli import main
from app.db import models as db
from tests.api.conftest import make_user

SECRET = "a first long secret"


def _run(session: Session, monkeypatch: pytest.MonkeyPatch, *argv: str, stdin: str = "") -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin + "\n"))
    return main(list(argv), session=session)


def test_create_the_first_superadmin_then_an_establishment(
    session: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run(
        session,
        monkeypatch,
        *("create-user", "--email", " Admin@Centre.TN", "--name", "Admin"),
        *("--superadmin", "--password-stdin"),
        stdin=SECRET,
    )

    assert code == 0
    user = user_by_email(session, "admin@centre.tn")
    assert user is not None and user.is_superadmin
    assert verify_password(user.password_hash, SECRET)

    capsys.readouterr()
    assert (
        _run(
            session,
            monkeypatch,
            "create-establishment",
            "--name",
            "Centre",
            "--admin",
            "admin@centre.tn",
        )
        == 0
    )
    eid = capsys.readouterr().out.strip()
    membership = session.get(db.Membership, (user.id, uuid.UUID(eid)))
    assert membership is not None and membership.role is db.Role.ADMIN


def test_create_user_refuses_a_weak_password_and_a_duplicate(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = ("create-user", "--email", "a@centre.tn", "--name", "A", "--password-stdin")

    assert _run(session, monkeypatch, *args, stdin="short") == 1
    assert user_by_email(session, "a@centre.tn") is None
    assert _run(session, monkeypatch, *args, stdin=SECRET) == 0
    assert _run(session, monkeypatch, *args, stdin=SECRET) == 1


def test_superadmin_is_granted_and_revoked(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(session, "a@centre.tn")

    assert _run(session, monkeypatch, "set-superadmin", "--email", "a@centre.tn") == 0
    session.refresh(user)
    assert user.is_superadmin
    assert _run(session, monkeypatch, "set-superadmin", "--email", "a@centre.tn", "--revoke") == 0
    session.refresh(user)
    assert not user.is_superadmin


def test_reset_password_signs_out_everywhere(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(session, "a@centre.tn")
    open_session(session, user, None)
    session.commit()

    code = _run(
        session,
        monkeypatch,
        "reset-password",
        "--email",
        "a@centre.tn",
        "--password-stdin",
        stdin=SECRET,
    )

    assert code == 0
    session.refresh(user)
    assert verify_password(user.password_hash, SECRET)
    assert session.query(db.UserSession).filter_by(user_id=user.id).count() == 0


def test_unknown_account(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run(session, monkeypatch, "set-superadmin", "--email", "nobody@centre.tn") == 1
