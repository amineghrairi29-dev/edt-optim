"""Solve runs: start, follow (SSE), cancel, read results.

The API never solves: it stores a snapshot of the Instance, creates a "queued" run and
sends a task to the Celery worker.
"""

import json
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any, cast

import redis
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.sessions import find_session, session_token
from app.config import get_settings
from app.db import models as db
from app.db.session import get_engine
from app.errors import (
    PROBLEM_RESPONSES,
    ApiError,
    ErrorItem,
    conflict,
    not_authenticated,
    not_found,
    unprocessable,
    validation_items,
)
from app.events import (
    EventType,
    RedisEvents,
    progress_key,
    redis_client,
    request_cancel,
    stream_key,
)
from app.mapping import instance_data
from app.routers.deps import CurrentUserDep, EstablishmentDep, SessionDep, membership_of
from app.schemas import SolveDurations, SolveRequest, SolveRunRead, SolveRunSummary
from app.solves import TERMINAL, final_data, reap_stale_runs
from app.worker_presence import SOLVE_QUEUE, presence_cache
from solver.models import Instance, Semester
from solver.render import gap_pct
from solver.result import Assignment

router = APIRouter(
    prefix="/establishments/{establishment_id}/solves",
    tags=["solves"],
    responses=PROBLEM_RESPONSES,
)

SessionFactory = Callable[[], AbstractContextManager[Session]]
Dispatcher = Callable[[uuid.UUID, int], None]
KEEPALIVE_S = 15.0
# How much longer than the XREAD block the stream client waits for a reply. redis-py 8
# reads with a 5 s socket timeout by default: shorter than the block, every quiet stream
# raised TimeoutError ("Timeout reading from ...") instead of sending a keepalive.
READ_MARGIN_S = 10.0
# Stream entries as returned with decode_responses=True: [(id, {field: value})].
_Entries = list[tuple[str, dict[str, str]]]


# --- dependencies (overridden in tests) --------------------------------------------------


def dispatch_to_worker(run_id: uuid.UUID, time_limit_s: int) -> None:
    from worker.tasks import solve_task

    margin = get_settings().stale_margin_s
    # Hard limit: kills a stuck prefork child. No effect with the solo pool (Windows),
    # where only the reaper protects.
    solve_task.apply_async(args=[str(run_id)], time_limit=time_limit_s + margin)


def get_dispatcher() -> Dispatcher:
    return dispatch_to_worker


@lru_cache
def _shared_redis(url: str) -> redis.Redis:
    return redis_client(url)


def get_redis() -> redis.Redis:
    return _shared_redis(get_settings().redis_url)


def get_redis_url() -> str:
    return get_settings().redis_url


def get_session_factory() -> SessionFactory:
    """Short sessions for the SSE stream, which outlives the request's dependencies."""
    return lambda: Session(get_engine())


DispatcherDep = Annotated[Dispatcher, Depends(get_dispatcher)]
RedisDep = Annotated[redis.Redis, Depends(get_redis)]
Presence = Callable[[], bool]


def get_solve_presence(client: RedisDep) -> Presence:
    """Whether a worker reads the solve queue (heartbeats, cached a few seconds)."""
    return lambda: presence_cache.has_consumer(client, SOLVE_QUEUE)


PresenceDep = Annotated[Presence, Depends(get_solve_presence)]
SessionFactoryDep = Annotated[SessionFactory, Depends(get_session_factory)]


def _check_access(sessions: SessionFactory, token: str | None, establishment_id: uuid.UUID) -> None:
    """401 without a live session, 404 if not a member (as for the other routes)."""
    with sessions() as session:
        row = find_session(session, token)
        if row is None:
            raise not_authenticated()
        membership_of(session, row.user_id, establishment_id)


def _still_allowed(
    sessions: SessionFactory, token: str | None, establishment_id: uuid.UUID
) -> bool:
    try:
        _check_access(sessions, token, establishment_id)
    except ApiError:
        return False
    return True


async def stream_access(
    establishment_id: uuid.UUID, request: Request, sessions: SessionFactoryDep
) -> str | None:
    """Access check of the SSE stream. Not ``EstablishmentDep``: that one holds a database
    session for the whole request, and a stream lasts minutes."""
    token = session_token(request)
    await run_in_threadpool(_check_access, sessions, token, establishment_id)
    return token


# --- helpers ---------------------------------------------------------------------------


def weeks_of(snapshot: dict[str, Any]) -> int:
    """Weeks of a run's cycle, read from its snapshot (lessons there hold their resolved
    sessions, volumes included)."""
    fortnightly = any(lesson.get("fortnightly_sessions") for lesson in snapshot.get("lessons", []))
    return 2 if fortnightly else 1


def _summary(run: db.SolveRun) -> dict[str, Any]:
    gap = (
        gap_pct(run.objective_value, run.best_bound)
        if run.objective_value is not None and run.best_bound is not None
        else None
    )
    started_by = run.creator.name if run.creator else None
    return {
        **SolveRunSummary.model_validate(run).model_dump(),
        "gap_pct": gap,
        "started_by": started_by,
        "weeks": weeks_of(run.instance_snapshot),
    }


def _read(run: db.SolveRun) -> SolveRunRead:
    return SolveRunRead.model_validate(
        {**_summary(run), "stats": run.stats, "score": run.score, "diagnosis": run.diagnosis}
    )


def _get_run(session: Session, establishment: db.Establishment, run_id: uuid.UUID) -> db.SolveRun:
    run = session.get(db.SolveRun, run_id)
    if run is None or run.establishment_id != establishment.id:
        raise not_found("solve", str(run_id))
    return run


def _reap(session: Session, establishment_id: uuid.UUID) -> None:
    if reap_stale_runs(session, establishment_id, get_settings().stale_margin_s):
        session.commit()


# --- routes ----------------------------------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a solve",
    description="Validates the establishment's data (422 with every problem), stores a "
    "snapshot of the Instance, creates a queued run and sends it to the worker. At most one "
    "queued or running solve per establishment (409).",
    responses={503: {"description": "Task queue unreachable"}},
)
def start_solve(
    body: SolveRequest,
    establishment: EstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
    dispatch: DispatcherDep,
    response: Response,
) -> SolveRunRead:
    _reap(session, establishment.id)
    data = instance_data(session, establishment)
    try:
        instance = Instance.model_validate(data)
    except ValidationError as exc:
        raise unprocessable(
            "the establishment's data is not a valid instance", validation_items(exc, data)
        ) from exc

    active = session.scalar(
        select(db.SolveRun).where(
            db.SolveRun.establishment_id == establishment.id,
            db.SolveRun.job_status.in_(db.ACTIVE_JOB_STATUSES),
            db.SolveRun.kind != db.RunKind.CONTROL,  # a scenario's control runs beside
        )
    )
    if active is not None:
        raise _already_active(active.id, active.job_status)

    run = db.SolveRun(
        establishment_id=establishment.id,
        job_status=db.JobStatus.QUEUED,
        params={
            "time_limit_s": body.time_limit_s,
            "seed": body.seed,
            "num_workers": get_settings().solver_num_workers,
        },
        requested_mode=body.mode,
        instance_snapshot=instance.model_dump(mode="json"),
        created_by=user.id,
    )
    session.add(run)
    try:
        session.commit()
    except IntegrityError as exc:  # another request won the race (unique partial index)
        session.rollback()
        raise _already_active(None, db.JobStatus.QUEUED) from exc

    try:
        dispatch(run.id, body.time_limit_s)
    except Exception as exc:
        run.job_status = db.JobStatus.FAILED
        run.error = "the task queue is not reachable"
        run.finished_at = func.now()
        session.commit()
        raise ApiError(
            503, "queue-unavailable", "Service unavailable", "the task queue is not reachable"
        ) from exc

    response.headers["Location"] = f"/establishments/{establishment.id}/solves/{run.id}"
    return _read(run)


def _already_active(run_id: uuid.UUID | None, job_status: db.JobStatus) -> ApiError:
    message = f"a solve is already {job_status.value} for this establishment"
    return conflict(
        message,
        [
            ErrorItem(
                code="solve_in_progress",
                message=message,
                entity="solve",
                id=str(run_id) if run_id else None,
            )
        ],
    )


@router.get(
    "/durations",
    summary="Durations offered for a solve",
    description="Three durations and a default, chosen by the size of the current data "
    "(sessions of the two-week cycle: weekly ones, plus those held every other week; a "
    "lesson given in hours counts the sessions of its rhythm): small instances get short "
    "ones, large ones longer ones. Threshold and durations come from the server's "
    "configuration.",
)
def get_solve_durations(establishment: EstablishmentDep, session: SessionDep) -> SolveDurations:
    sessions = _session_count(session, establishment)
    settings = get_settings()
    durations, default = settings.solve_durations(sessions)
    return SolveDurations(
        sessions=sessions,
        large=sessions >= settings.solve_large_sessions,
        durations=list(durations),
        default=default,
    )


def _session_count(session: Session, establishment: db.Establishment) -> int:
    """Sessions to place, volumes resolved by the rhythm table (unknown volume: none)."""
    semester = Semester.model_validate(establishment.semester or {})
    rows = session.execute(
        select(
            db.Lesson.sessions_per_week,
            db.Lesson.fortnightly_sessions,
            db.Lesson.volume_h,
            db.Lesson.duration,
        ).where(db.Lesson.establishment_id == establishment.id)
    )
    total = 0
    for weekly, fortnightly, volume, duration in rows:
        if volume is None:
            total += (weekly or 0) + fortnightly
        elif (rhythm := semester.rhythm(volume, duration)) is not None:
            total += rhythm.sessions_per_week + rhythm.fortnightly_sessions
    return total


@router.get(
    "",
    summary="List solves (newest first)",
    description="Solves of the establishment's data; those of scenarios and their controls "
    "are listed with their scenario.",
)
def list_solves(establishment: EstablishmentDep, session: SessionDep) -> list[SolveRunSummary]:
    _reap(session, establishment.id)
    runs = session.scalars(
        select(db.SolveRun)
        .where(
            db.SolveRun.establishment_id == establishment.id,
            db.SolveRun.kind == db.RunKind.REGULAR,
        )
        .order_by(db.SolveRun.created_at.desc())
    )
    return [SolveRunSummary.model_validate(_summary(r)) for r in runs]


@router.get("/{run_id}", summary="Get a solve: status, result and score")
def get_solve(
    run_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> SolveRunRead:
    _reap(session, establishment.id)
    return _read(_get_run(session, establishment, run_id))


@router.get("/{run_id}/assignments", summary="Placed sessions of a solve")
def get_assignments(
    run_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> list[Assignment]:
    run = _get_run(session, establishment, run_id)
    rows = session.scalars(
        select(db.Assignment)
        .where(db.Assignment.solve_run_id == run.id)
        .order_by(db.Assignment.lesson_id, db.Assignment.session_index)
    )
    return [
        Assignment(
            lesson_id=r.lesson_id,
            session_index=r.session_index,
            day=r.day,
            start_period=r.start_period,
            room_id=r.room_id,
            week=r.week,
        )
        for r in rows
    ]


@router.get(
    "/{run_id}/instance",
    summary="Data of a solve (snapshot)",
    description="The Instance as it was when the solve started: lessons, teachers, rooms and "
    "groups may have changed since, the run's assignments refer to this snapshot.",
)
def get_solve_instance(
    run_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> Instance:
    return Instance.model_validate(_get_run(session, establishment, run_id).instance_snapshot)


@router.post(
    "/{run_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Cancel a solve",
    description="A queued run is cancelled at once. A running one stops within a second "
    "and keeps its best solution, if any (job status `cancelled`). 409 if already finished.",
)
def cancel_solve(
    run_id: uuid.UUID,
    establishment: EstablishmentDep,
    session: SessionDep,
    client: RedisDep,
) -> SolveRunRead:
    run = _get_run(session, establishment, run_id)
    if run.job_status in TERMINAL:
        message = f"the solve is already {run.job_status.value}"
        raise conflict(
            message,
            [ErrorItem(code="solve_finished", message=message, entity="solve", id=str(run.id))],
        )
    was_queued = session.execute(
        update(db.SolveRun)
        .where(db.SolveRun.id == run.id, db.SolveRun.job_status == db.JobStatus.QUEUED)
        .values(job_status=db.JobStatus.CANCELLED, reason="cancelled", finished_at=func.now())
        .returning(db.SolveRun.id)
    ).first()
    session.commit()
    session.refresh(run)
    if was_queued:
        RedisEvents(client, run.id).publish(EventType.FINAL, final_data(run))
    else:  # running (the worker may have just claimed it): ask it to stop
        request_cancel(client, run.id)
    return _read(run)


@router.get(
    "/{run_id}/events",
    summary="Follow a solve (Server-Sent Events)",
    description="""Event stream (`text/event-stream`):

- `state`: sent first, the run as stored, with the last progress (`progress`, or null);
- `status`: the run started;
- `progress`: an improving solution (`objective_value`, `best_bound`, `gap_pct`, `mode`,
  `elapsed_s`...). At most twice a second it carries `assignments`, compact arrays
  `[lesson_id, session_index, day, start_period, room_id | null, week | null]` (week `A`
  or `B` for a session held every other week);
- `final`: the run ended (`job_status`, `status`, `reason`, ...); the stream then closes.

Every event but `state` has an `id`: reconnecting with `Last-Event-ID` resumes right after
it, without loss or repeat. The `last_event_id` query parameter does the same, for a client
that opens a new EventSource (which cannot set headers); the header wins if both are set.""",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Event stream"}},
)
async def follow_solve(
    establishment_id: uuid.UUID,
    run_id: uuid.UUID,
    request: Request,
    token: Annotated[str | None, Depends(stream_access)],
    sessions: SessionFactoryDep,
    redis_url: Annotated[str, Depends(get_redis_url)],
    presence: PresenceDep,
    last_event_id: Annotated[str | None, Header()] = None,
    last_event_id_query: Annotated[
        str | None,
        Query(
            alias="last_event_id",
            pattern=r"^\d+-\d+$",
            description="Resume after this event id (same as the Last-Event-ID header).",
        ),
    ] = None,
) -> StreamingResponse:
    client = stream_client(redis_url)
    resume_after = last_event_id or last_event_id_query
    try:
        if resume_after:
            cursor = resume_after
        else:
            # Read the stream position BEFORE the stored state: an event published after
            # this point is then either in the state or read below, never lost.
            last = cast(_Entries, await client.xrevrange(stream_key(run_id), count=1))
            cursor = last[0][0] if last else "0-0"
        last_progress = cast(str | None, await client.get(progress_key(run_id)))
        state = await run_in_threadpool(_load_state, sessions, establishment_id, run_id)
        state["solve_worker"] = await run_in_threadpool(presence)
    except BaseException:
        await client.aclose()
        raise

    return StreamingResponse(
        _stream(
            request,
            client,
            sessions,
            _Target(establishment_id, run_id, token),
            presence,
            cursor,
            state,
            last_progress,
        ),
        media_type="text/event-stream",
        # no-transform: a compressing proxy would buffer the whole stream. Next.js
        # (`next start`) gzips responses and only skips those marked no-transform.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def stream_client(url: str) -> aioredis.Redis:
    """The SSE stream's Redis client: its read timeout outlasts the XREAD block."""
    return aioredis.Redis.from_url(
        url, decode_responses=True, socket_timeout=KEEPALIVE_S + READ_MARGIN_S
    )


def _load_state(
    sessions: SessionFactory, establishment_id: uuid.UUID, run_id: uuid.UUID
) -> dict[str, Any]:
    """The run as stored (404 problem if unknown), plus its final payload if it ended."""
    with sessions() as session:
        if reap_stale_runs(session, establishment_id, get_settings().stale_margin_s):
            session.commit()
        run = session.get(db.SolveRun, run_id)
        if run is None or run.establishment_id != establishment_id:
            raise not_found("solve", str(run_id))
        return {
            "run": SolveRunSummary.model_validate(_summary(run)).model_dump(mode="json"),
            "final": final_data(run) if run.job_status in TERMINAL else None,
        }


async def _state_sent() -> None:
    """Called once the state event is sent (a test hook to publish at that moment)."""


@dataclass(frozen=True)
class _Target:
    establishment_id: uuid.UUID
    run_id: uuid.UUID
    token: str | None  # the session's, checked again at each keepalive


async def _stream(
    request: Request,
    client: aioredis.Redis,
    sessions: SessionFactory,
    target: _Target,
    presence: Presence,
    cursor: str,
    state: dict[str, Any],
    last_progress: str | None,
) -> AsyncIterator[str]:
    """``state``, then the run's events. While the run waits in the queue, a ``worker`` event
    says when a solve worker appears or disappears (checked at each keepalive)."""
    establishment_id, run_id = target.establishment_id, target.run_id
    solve_worker: bool = state["solve_worker"]
    try:
        yield "retry: 2000\n\n"
        progress = json.loads(last_progress) if last_progress else None
        yield _sse(
            "state", {"run": state["run"], "progress": progress, "solve_worker": solve_worker}
        )
        if state["final"] is not None:
            yield _sse("final", state["final"])
            return
        await _state_sent()
        while not await request.is_disconnected():
            entries = cast(
                list[tuple[str, _Entries]],
                await client.xread(
                    {stream_key(run_id): cursor}, block=int(KEEPALIVE_S * 1000), count=100
                ),
            )
            if not entries:
                # Signed out, session expired or revoked, or no longer a member: stop. The
                # browser reconnects and gets the 401 or 404.
                if not await run_in_threadpool(
                    _still_allowed, sessions, target.token, establishment_id
                ):
                    return
                # Nothing for a while: the worker may be gone without a final event.
                state = await run_in_threadpool(_load_state, sessions, establishment_id, run_id)
                if state["final"] is not None:
                    yield _sse("final", state["final"])
                    return
                if state["run"]["job_status"] == db.JobStatus.QUEUED.value:
                    alive = await run_in_threadpool(presence)
                    if alive != solve_worker:
                        solve_worker = alive
                        yield _sse("worker", {"solve_worker": alive})
                yield ": keepalive\n\n"
                continue
            for _key, items in entries:
                for entry_id, fields in items:
                    cursor = entry_id
                    yield _sse(fields["event"], fields["data"], entry_id)
                    if fields["event"] == EventType.FINAL.value:
                        return
    finally:
        await client.aclose()


def _sse(event: str, data: dict[str, Any] | str, event_id: str | None = None) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, separators=(",", ":"))
    head = f"id: {event_id}\n" if event_id else ""
    return f"{head}event: {event}\ndata: {payload}\n\n"
