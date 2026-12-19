"""Server-side sessions, carried by an httpOnly cookie.

The cookie holds a random token; the database keeps only its sha256, so the session table
cannot be replayed if it leaks. A session expires after ``session_idle_days`` without use
(sliding) and in any case ``session_max_days`` after the login (absolute). Deleting the row
revokes it at once.

A second cookie, readable by the page, carries the session's CSRF token: the interface
sends it back in the ``X-CSRF-Token`` header of every state-changing request.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import models as db

# The sliding expiry is refreshed at most this often: no write on every request.
TOUCH_INTERVAL = timedelta(minutes=1)
CSRF_HEADER = "X-CSRF-Token"


def now() -> datetime:
    return datetime.now(UTC)


def normalise_email(email: str) -> str:
    return email.strip().lower()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class CookieNames:
    session: str
    csrf: str


def cookie_names() -> CookieNames:
    # __Host-: the browser refuses the cookie unless Secure, Path=/ and without Domain, so a
    # sibling subdomain cannot plant or overwrite it. Needs Secure, hence the condition.
    if get_settings().cookie_secure:
        return CookieNames("__Host-edt_session", "__Host-edt_csrf")
    return CookieNames("edt_session", "edt_csrf")


def open_session(session: Session, user: db.User, user_agent: str | None) -> tuple[str, str]:
    """Create a session; returns (cookie token, CSRF token). The caller commits."""
    settings = get_settings()
    token, csrf = new_token(), new_token()
    moment = now()
    session.add(
        db.UserSession(
            token_hash=token_hash(token),
            user_id=user.id,
            csrf_token=csrf,
            user_agent=(user_agent or "")[: db.NAME_LENGTH] or None,
            created_at=moment,
            last_seen_at=moment,
            expires_at=moment + timedelta(days=settings.session_max_days),
        )
    )
    return token, csrf


def is_alive(row: db.UserSession, moment: datetime) -> bool:
    idle = timedelta(days=get_settings().session_idle_days)
    return moment < row.expires_at and moment < row.last_seen_at + idle


def find_session(session: Session, token: str | None) -> db.UserSession | None:
    """The live session of this token, its expiry slid forward; None if unknown or expired
    (an expired row is deleted). Commits when it writes."""
    if not token:
        return None
    row = session.get(db.UserSession, token_hash(token))
    if row is None:
        return None
    moment = now()
    if not is_alive(row, moment):
        session.delete(row)
        session.commit()
        return None
    if moment - row.last_seen_at >= TOUCH_INTERVAL:
        row.last_seen_at = moment
        session.commit()
    return row


def close_session(session: Session, token: str | None) -> None:
    if token:
        session.execute(
            delete(db.UserSession).where(db.UserSession.token_hash == token_hash(token))
        )


def close_user_sessions(session: Session, user_id: uuid.UUID, keep: str | None = None) -> None:
    """Revoke every session of a user (password changed or reset), except ``keep`` (a hash)."""
    query = delete(db.UserSession).where(db.UserSession.user_id == user_id)
    if keep is not None:
        query = query.where(db.UserSession.token_hash != keep)
    session.execute(query)


def session_token(request: Request) -> str | None:
    return request.cookies.get(cookie_names().session)


def set_cookies(response: Response, token: str, csrf: str) -> None:
    settings = get_settings()
    names = cookie_names()
    max_age = settings.session_max_days * 24 * 3600
    # The CSRF cookie is readable by the page: it is the value the page must echo in the
    # X-CSRF-Token header.
    for name, value, http_only in ((names.session, token, True), (names.csrf, csrf, False)):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            path="/",
            secure=settings.cookie_secure,
            httponly=http_only,
            samesite="lax",
        )


def clear_cookies(response: Response) -> None:
    settings = get_settings()
    names = cookie_names()
    for name, http_only in ((names.session, True), (names.csrf, False)):
        response.delete_cookie(
            name, path="/", secure=settings.cookie_secure, httponly=http_only, samesite="lax"
        )


def purge_expired(session: Session) -> int:
    """Delete expired sessions (housekeeping, from the command line)."""
    moment = now()
    idle = timedelta(days=get_settings().session_idle_days)
    result = session.execute(
        delete(db.UserSession).where(
            (db.UserSession.expires_at <= moment) | (db.UserSession.last_seen_at <= moment - idle)
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


def user_by_email(session: Session, email: str) -> db.User | None:
    return session.scalar(select(db.User).where(db.User.email == normalise_email(email)))
