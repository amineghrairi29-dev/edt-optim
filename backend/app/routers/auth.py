"""Sign in and out, the signed-in user, and the use of single-use links.

The session lives in an httpOnly cookie (an EventSource cannot send an Authorization
header, and the interface proxies /api on the same origin). A failed login always gets the
same answer, whether the email exists or not; failures are limited per (email, IP) and per
IP (429).
"""

from functools import lru_cache
from typing import Annotated

import redis
from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import ratelimit
from app.auth.links import can_reset, consume_link, find_link
from app.auth.passwords import hash_password, needs_rehash, password_problem, verify_password
from app.auth.sessions import (
    clear_cookies,
    close_session,
    close_user_sessions,
    now,
    open_session,
    session_token,
    set_cookies,
    user_by_email,
)
from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, Problem, coded, unprocessable
from app.events import redis_client
from app.routers.deps import (
    CurrentSessionDep,
    CurrentUserDep,
    SessionDep,
    check_origin,
    optional_session,
)
from app.schemas import (
    LinkAccept,
    LinkInfo,
    LinkToken,
    LoginRequest,
    Me,
    MembershipRead,
    PasswordChange,
    SignupRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"], responses=PROBLEM_RESPONSES)

INVALID_CREDENTIALS = "wrong email or password"


@lru_cache
def _shared_redis(url: str) -> redis.Redis:
    return redis_client(url)


def get_auth_redis() -> redis.Redis:
    return _shared_redis(get_settings().redis_url)


AuthRedisDep = Annotated[redis.Redis, Depends(get_auth_redis)]
OptionalSessionDep = Annotated[db.UserSession | None, Depends(optional_session)]


def me(session: Session, user: db.User) -> Me:
    rows = session.execute(
        select(db.Membership, db.Establishment.name)
        .join(db.Establishment, db.Establishment.id == db.Membership.establishment_id)
        .where(db.Membership.user_id == user.id)
        .order_by(db.Establishment.name, db.Establishment.created_at)
    )
    return Me(
        id=user.id,
        email=user.email,
        name=user.name,
        is_superadmin=user.is_superadmin,
        memberships=[
            MembershipRead(
                establishment_id=m.establishment_id, establishment_name=name, role=m.role
            )
            for m, name in rows
        ],
    )


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def checked_password(password: str, email: str, field: str = "password") -> str:
    """The Argon2 hash of an accepted password (422 with the policy's code otherwise)."""
    problem = password_problem(password, email)
    if problem is not None:
        message = {
            "password_too_short": "the password is too short (10 characters at least)",
            "password_too_long": "the password is too long (128 characters at most)",
            "password_is_email": "the password cannot be the email",
        }[problem]
        raise unprocessable(message, [ErrorItem(code=problem, message=message, loc=[field])])
    return hash_password(password)


def _sign_in(session: Session, request: Request, response: Response, user: db.User) -> Me:
    close_session(session, session_token(request))  # a session already in the browser
    token, csrf = open_session(session, user, request.headers.get("user-agent"))
    session.commit()
    set_cookies(response, token, csrf)
    return me(session, user)


_LOGIN_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": Problem, "description": "Wrong email or password (same answer for both)"},
    429: {"model": Problem, "description": "Too many failures: wait `Retry-After` seconds"},
    503: {"model": Problem, "description": "Login limiter unreachable (Redis)"},
}


@router.post(
    "/login",
    summary="Sign in",
    description="Sets the session cookie (httpOnly) and the CSRF cookie (to echo in "
    "`X-CSRF-Token`). The same 401 whether the email exists or not.",
    dependencies=[Depends(check_origin)],
    responses=_LOGIN_RESPONSES,
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    client: AuthRedisDep,
) -> Me:
    ip = client_ip(request)
    try:
        limit = ratelimit.check(client, body.email, ip)
    except redis.RedisError as exc:
        # Fail closed: without the counter, nothing would stop a password-guessing run.
        raise ApiError(
            503, "limiter-unavailable", "Service unavailable", "try again in a moment"
        ) from exc
    if limit.blocked:
        message = "too many failed attempts; try again later"
        raise ApiError(
            429,
            "too-many-attempts",
            "Too many attempts",
            message,
            [ErrorItem(code="too_many_attempts", message=message)],
            headers={"Retry-After": str(limit.retry_after_s)},
        )
    user = user_by_email(session, body.email)
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        ratelimit.record_failure(client, body.email, ip)
        raise coded(
            401,
            "invalid-credentials",
            "Invalid credentials",
            "invalid_credentials",
            INVALID_CREDENTIALS,
        )
    ratelimit.record_success(client, body.email, ip)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    return _sign_in(session, request, response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out")
def logout(response: Response, row: CurrentSessionDep, session: SessionDep) -> None:
    session.delete(row)
    session.commit()
    clear_cookies(response)


@router.get("/me", summary="The signed-in user and their establishments")
def get_me(user: CurrentUserDep, session: SessionDep) -> Me:
    return me(session, user)


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change my password",
    description="Signs out every other session of the account.",
)
def change_password(body: PasswordChange, row: CurrentSessionDep, session: SessionDep) -> None:
    user = row.user
    if not verify_password(user.password_hash, body.current_password):
        raise unprocessable(
            "the current password is wrong",
            [
                ErrorItem(
                    code="wrong_password",
                    message="the current password is wrong",
                    loc=["current_password"],
                )
            ],
        )
    user.password_hash = checked_password(body.new_password, user.email, "new_password")
    user.password_changed_at = now()
    close_user_sessions(session, user.id, keep=row.token_hash)
    session.commit()


@router.post(
    "/signup",
    status_code=status.HTTP_201_CREATED,
    summary="Create an account (only when sign-up is enabled)",
    description="Off by default (`ALLOW_SIGNUP`): 404. The account has no establishment "
    "until an admin invites it.",
    dependencies=[Depends(check_origin)],
)
def signup(body: SignupRequest, request: Request, response: Response, session: SessionDep) -> Me:
    if not get_settings().allow_signup:
        raise ApiError(404, "not-found", "Not found", "sign-up is disabled")
    if user_by_email(session, body.email) is not None:
        raise coded(409, "conflict", "Conflict", "email_taken", "an account uses this email")
    user = db.User(
        email=body.email, name=body.name, password_hash=checked_password(body.password, body.email)
    )
    session.add(user)
    session.flush()
    return _sign_in(session, request, response, user)


# --- single-use links -----------------------------------------------------------------------


def _link_gone() -> ApiError:
    return coded(
        410,
        "link-invalid",
        "Link invalid",
        "link_invalid",
        "this link has expired, was already used or was revoked",
    )


def _usable_link(session: Session, token: str) -> db.AuthToken:
    link = find_link(session, token)
    if link is None:
        raise _link_gone()
    return link


@router.post(
    "/links/inspect",
    summary="What a single-use link does",
    description="The token travels in the body (never in a URL, which servers log). "
    "410 if it expired, was used or was revoked.",
    dependencies=[Depends(check_origin)],
)
def inspect_link(body: LinkToken, session: SessionDep, current: OptionalSessionDep) -> LinkInfo:
    link = _usable_link(session, body.token)
    establishment = session.get(db.Establishment, link.establishment_id)
    assert establishment is not None  # the link cascades with it
    return LinkInfo(
        kind=link.kind,
        establishment_name=establishment.name,
        email=link.email,
        role=link.role,
        account_exists=user_by_email(session, link.email) is not None,
        signed_in_email=current.user.email if current else None,
    )


@router.post(
    "/links/accept",
    summary="Use a single-use link",
    description="""- Invitation, no account for its email: `name` and `password` create the
  account, which joins the establishment and is signed in.
- Invitation, the account exists: the caller must be signed in as that account (409
  `sign_in_required` otherwise); it joins the establishment.
- Password reset: `password` replaces the password, every session of the account is
  signed out, and a new one is opened.

The link is then used up (410 afterwards).""",
    dependencies=[Depends(check_origin)],
)
def accept_link(
    body: LinkAccept,
    request: Request,
    response: Response,
    session: SessionDep,
    current: OptionalSessionDep,
) -> Me:
    link = _usable_link(session, body.token)
    if link.kind is db.TokenKind.PASSWORD_RESET:
        return _reset(session, request, response, link, body)
    return _join(session, request, response, link, body, current)


def _missing(field: str) -> ApiError:
    message = f"{field} is required"
    return unprocessable(message, [ErrorItem(code="missing", message=message, loc=[field])])


def _use(session: Session, link: db.AuthToken) -> None:
    if not consume_link(session, link):
        raise _link_gone()


def _join(
    session: Session,
    request: Request,
    response: Response,
    link: db.AuthToken,
    body: LinkAccept,
    current: db.UserSession | None,
) -> Me:
    assert link.role is not None
    user = user_by_email(session, link.email)
    if user is not None:
        if current is None or current.user_id != user.id:
            raise coded(
                409,
                "conflict",
                "Conflict",
                "sign_in_required",
                f"sign in as {link.email} first, then open the link again",
            )
        _use(session, link)
        if session.get(db.Membership, (user.id, link.establishment_id)) is None:
            session.add(
                db.Membership(
                    user_id=user.id, establishment_id=link.establishment_id, role=link.role
                )
            )
        session.commit()
        return me(session, user)

    if body.name is None:
        raise _missing("name")
    if body.password is None:
        raise _missing("password")
    password_hash = checked_password(body.password, link.email)
    _use(session, link)
    user = db.User(email=link.email, name=body.name, password_hash=password_hash)
    session.add(user)
    session.flush()
    session.add(
        db.Membership(user_id=user.id, establishment_id=link.establishment_id, role=link.role)
    )
    return _sign_in(session, request, response, user)


def _reset(
    session: Session, request: Request, response: Response, link: db.AuthToken, body: LinkAccept
) -> Me:
    user = session.get(db.User, link.user_id) if link.user_id else None
    if user is None:
        raise _link_gone()
    # Checked again: the admin may have lost the right since the link was made.
    if not can_reset(session, link.created_by, user):
        raise coded(
            403,
            "forbidden",
            "Forbidden",
            "reset_not_allowed",
            "this link can no longer reset the password",
        )
    if body.password is None:
        raise _missing("password")
    password_hash = checked_password(body.password, user.email)
    _use(session, link)
    user.password_hash = password_hash
    user.password_changed_at = now()
    close_user_sessions(session, user.id)
    return _sign_in(session, request, response, user)
