"""Exports of a timetable (PDF or Excel): a job for the export worker, then a download.

The API never prints a file: it reads the solve, sends everything the document needs to the
"export" queue, and serves the file once the worker has stored it in Redis.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import quote

import redis
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.colours import stored_colours
from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, conflict, not_found, unprocessable
from app.export.jobs import (
    EXPORT_TIME_LIMIT_S,
    ExportJob,
    ExportStatus,
    load_file,
    load_job,
    save_job,
)
from app.export.model import ExportInput, ExportRequest, entity_ids, file_name
from app.export.pdf import PDF_MEDIA_TYPE
from app.export.xlsx import XLSX_MEDIA_TYPE
from app.routers.branding import print_branding
from app.routers.deps import (
    EstablishmentDep,
    MemberEstablishmentDep,
    MembershipDep,
    SessionDep,
)
from app.routers.versions import assignments_of, get_version
from solver.models import Instance
from solver.result import Assignment, SolveStatus

router = APIRouter(prefix="/establishments/{establishment_id}", tags=["exports"])

ExportDispatcher = Callable[[uuid.UUID, dict[str, Any]], None]
MEDIA_TYPES = {"pdf": PDF_MEDIA_TYPE, "xlsx": XLSX_MEDIA_TYPE}


# --- dependencies (overridden in tests) --------------------------------------------------


def dispatch_export(export_id: uuid.UUID, payload: dict[str, Any]) -> None:
    from worker.tasks import export_task

    export_task.apply_async(args=[str(export_id), payload], time_limit=EXPORT_TIME_LIMIT_S)


def get_export_dispatcher() -> ExportDispatcher:
    return dispatch_export


@lru_cache
def _shared_redis(url: str) -> redis.Redis:
    return redis.Redis.from_url(url)  # bytes: files are binary


def get_export_redis() -> redis.Redis:
    return _shared_redis(get_settings().redis_url)


ExportRedisDep = Annotated[redis.Redis, Depends(get_export_redis)]
ExportDispatcherDep = Annotated[ExportDispatcher, Depends(get_export_dispatcher)]


# --- routes ----------------------------------------------------------------------------


@router.post(
    "/solves/{run_id}/exports",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Export a timetable (PDF or Excel)",
    description="Creates an export job for the worker: one page (PDF) or sheet (Excel) per "
    "group, teacher or room (`ids`, or all of them). Follow it with `GET .../exports/{id}`, "
    "then download `.../file`. 409 if the solve has no timetable; jobs and files expire "
    "after 15 minutes.",
    responses={
        **PROBLEM_RESPONSES,
        409: {"description": "The solve has no timetable"},
        503: {"description": "Task queue unreachable"},
    },
)
def start_export(
    run_id: uuid.UUID,
    body: ExportRequest,
    establishment: MemberEstablishmentDep,  # exporting is reading: readers may
    session: SessionDep,
    client: ExportRedisDep,
    dispatch: ExportDispatcherDep,
    response: Response,
) -> ExportJob:
    run = session.get(db.SolveRun, run_id)
    if run is None or run.establishment_id != establishment.id:
        raise not_found("solve", str(run_id))
    rows = list(
        session.scalars(
            select(db.Assignment)
            .where(db.Assignment.solve_run_id == run.id)
            .order_by(db.Assignment.lesson_id, db.Assignment.session_index)
        )
    )
    if not rows:
        message = "this solve has no timetable to export"
        raise conflict(
            message,
            [ErrorItem(code="no_timetable", message=message, entity="solve", id=str(run.id))],
        )
    return _export(
        _Source(
            instance=Instance.model_validate(run.instance_snapshot),
            assignments=[
                Assignment(
                    lesson_id=r.lesson_id,
                    session_index=r.session_index,
                    day=r.day,
                    start_period=r.start_period,
                    room_id=r.room_id,
                    week=r.week,
                )
                for r in rows
            ],
            score=run.score,
            optimal=run.status == SolveStatus.OPTIMAL,
            generated_at=run.finished_at or run.created_at,
            what="solve",
            solve_id=run.id,
        ),
        body,
        establishment,
        session,
        client,
        dispatch,
        response,
    )


@router.post(
    "/versions/{version_id}/exports",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Export a version (PDF or Excel)",
    description="As for a solve: one page or sheet per group, teacher or room. Readers export "
    "the published and archived versions (a draft is unknown to them).",
    responses={**PROBLEM_RESPONSES, 503: {"description": "Task queue unreachable"}},
)
def start_version_export(
    version_id: uuid.UUID,
    body: ExportRequest,
    establishment: MemberEstablishmentDep,  # exporting is reading: readers may
    membership: MembershipDep,
    session: SessionDep,
    client: ExportRedisDep,
    dispatch: ExportDispatcherDep,
    response: Response,
) -> ExportJob:
    version = get_version(session, establishment, membership, version_id)
    return _export(
        _Source(
            instance=Instance.model_validate(version.instance_snapshot),
            assignments=assignments_of(session, version.id),
            score=version.score,
            optimal=False,
            generated_at=version.published_at or version.created_at,
            what="version",
            version_id=version.id,
        ),
        body,
        establishment,
        session,
        client,
        dispatch,
        response,
    )


@dataclass(frozen=True)
class _Source:
    """What is exported: a solve's timetable or a version's."""

    instance: Instance
    assignments: list[Assignment]
    score: dict[str, Any] | None
    optimal: bool
    generated_at: datetime
    what: str
    solve_id: uuid.UUID | None = None
    version_id: uuid.UUID | None = None


def _export(
    source: _Source,
    body: ExportRequest,
    establishment: db.Establishment,
    session: Session,
    client: redis.Redis,
    dispatch: ExportDispatcher,
    response: Response,
) -> ExportJob:
    instance = source.instance
    known = set(entity_ids(instance, body.view))
    unknown = [i for i in dict.fromkeys(body.ids or []) if i not in known]
    if unknown:
        raise unprocessable(
            f"unknown {body.view} ids",
            [
                ErrorItem(
                    code="unknown_export_id",
                    message=f"{body.view} '{i}' is not in this {source.what}",
                    entity=body.view,
                    id=i,
                )
                for i in unknown
            ],
        )

    data = ExportInput(
        request=body,
        establishment=establishment.name,
        instance=instance,
        assignments=source.assignments,
        score=source.score["total"] if source.score else None,
        weeks=source.score.get("weeks", 1) if source.score else 1,
        optimal=source.optimal,
        generated_at=source.generated_at,
        colours=stored_colours(session, establishment.id),  # the colours of the screen
        branding=print_branding(session, establishment.id),
    )
    job = ExportJob(
        id=uuid.uuid4(),
        establishment_id=establishment.id,
        solve_id=source.solve_id,
        version_id=source.version_id,
        status=ExportStatus.QUEUED,
        format=body.format,
        view=body.view,
        locale=body.locale,
        pages=len(dict.fromkeys(body.ids)) if body.ids else len(known),
        file_name=file_name(body),
    )
    save_job(client, job)
    try:
        dispatch(job.id, data.model_dump(mode="json"))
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


def _job(client: redis.Redis, establishment: db.Establishment, export_id: uuid.UUID) -> ExportJob:
    job = load_job(client, export_id)
    if job is None or job.establishment_id != establishment.id:
        raise not_found("export", str(export_id))
    return job


@router.get(
    "/exports/{export_id}",
    summary="Follow an export",
    description="`queued`, `running`, then `done` (download the file) or `failed` (`error`). "
    "404 once expired (15 minutes).",
    responses=PROBLEM_RESPONSES,
)
def get_export(
    export_id: uuid.UUID, establishment: EstablishmentDep, client: ExportRedisDep
) -> ExportJob:
    return _job(client, establishment, export_id)


@router.get(
    "/exports/{export_id}/file",
    summary="Download an export",
    response_class=Response,
    responses={
        **PROBLEM_RESPONSES,
        200: {
            "content": {PDF_MEDIA_TYPE: {}, XLSX_MEDIA_TYPE: {}},
            "description": "The PDF or the workbook (attachment)",
        },
        409: {"description": "The export is not done"},
    },
)
def download_export(
    export_id: uuid.UUID, establishment: EstablishmentDep, client: ExportRedisDep
) -> Response:
    job = _job(client, establishment, export_id)
    content = load_file(client, export_id) if job.status is ExportStatus.DONE else None
    if content is None:
        message = f"the export is {job.status.value}"
        raise conflict(
            message,
            [ErrorItem(code="export_not_ready", message=message, entity="export", id=str(job.id))],
        )
    name = job.file_name
    return Response(
        content,
        media_type=MEDIA_TYPES[job.format],
        headers={
            "Content-Disposition": f'attachment; filename="{name}"; '
            f"filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )
