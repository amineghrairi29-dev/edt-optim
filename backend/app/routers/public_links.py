"""The public link of an establishment: create, regenerate, revoke (admins).

One token per establishment (32 random bytes). Regenerating replaces it at once: the old
link, and every QR code printed with it, stops working.
"""

import io
import secrets
import uuid
from datetime import UTC, datetime

import segno
from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, coded, not_found, unprocessable
from app.export.jobs import ExportJob, ExportStatus, save_job
from app.export.qr import QrInput, QrSheet, qr_file_name
from app.routers.branding import print_branding
from app.routers.deps import AdminEstablishmentDep, CurrentUserDep, SessionDep
from app.routers.exports import ExportDispatcherDep, ExportRedisDep
from app.routers.public import TodayDep, current_published, published_versions
from app.schemas import PublicLinkRead, QrCodesRequest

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


@router.post(
    "/qr-codes",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Print the QR codes of the groups (PDF)",
    description="One A4 page per group of the published timetable (all of them, or "
    "`group_ids` in this order), in French and Arabic. A job of the export worker: follow "
    "and download it as any export. 409 `nothing_published`.",
    responses={503: {"description": "Task queue unreachable"}},
)
def print_qr_codes(
    body: QrCodesRequest,
    establishment: AdminEstablishmentDep,
    session: SessionDep,
    client: ExportRedisDep,
    dispatch: ExportDispatcherDep,
    today: TodayDep,
    response: Response,
) -> ExportJob:
    link = _link(session, establishment)
    published = published_versions(session, establishment.id)
    if not published:
        raise coded(
            409, "conflict", "Conflict", "nothing_published", "no timetable is published yet"
        )
    current = current_published(published, today)
    groups = {g.id: g.name for g in current.instance.groups}
    wanted = list(dict.fromkeys(body.group_ids)) if body.group_ids else list(groups)
    unknown = [g for g in wanted if g not in groups]
    if unknown:
        raise unprocessable(
            "unknown groups",
            [
                ErrorItem(
                    code="unknown_export_id",
                    message=f"group '{g}' is not in the published timetable",
                    entity="group",
                    id=g,
                )
                for g in unknown
            ],
        )
    now = datetime.now(UTC)
    data = QrInput(
        establishment=establishment.name,
        term=current.term.label,
        sheets=[QrSheet(group=groups[g], url=public_url(link.token, g)) for g in wanted],
        generated_at=now,
        branding=print_branding(session, establishment.id),
    )
    job = ExportJob(
        id=uuid.uuid4(),
        establishment_id=establishment.id,
        status=ExportStatus.QUEUED,
        format="pdf",
        view="group",
        locale="fr",
        pages=len(wanted),
        file_name=qr_file_name(now),
    )
    save_job(client, job)
    try:
        dispatch(job.id, {"qr": data.model_dump(mode="json")})
    except Exception as exc:
        save_job(
            client,
            job.model_copy(
                update={"status": ExportStatus.FAILED, "error": "the task queue is not reachable"}
            ),
        )
        raise ApiError(
            503, "queue-unavailable", "Service unavailable", "the task queue is not reachable"
        ) from exc
    response.headers["Location"] = f"/establishments/{establishment.id}/exports/{job.id}"
    return job
