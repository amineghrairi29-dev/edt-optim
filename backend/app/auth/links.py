"""Single-use links: invitations to an establishment and password resets made by an admin.

There is no email service in V1: the API returns the link once to the admin, who passes it
on. Only the token's sha256 is stored. A link is consumed atomically (a second use, or
an expired or revoked link, finds nothing).
"""

import uuid
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth.sessions import new_token, normalise_email, now, token_hash
from app.config import get_settings
from app.db import models as db


def create_invitation(
    session: Session,
    establishment_id: uuid.UUID,
    email: str,
    role: db.Role,
    created_by: uuid.UUID,
) -> tuple[str, db.AuthToken]:
    """A new invitation (the earlier pending ones for this email are revoked)."""
    email = normalise_email(email)
    session.execute(
        delete(db.AuthToken).where(
            db.AuthToken.kind == db.TokenKind.INVITE,
            db.AuthToken.establishment_id == establishment_id,
            db.AuthToken.email == email,
            db.AuthToken.used_at.is_(None),
        )
    )
    return _create(
        session,
        db.AuthToken(
            kind=db.TokenKind.INVITE,
            establishment_id=establishment_id,
            email=email,
            role=role,
            created_by=created_by,
        ),
        timedelta(days=get_settings().invite_valid_days),
    )


def create_reset(
    session: Session, establishment_id: uuid.UUID, user: db.User, created_by: uuid.UUID
) -> tuple[str, db.AuthToken]:
    """A password-reset link for ``user`` (the earlier pending ones are revoked)."""
    session.execute(
        delete(db.AuthToken).where(
            db.AuthToken.kind == db.TokenKind.PASSWORD_RESET,
            db.AuthToken.user_id == user.id,
            db.AuthToken.used_at.is_(None),
        )
    )
    return _create(
        session,
        db.AuthToken(
            kind=db.TokenKind.PASSWORD_RESET,
            establishment_id=establishment_id,
            email=user.email,
            user_id=user.id,
            created_by=created_by,
        ),
        timedelta(hours=get_settings().reset_valid_hours),
    )


def _create(session: Session, row: db.AuthToken, valid: timedelta) -> tuple[str, db.AuthToken]:
    token = new_token()
    moment = now()
    row.token_hash = token_hash(token)
    row.created_at = moment
    row.expires_at = moment + valid
    session.add(row)
    session.flush()
    return token, row


def find_link(session: Session, token: str) -> db.AuthToken | None:
    """The link if it can still be used (unknown, used, expired or revoked: None)."""
    row = session.scalar(select(db.AuthToken).where(db.AuthToken.token_hash == token_hash(token)))
    if row is None or row.used_at is not None or row.expires_at <= now():
        return None
    return row


def consume_link(session: Session, link: db.AuthToken) -> bool:
    """Mark the link used; False if another request used it first."""
    used = session.execute(
        update(db.AuthToken)
        .where(db.AuthToken.id == link.id, db.AuthToken.used_at.is_(None))
        .values(used_at=now())
        .returning(db.AuthToken.id)
    ).first()
    return used is not None


def pending_invitations(session: Session, establishment_id: uuid.UUID) -> list[db.AuthToken]:
    return list(
        session.scalars(
            select(db.AuthToken)
            .where(
                db.AuthToken.establishment_id == establishment_id,
                db.AuthToken.kind == db.TokenKind.INVITE,
                db.AuthToken.used_at.is_(None),
                db.AuthToken.expires_at > now(),
            )
            .order_by(db.AuthToken.created_at)
        )
    )


def can_reset(session: Session, admin_id: uuid.UUID | None, user: db.User) -> bool:
    """An admin may reset a user's password only if every establishment of that user is one
    the requester administers: otherwise the requester could take over an account that
    opens other clients' data. Never a superadmin's (that right is global)."""
    if admin_id is None or user.is_superadmin:
        return False
    theirs = set(
        session.scalars(
            select(db.Membership.establishment_id).where(db.Membership.user_id == user.id)
        )
    )
    administered = set(
        session.scalars(
            select(db.Membership.establishment_id).where(
                db.Membership.user_id == admin_id, db.Membership.role == db.Role.ADMIN
            )
        )
    )
    return bool(theirs) and theirs <= administered
