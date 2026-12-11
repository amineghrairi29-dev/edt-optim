"""Solve runs: shared by the API and the worker."""

import uuid
from typing import Any

from sqlalchemy import Float, cast, func, update
from sqlalchemy.orm import Session

from app.db import models as db

STALE_ERROR = "worker lost or stuck: still running after its time limit and margin"
TERMINAL = (db.JobStatus.SUCCEEDED, db.JobStatus.FAILED, db.JobStatus.CANCELLED)


def reap_stale_runs(session: Session, establishment_id: uuid.UUID, margin_s: int) -> int:
    """Mark failed the runs still "running" after ``time_limit_s`` + ``margin_s``.

    Protects against a lost worker (crash, solo pool without a hard time limit). Called
    lazily by the API; returns the number of runs marked.
    """
    time_limit = cast(db.SolveRun.params["time_limit_s"].astext, Float)
    deadline = db.SolveRun.started_at + func.make_interval(0, 0, 0, 0, 0, 0, time_limit + margin_s)
    result = session.execute(
        update(db.SolveRun)
        .where(
            db.SolveRun.establishment_id == establishment_id,
            db.SolveRun.job_status == db.JobStatus.RUNNING,
            deadline < func.now(),
        )
        .values(job_status=db.JobStatus.FAILED, error=STALE_ERROR, finished_at=func.now())
        .execution_options(synchronize_session=False)
    )
    return int(getattr(result, "rowcount", 0) or 0)


def final_data(run: db.SolveRun) -> dict[str, Any]:
    """Payload of the ``final`` event, from the stored run."""
    return {
        "job_status": run.job_status.value,
        "status": run.status.value if run.status else None,
        "reason": run.reason.value if run.reason else None,
        "objective_value": run.objective_value,
        "best_bound": run.best_bound,
        "error": run.error,
    }
