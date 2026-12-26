"""Celery tasks: thin wrappers around ``worker.runner``."""

import uuid
from typing import Any

import redis
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_engine
from app.events import RedisEvents, cancel_requested, redis_client
from app.export.jobs import run_export
from app.nlp_jobs import run_nlp
from worker.celery_app import app
from worker.runner import RunOptions, run_solve

SOLVE_TASK = "edt_optim.solve"
EXPORT_TASK = "edt_optim.export"
NLP_TASK = "edt_optim.nlp"


@app.task(name=SOLVE_TASK)
def solve_task(run_id: str) -> str | None:
    settings = get_settings()
    rid = uuid.UUID(run_id)
    client = redis_client(settings.redis_url)
    try:
        status = run_solve(
            rid,
            lambda: Session(get_engine()),
            RedisEvents(client, rid),
            lambda: cancel_requested(client, rid),
            RunOptions(
                num_workers=settings.solver_num_workers,
                snapshot_interval_s=settings.snapshot_interval_s,
            ),
        )
    finally:
        client.close()
    return status.value if status else None


@app.task(name=EXPORT_TASK)
def export_task(export_id: str, payload: dict[str, Any]) -> str:
    """Print a PDF or a workbook (queue "export": the exporter container, with Pango)."""
    client = redis.Redis.from_url(get_settings().redis_url)  # bytes: the file is binary
    try:
        return run_export(client, uuid.UUID(export_id), payload).value
    finally:
        client.close()


@app.task(name=NLP_TASK)
def nlp_task(interpretation_id: str) -> str | None:
    """Read a sentence the rules left with a language model (queue "nlp")."""
    status = run_nlp(uuid.UUID(interpretation_id), lambda: Session(get_engine()), get_settings())
    return status.value if status else None
