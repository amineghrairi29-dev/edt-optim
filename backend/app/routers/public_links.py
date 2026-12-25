"""The public link of an establishment: create, regenerate, revoke (admins).

One token per establishment (32 random bytes). Regenerating replaces it at once: the old
link, and every QR code printed with it, stops working.
"""

import io
import secrets

import segno
from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, coded, not_found
from app.routers.deps import AdminEstablishmentDep, CurrentUserDep, SessionDep
from app.schemas import PublicLinkRead

router = APIRouter(
    prefix="/establishments/{establishment_id}/public-link",
    tags=["public"],
    responses=PROBLEM_RESPONSES,
)


def public_url(token: str, group_id: str | None = None) -> str:
    base = get_settings().public_base_url.rstrip("/")
    return f"{base}/p/{token}" + (f"?g={group_id}" if group_id else "")


def qr_svg(url: str, scale: int = 8) -> str:
    """A QR code (error correction M: survives a smudge on a printed sheet)."""
    out = io.BytesIO()
    segno.make(url, error="m").save(
        out, kind="svg", scale=scale, border=2, xmldecl=False, svgclass=None, lineclass=None
    )
    return out.getvalue().decode()


def _read(link: db.PublicLink) -> PublicLinkRead:
    return PublicLinkRead(token=link.token, url=public_url(link.token), created_at=link.created_at)


def _link(session: SessionDep, establishment: db.Establishment) -> db.PublicLink:
    link = session.get(db.PublicLink, establishment.id)
    if link is None:
        raise coded(404, "not-found", "Not found", "no_public_link", "no public link yet")
    return link


@router.get("", summary="The public link (404 `no_public_link` when there is none)")
def read_public_link(establishment: AdminEstablishmentDep, session: SessionDep) -> PublicLinkRead:
    return _read(_link(session, establishment))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create or regenerate the public link",
    description="A new token: the previous link, and the QR codes printed with it, stop "
    "working at once.",
)
def regenerate_public_link(
    establishment: AdminEstablishmentDep, user: CurrentUserDep, session: SessionDep
) -> PublicLinkRead:
    link = session.get(db.PublicLink, establishment.id)
    if link is None:
        link = db.PublicLink(establishment_id=establishment.id)
        session.add(link)
    link.token = secrets.token_urlsafe(32)
    link.created_by = user.id
    session.commit()
    session.refresh(link)
    return _read(link)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke the public link")
def revoke_public_link(establishment: AdminEstablishmentDep, session: SessionDep) -> None:
    session.delete(_link(session, establishment))
    session.commit()


@router.get(
    "/qr.svg",
    summary="QR code of the public link, or of one group's page",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def public_link_qr(
    establishment: AdminEstablishmentDep, session: SessionDep, group_id: str | None = None
) -> Response:
    link = _link(session, establishment)
    if group_id is not None and (
        session.scalar(
            select(db.StudentGroup.id).where(
                db.StudentGroup.establishment_id == establishment.id,
                db.StudentGroup.id == group_id,
            )
        )
        is None
    ):
        raise not_found("group", group_id)
    return Response(
        qr_svg(public_url(link.token, group_id)),
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, no-store"},
    )
