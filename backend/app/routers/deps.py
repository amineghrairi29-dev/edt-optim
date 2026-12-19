"""Shared route dependencies: database session, signed-in user, access to an establishment.

Every route needs a signed-in user except the few in ``app.main.PUBLIC_ROUTES`` (a test
walks the route table). Access to an establishment:

- not a member (or no such establishment): 404, the same answer, so its existence is not
  revealed;
- a reader on a state-changing method: 403 ``forbidden_role``;
- ``EstablishmentDep`` decides by method (safe methods for every member, the others for
  admins): a new route is admin-only unless it says otherwise.

State-changing requests also pass the CSRF checks: the browser says the request is
same-origin (``Sec-Fetch-Site``, or a trusted ``Origin`` for a browser without it), and the
``X-CSRF-Token`` header matches the session's token.
"""

import secrets
import uuid
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.sessions import CSRF_HEADER, find_session, session_token
from app.config import get_settings
from app.db import models as db
from app.db.session import get_session
from app.errors import forbidden, not_authenticated, not_found

SessionDep = Annotated[Session, Depends(get_session)]
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def check_origin(request: Request) -> None:
    """Refuse a state-changing request made by another site (also on public routes: login
    CSRF). Requests from non-browser clients carry neither header and pass: they cannot
    ride on a browser's cookies."""
    if request.method in SAFE_METHODS:
        return
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        if site not in ("same-origin", "none"):
            raise forbidden("csrf_failed", "cross-site request refused")
        return
    origin = request.headers.get("origin")
    if origin is not None and origin not in get_settings().trusted_origins:
        raise forbidden("csrf_failed", "cross-site request refused")


def check_csrf_token(request: Request, row: db.UserSession) -> None:
    if request.method in SAFE_METHODS:
        return
    sent = request.headers.get(CSRF_HEADER)
    if not sent or not secrets.compare_digest(sent.encode(), row.csrf_token.encode()):
        raise forbidden("csrf_failed", "missing or wrong CSRF token")


def current_session(request: Request, session: SessionDep) -> db.UserSession:
    """The signed-in session (401 without one), after the CSRF checks."""
    check_origin(request)
    row = find_session(session, session_token(request))
    if row is None:
        raise not_authenticated()
    check_csrf_token(request, row)
    return row


def optional_session(request: Request, session: SessionDep) -> db.UserSession | None:
    """The session if there is one (public routes that also serve signed-in users)."""
    check_origin(request)
    row = find_session(session, session_token(request))
    if row is not None:
        check_csrf_token(request, row)
    return row


CurrentSessionDep = Annotated[db.UserSession, Depends(current_session)]


def current_user(row: CurrentSessionDep) -> db.User:
    return row.user


CurrentUserDep = Annotated[db.User, Depends(current_user)]


def membership_of(
    session: Session, user_id: uuid.UUID, establishment_id: uuid.UUID
) -> db.Membership:
    """The user's membership (404 as for an unknown establishment if none)."""
    membership = session.get(db.Membership, (user_id, establishment_id))
    if membership is None:
        raise not_found("establishment", str(establishment_id))
    return membership


def get_membership(
    establishment_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> db.Membership:
    return membership_of(session, user.id, establishment_id)


MembershipDep = Annotated[db.Membership, Depends(get_membership)]


def _establishment(session: Session, membership: db.Membership) -> db.Establishment:
    establishment = session.get(db.Establishment, membership.establishment_id)
    if establishment is None:  # deleted in between (the membership cascades)
        raise not_found("establishment", str(membership.establishment_id))
    return establishment


def require_admin(membership: db.Membership) -> None:
    if membership.role is not db.Role.ADMIN:
        raise forbidden("forbidden_role", "this action is reserved to the establishment's admins")


def get_establishment(
    request: Request, membership: MembershipDep, session: SessionDep
) -> db.Establishment:
    """Members read; admins change (decided by the method)."""
    if request.method not in SAFE_METHODS:
        require_admin(membership)
    return _establishment(session, membership)


def get_member_establishment(membership: MembershipDep, session: SessionDep) -> db.Establishment:
    """Any member, whatever the method (a reader may start an export)."""
    return _establishment(session, membership)


def get_admin_establishment(membership: MembershipDep, session: SessionDep) -> db.Establishment:
    """Admins only, also for reading (members, invitations)."""
    require_admin(membership)
    return _establishment(session, membership)


EstablishmentDep = Annotated[db.Establishment, Depends(get_establishment)]
MemberEstablishmentDep = Annotated[db.Establishment, Depends(get_member_establishment)]
AdminEstablishmentDep = Annotated[db.Establishment, Depends(get_admin_establishment)]
