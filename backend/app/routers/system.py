"""Health of the service and of what it relies on, for supervision."""

from typing import Literal

import redis
from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.routers.deps import SessionDep
from app.routers.solves import RedisDep
from app.worker_presence import EXPORT_QUEUE, SOLVE_QUEUE, presence_cache

router = APIRouter(tags=["system"])

Check = Literal["ok", "down", "unknown"]


class HealthChecks(BaseModel):
    database: Check
    redis: Check
    solve_worker: Check
    export_worker: Check


class Health(BaseModel):
    status: Literal["ok", "degraded", "down"]
    checks: HealthChecks


@router.get(
    "/health",
    summary="Health of the API, its database, Redis and the workers",
    description=(
        "`ok`: everything answers. `degraded` (200): the API works but a worker is missing, "
        "so solves or exports wait. `down` (503): the database or Redis does not answer. "
        "Workers are seen through their heartbeats in Redis (up to 30 s late, cached 5 s)."
    ),
    responses={503: {"model": Health, "description": "Database or Redis unreachable"}},
)
def health(session: SessionDep, client: RedisDep, response: Response) -> Health:
    try:
        session.execute(text("SELECT 1"))
        database: Check = "ok"
    except SQLAlchemyError:
        session.rollback()
        database = "down"
    workers: dict[str, Check] = {SOLVE_QUEUE: "unknown", EXPORT_QUEUE: "unknown"}
    try:
        client.ping()
        redis_check: Check = "ok"
        for queue in workers:
            workers[queue] = "ok" if presence_cache.has_consumer(client, queue) else "down"
    except redis.RedisError:
        redis_check = "down"
    checks = HealthChecks(
        database=database,
        redis=redis_check,
        solve_worker=workers[SOLVE_QUEUE],
        export_worker=workers[EXPORT_QUEUE],
    )
    if "down" in (database, redis_check):
        response.status_code = 503
        return Health(status="down", checks=checks)
    degraded = "down" in (checks.solve_worker, checks.export_worker)
    return Health(status="degraded" if degraded else "ok", checks=checks)
