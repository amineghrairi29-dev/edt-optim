"""The work of one solve run, independent of Celery (tested directly on PostgreSQL)."""

import logging
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, insert, update
from sqlalchemy.orm import Session

from app.db import models as db
from app.events import EventSink, EventType, progress_data
from app.solves import final_data
from solver.cpsat import solve
from solver.models import Instance
from solver.result import Progress, SolveMode, SolveReason, SolveResult
from solver.scenario import CHANGES, Change
from solver.verify import verify
from worker.diagnose import diagnosis_data

log = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]
CANCEL_POLL_S = 0.3


@dataclass(frozen=True)
class RunOptions:
    num_workers: int = 8
    snapshot_interval_s: float | None = 0.5


def run_solve(
    run_id: uuid.UUID,
    sessions: SessionFactory,
    events: EventSink,
    cancel_requested: Callable[[], bool],
    options: RunOptions = RunOptions(),
) -> db.JobStatus | None:
    """Solve a queued run, store its result and publish its events.

    Returns the final job status, or None when the run was not queued (cancelled while
    waiting, or a redelivered task): it is then left untouched.
    """
    with sessions() as session:
        claimed = session.execute(
            update(db.SolveRun)
            .where(db.SolveRun.id == run_id, db.SolveRun.job_status == db.JobStatus.QUEUED)
            .values(job_status=db.JobStatus.RUNNING, started_at=func.now())
            .returning(
                db.SolveRun.instance_snapshot,
                db.SolveRun.params,
                db.SolveRun.requested_mode,
                db.SolveRun.scenario_id,
                db.SolveRun.scenario_changes,
            )
        ).first()
        session.commit()
        scenario = _scenario(session, claimed) if claimed is not None else None
    if claimed is None:
        log.info("run %s is not queued any more: skipped", run_id)
        return None
    snapshot, params, requested_mode = claimed[:3]
    events.publish(EventType.STATUS, {"job_status": db.JobStatus.RUNNING.value})

    stop = threading.Event()
    done = threading.Event()
    watcher = threading.Thread(
        target=_watch_cancel, args=(cancel_requested, stop, done), daemon=True
    )
    watcher.start()
    try:
        instance = Instance.model_validate(snapshot)
        result = solve(
            instance,
            time_limit_s=float(params["time_limit_s"]),
            seed=int(params["seed"]),
            num_workers=options.num_workers,
            on_solution=lambda p: _publish_progress(events, p),
            mode=SolveMode(requested_mode),
            stop=stop,
            solution_interval_s=options.snapshot_interval_s,
        )
        violations = verify(instance, result.assignments) if result.status.has_solution else []
        if violations:
            # Never store a timetable with a conflict (independent verifier, rule 6).
            raise RuntimeError(
                f"verification failed: {len(violations)} violation(s), "
                f"first: {violations[0].message}"
            )
        diagnosis = None
        if not result.status.has_solution and result.reason is not SolveReason.CANCELLED:
            diagnosis = diagnosis_data(instance, result.status, scenario)
        _store_result(sessions, run_id, result, diagnosis)
    except Exception as exc:
        log.exception("run %s failed", run_id)
        _store_failure(sessions, run_id, f"{type(exc).__name__}: {exc}")
    finally:
        done.set()
        watcher.join()

    with sessions() as session:
        run = session.get_one(db.SolveRun, run_id)
        events.publish(EventType.FINAL, final_data(run))
        return run.job_status


def _scenario(session: Session, claimed: Any) -> tuple[Mapping[str, Any], Sequence[Change]] | None:
    """A scenario run's base and changes (as at launch), for its diagnosis."""
    scenario_id, changes = claimed[3], claimed[4]
    if scenario_id is None or changes is None:
        return None
    scenario = session.get(db.Scenario, scenario_id)
    if scenario is None:
        return None
    return scenario.base_snapshot, CHANGES.validate_python(changes)


def _watch_cancel(
    cancel_requested: Callable[[], bool], stop: threading.Event, done: threading.Event
) -> None:
    while not done.wait(CANCEL_POLL_S):
        try:
            if cancel_requested():
                stop.set()
                return
        except Exception:  # a Redis hiccup must not kill the solve
            log.warning("cannot read the cancellation flag", exc_info=True)


def _publish_progress(events: EventSink, progress: Progress) -> None:
    try:
        events.publish(EventType.PROGRESS, progress_data(progress))
    except Exception:  # losing a progress event must not stop the search
        log.warning("cannot publish progress", exc_info=True)


def _store_result(
    sessions: SessionFactory,
    run_id: uuid.UUID,
    result: SolveResult,
    diagnosis: dict[str, Any] | None = None,
) -> None:
    cancelled = result.reason is SolveReason.CANCELLED
    values: dict[str, Any] = {
        "job_status": db.JobStatus.CANCELLED if cancelled else db.JobStatus.SUCCEEDED,
        "mode": result.mode,
        "fallback_used": result.fallback_used,
        "status": result.status,
        "reason": result.reason,
        "stats": result.stats.model_dump(mode="json"),
        "objective_value": result.objective_value,
        "best_bound": result.best_bound,
        "score": result.score.model_dump(mode="json") if result.score else None,
        "diagnosis": diagnosis,
        "finished_at": func.now(),
    }
    with sessions() as session:
        # Only a run still "running": if the reaper marked it failed meanwhile, keep that.
        updated = session.execute(
            update(db.SolveRun)
            .where(db.SolveRun.id == run_id, db.SolveRun.job_status == db.JobStatus.RUNNING)
            .values(**values)
            .returning(db.SolveRun.id)
        ).first()
        if updated is not None and result.assignments:
            session.execute(
                insert(db.Assignment),
                [
                    {
                        "solve_run_id": run_id,
                        "lesson_id": a.lesson_id,
                        "session_index": a.session_index,
                        "day": a.day,
                        "start_period": a.start_period,
                        "room_id": a.room_id,
                        "week": a.week,
                    }
                    for a in result.assignments
                ],
            )
        session.commit()


def _store_failure(sessions: SessionFactory, run_id: uuid.UUID, error: str) -> None:
    with sessions() as session:
        session.execute(
            update(db.SolveRun)
            .where(db.SolveRun.id == run_id, db.SolveRun.job_status == db.JobStatus.RUNNING)
            .values(job_status=db.JobStatus.FAILED, error=error[:2000], finished_at=func.now())
        )
        session.commit()
