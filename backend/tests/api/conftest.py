"""API tests on a real PostgreSQL database (DATABASE_URL_TEST).

The schema is rebuilt once per session with the Alembic migrations (downgrade to base,
then upgrade to head). Each test runs inside a transaction rolled back at the end; the
routes' commits only release savepoints.

Without a reachable database these tests are skipped, unless REQUIRE_DB is set (CI),
in which case they fail. Tests marked ``redis`` need a Redis server (REDIS_URL_TEST, a
database emptied before each test), with REQUIRE_REDIS playing the same role.
"""

import json
import os
import uuid
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any, cast

import pytest
import redis
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from alembic import command
from app.config import get_settings
from app.db.session import get_session
from app.main import create_app
from app.routers import exports, solves
from tests.conftest import SAMPLES_DIR

BACKEND = Path(__file__).resolve().parents[2]


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    for item in items:
        if here in Path(item.fspath).parents:
            item.add_marker(pytest.mark.db)


def alembic_config() -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = get_settings().database_url_test
    engine = create_engine(url)
    try:
        with engine.connect():
            pass
    except OperationalError:
        if os.environ.get("REQUIRE_DB"):
            raise
        shown = make_url(url).render_as_string(hide_password=True)
        pytest.skip(f"PostgreSQL not reachable at {shown} (run: docker compose up -d --wait)")
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def dispatched() -> list[tuple[uuid.UUID, int]]:
    """Runs sent to the worker by the API (no Celery in these tests)."""
    return []


@pytest.fixture(scope="session")
def redis_url() -> str:
    return get_settings().redis_url_test


@pytest.fixture
def redis_client(redis_url: str) -> Iterator[redis.Redis]:
    client = redis.Redis.from_url(redis_url, decode_responses=True)
    try:
        client.ping()
    except redis.ConnectionError:
        client.close()
        if os.environ.get("REQUIRE_REDIS"):
            raise
        pytest.skip(f"Redis not reachable at {redis_url} (run: docker compose up -d --wait)")
    client.flushdb()
    yield client
    client.close()


@pytest.fixture
def exports_sent() -> list[tuple[uuid.UUID, dict[str, Any]]]:
    """Exports sent to the export worker by the API (no Celery in these tests)."""
    return []


@pytest.fixture
def client(
    session: Session,
    dispatched: list[tuple[uuid.UUID, int]],
    exports_sent: list[tuple[uuid.UUID, dict[str, Any]]],
    redis_url: str,
) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[solves.get_session_factory] = lambda: lambda: nullcontext(session)
    app.dependency_overrides[solves.get_dispatcher] = lambda: (
        lambda run_id, limit: dispatched.append((run_id, limit))
    )
    app.dependency_overrides[solves.get_redis] = lambda: redis.Redis.from_url(
        redis_url, decode_responses=True
    )
    app.dependency_overrides[solves.get_redis_url] = lambda: redis_url
    app.dependency_overrides[exports.get_export_redis] = lambda: redis.Redis.from_url(redis_url)
    app.dependency_overrides[exports.get_export_dispatcher] = lambda: (
        lambda export_id, payload: exports_sent.append((export_id, payload))
    )
    with TestClient(app) as test_client:
        yield test_client


def sample(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SAMPLES_DIR / name).read_text(encoding="utf-8"))
    return data


def new_establishment(client: TestClient, name: str = "Centre") -> str:
    response = client.post("/establishments", json={"name": name})
    assert response.status_code == 201, response.text
    establishment_id: str = response.json()["id"]
    return establishment_id


def imported(client: TestClient, sample_name: str = "mini.json") -> str:
    """A new establishment holding a sample instance; returns its id."""
    eid = new_establishment(client)
    response = client.post(f"/establishments/{eid}/import", json=sample(sample_name))
    assert response.status_code == 200, response.text
    return eid


def assert_problem(response: Any, status: int, slug: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = response.json()
    assert body["type"] == f"/problems/{slug}"
    assert body["status"] == status
    return body


def sse_events(response: Any) -> list[tuple[str, Any, str | None]]:
    """Parse a whole SSE response into (event, data, id); comments are ignored."""
    events: list[tuple[str, Any, str | None]] = []
    event, data, event_id = "message", "", None
    for line in response.iter_lines():
        if line == "":
            if data:
                events.append((event, json.loads(data), event_id))
            event, data, event_id = "message", "", None
        elif line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data += line[6:]
        elif line.startswith("id: "):
            event_id = line[4:]
    return events


def stream_entries(client: redis.Redis, key: str) -> list[tuple[str, dict[str, str]]]:
    """Entries of a Redis stream (decode_responses=True), typed."""
    return cast(list[tuple[str, dict[str, str]]], client.xrange(key))
