"""Celery tasks: thin wrappers around ``worker.runner``."""

import uuid

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_engine
from app.events import RedisEvents, cancel_requested, redis_client
from worker.celery_app import app
from worker.runner import RunOptions, run_solve

SOLVE_TASK = "edt_optim.solve"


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
