"""Members of an establishment, invitations and password resets (admins only).

An establishment always keeps at least one admin: removing or demoting the last one is
refused (409 ``last_admin``).
"""

import uuid

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.links import can_reset, create_invitation, create_reset, pending_invitations
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, coded, forbidden, not_found
from app.routers.deps import AdminEstablishmentDep, CurrentUserDep, SessionDep
from app.schemas import (
    InvitationCreate,
    InvitationRead,
    LinkCreated,
    MemberRead,
    MemberUpdate,
)

router = APIRouter(
    prefix="/establishments/{establishment_id}", tags=["members"], responses=PROBLEM_RESPONSES
)


def _read(membership: db.Membership) -> MemberRead:
    return MemberRead(
        user_id=membership.user_id,
        email=membership.user.email,
        name=membership.user.name,
        role=membership.role,
        since=membership.created_at,
    )


def _member(session: Session, establishment: db.Establishment, user_id: uuid.UUID) -> db.Membership:
    membership = session.get(db.Membership, (user_id, establishment.id))
    if membership is None:
        raise not_found("member", str(user_id))
    return membership


def _keep_an_admin(session: Session, membership: db.Membership) -> None:
    if membership.role is not db.Role.ADMIN:
        return
    # Locked: two admins demoting each other at the same time cannot both pass.
    admins = session.scalars(
        select(db.Membership.user_id)
        .where(
            db.Membership.establishment_id == membership.establishment_id,
            db.Membership.role == db.Role.ADMIN,
        )
        .with_for_update()
    ).all()
    if len(admins) <= 1:
        raise coded(
            409, "conflict", "Conflict", "last_admin", "an establishment keeps at least one admin"
        )


@router.get("/members", summary="List the members")
def list_members(establishment: AdminEstablishmentDep, session: SessionDep) -> list[MemberRead]:
    rows = session.scalars(
        select(db.Membership)
        .join(db.User, db.User.id == db.Membership.user_id)
        .where(db.Membership.establishment_id == establishment.id)
        .order_by(db.User.name, db.User.email)
    )
    return [_read(m) for m in rows]


@router.patch("/members/{user_id}", summary="Change a member's role")
def update_member(
    user_id: uuid.UUID,
    body: MemberUpdate,
    establishment: AdminEstablishmentDep,
    session: SessionDep,
) -> MemberRead:
    membership = _member(session, establishment, user_id)
    if body.role is not membership.role:
        _keep_an_admin(session, membership)
        membership.role = body.role
        session.commit()
    return _read(membership)


@router.delete(
    "/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a member",
    description="The account stays (it may belong to other establishments); it loses "
    "access to this one at its next request.",
)
def remove_member(
    user_id: uuid.UUID, establishment: AdminEstablishmentDep, session: SessionDep
) -> None:
    membership = _member(session, establishment, user_id)
    _keep_an_admin(session, membership)
    session.delete(membership)
    session.commit()


@router.post(
    "/members/{user_id}/password-reset",
    status_code=status.HTTP_201_CREATED,
    summary="Make a password-reset link",
    description="A single-use link, valid 24 hours, shown once: pass it on to the member. "
    "Allowed only if every establishment of the member is one you administer, and never "
    "for a superadmin (403 `reset_not_allowed`).",
)
def reset_password(
    user_id: uuid.UUID,
    establishment: AdminEstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
) -> LinkCreated:
    member = _member(session, establishment, user_id)
    if not can_reset(session, user.id, member.user):
        raise forbidden(
            "reset_not_allowed",
            "this member also belongs to establishments you do not administer",
        )
    token, link = create_reset(session, establishment.id, member.user, user.id)
    session.commit()
    return LinkCreated(
        id=link.id, kind=link.kind, email=link.email, token=token, expires_at=link.expires_at
    )


@router.get("/invitations", summary="Pending invitations")
def list_invitations(
    establishment: AdminEstablishmentDep, session: SessionDep
) -> list[InvitationRead]:
    return [
        InvitationRead.model_validate(i) for i in pending_invitations(session, establishment.id)
    ]


@router.post(
    "/invitations",
    status_code=status.HTTP_201_CREATED,
    summary="Invite someone",
    description="A single-use link, valid 7 days, shown once: pass it on to the person. "
    "A new invitation for the same email revokes the previous one. 409 `already_member`.",
)
def invite(
    body: InvitationCreate,
    establishment: AdminEstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
) -> LinkCreated:
    already = session.scalar(
        select(db.Membership)
        .join(db.User, db.User.id == db.Membership.user_id)
        .where(db.Membership.establishment_id == establishment.id, db.User.email == body.email)
    )
    if already is not None:
        raise coded(
            409, "conflict", "Conflict", "already_member", f"{body.email} is already a member"
        )
    token, link = create_invitation(session, establishment.id, body.email, body.role, user.id)
    session.commit()
    return LinkCreated(
        id=link.id, kind=link.kind, email=link.email, token=token, expires_at=link.expires_at
    )


@router.delete(
    "/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an invitation",
)
def revoke_invitation(
    invitation_id: uuid.UUID, establishment: AdminEstablishmentDep, session: SessionDep
) -> None:
    link = session.get(db.AuthToken, invitation_id)
    if (
        link is None
        or link.establishment_id != establishment.id
        or link.kind is not db.TokenKind.INVITE
        or link.used_at is not None
    ):
        raise not_found("invitation", str(invitation_id))
    session.delete(link)
    session.commit()
