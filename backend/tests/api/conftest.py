"""API tests on a real PostgreSQL database (DATABASE_URL_TEST).

The schema is rebuilt once per session: wiped, then the Alembic migrations up, down to base
and up to head again. Each test runs inside a transaction rolled back at the end; the
routes' commits only release savepoints.

Without a reachable database these tests are skipped, unless REQUIRE_DB is set (CI),
in which case they fail. Tests marked ``redis`` need a Redis server (REDIS_URL_TEST, a
database emptied before each test), with REQUIRE_REDIS playing the same role.
"""

import json
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any, cast

import pytest
import redis
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from alembic import command
from app.auth.passwords import hash_password
from app.auth.sessions import CSRF_HEADER, cookie_names, open_session
from app.config import get_settings
from app.db import models as db
from app.db.session import get_session
from app.main import create_app
from app.routers import auth, exports, nlp, public, solves
from app.worker_presence import presence_cache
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
        # Wiped first: the end-to-end tests share this database and may leave data that a
        # downgrade refuses to lose (sections holding several groups, subgroups...).
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        config.attributes["connection"] = connection
        # The whole chain both ways, on an empty database: every downgrade still runs.
        command.upgrade(config, "head")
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
def nlp_sent() -> list[uuid.UUID]:
    """Sentences sent to a language model's worker by the API (no Celery in these tests)."""
    return []


@pytest.fixture
def app(
    session: Session,
    dispatched: list[tuple[uuid.UUID, int]],
    exports_sent: list[tuple[uuid.UUID, dict[str, Any]]],
    nlp_sent: list[uuid.UUID],
    redis_url: str,
) -> FastAPI:
    presence_cache.clear()  # worker heartbeats seen by an earlier test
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
    app.dependency_overrides[nlp.get_nlp_dispatcher] = lambda: nlp_sent.append
    app.dependency_overrides[auth.get_auth_redis] = lambda: redis.Redis.from_url(
        redis_url, decode_responses=True
    )
    app.dependency_overrides[public.get_public_redis] = lambda: redis.Redis.from_url(
        redis_url, decode_responses=True
    )
    return app


PASSWORD = "correct horse battery"
NewClient = Callable[[], TestClient]


@pytest.fixture
def new_client(app: FastAPI) -> Iterator[NewClient]:
    """Anonymous clients of the same app, each with its own cookies. HTTPS: the session
    cookies are Secure, and a cookie jar never sends those over plain HTTP."""
    opened: list[TestClient] = []

    def make() -> TestClient:
        test_client = TestClient(app, base_url="https://testserver")
        test_client.__enter__()
        opened.append(test_client)
        return test_client

    yield make
    for test_client in opened:
        test_client.__exit__(None, None, None)


def make_user(session: Session, email: str, name: str = "", *, superadmin: bool = False) -> db.User:
    user = db.User(
        email=email,
        name=name or email.split("@")[0],
        password_hash=hash_password(PASSWORD),
        is_superadmin=superadmin,
    )
    session.add(user)
    session.commit()
    return user


def sign_in(test_client: TestClient, session: Session, user: db.User) -> TestClient:
    """Open a session for ``user`` (as a login would, without Redis) on this client; its
    state-changing requests then carry the CSRF header."""
    token, csrf = open_session(session, user, "pytest")
    session.commit()
    names = cookie_names()
    test_client.cookies.set(names.session, token)
    test_client.cookies.set(names.csrf, csrf)
    test_client.headers[CSRF_HEADER] = csrf
    return test_client


def add_member(session: Session, user: db.User, establishment_id: str, role: str) -> None:
    session.add(
        db.Membership(
            user_id=user.id, establishment_id=uuid.UUID(establishment_id), role=db.Role(role)
        )
    )
    session.commit()


@pytest.fixture
def superadmin(session: Session) -> db.User:
    return make_user(session, "owner@edt.tn", "Owner", superadmin=True)


@pytest.fixture
def client(new_client: NewClient, session: Session, superadmin: db.User) -> TestClient:
    """Signed in as a superadmin: the establishments it creates are its own (admin)."""
    return sign_in(new_client(), session, superadmin)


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
