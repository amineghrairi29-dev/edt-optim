"""GET /health: database, Redis and both workers, without a session."""

from collections.abc import Iterator

import pytest
import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.routers import solves
from app.worker_presence import EXPORT_QUEUE, SOLVE_QUEUE, announce
from tests.api.conftest import NewClient

pytestmark = pytest.mark.redis

NOBODY_LISTENS = "127.0.0.1:1"  # connection refused at once


@pytest.fixture
def anonymous(new_client: NewClient) -> TestClient:
    return new_client()


def test_everything_up(anonymous: TestClient, redis_client: redis.Redis) -> None:
    announce(redis_client, [SOLVE_QUEUE], "solver", ttl_s=30)
    announce(redis_client, [EXPORT_QUEUE], "exporter", ttl_s=30)

    response = anonymous.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok", "solve_worker": "ok", "export_worker": "ok"},
    }


def test_no_solve_worker_is_degraded_not_down(
    anonymous: TestClient, redis_client: redis.Redis
) -> None:
    """The API still answers: runs wait in the queue. 200, so the API is not restarted."""
    announce(redis_client, [EXPORT_QUEUE], "exporter", ttl_s=30)

    response = anonymous.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["solve_worker"] == "down"
    assert response.json()["checks"]["export_worker"] == "ok"


def test_redis_down(app: FastAPI, anonymous: TestClient) -> None:
    app.dependency_overrides[solves.get_redis] = lambda: redis.Redis.from_url(
        f"redis://{NOBODY_LISTENS}/0", socket_connect_timeout=1
    )

    response = anonymous.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "down",
        "checks": {
            "database": "ok",
            "redis": "down",
            "solve_worker": "unknown",
            "export_worker": "unknown",
        },
    }


@pytest.fixture
def unreachable_database() -> Iterator[Session]:
    engine = create_engine(
        f"postgresql+psycopg://edt:edt@{NOBODY_LISTENS}/edt", connect_args={"connect_timeout": 1}
    )
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_database_down(app: FastAPI, anonymous: TestClient, unreachable_database: Session) -> None:
    app.dependency_overrides[get_session] = lambda: unreachable_database

    response = anonymous.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "down"
    assert response.json()["checks"]["database"] == "down"
    assert response.json()["checks"]["redis"] == "ok"
