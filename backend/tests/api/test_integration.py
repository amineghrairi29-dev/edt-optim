"""End to end: API -> Redis -> real Celery worker (solo pool, in a thread) -> PostgreSQL.

Unlike the other API tests, the data is committed (the worker has its own sessions);
each test deletes its establishment at the end.
"""

from collections.abc import Iterator
from typing import Any

import pytest
import redis
from celery.contrib.testing.worker import start_worker
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app import config
from app.db import session as db_session
from app.main import create_app
from app.routers import solves
from solver.models import Instance
from solver.result import Assignment
from solver.verify import verify
from tests.api.conftest import make_user, sample, sign_in, sse_events

pytestmark = pytest.mark.redis


@pytest.fixture
def live(
    engine: Engine, redis_client: redis.Redis, redis_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """The real app and a real worker, both on the test database and test Redis."""
    monkeypatch.setenv("DATABASE_URL", str(engine.url.render_as_string(hide_password=False)))
    monkeypatch.setenv("REDIS_URL", redis_url)
    for cached in (config.get_settings, db_session.get_engine, solves._shared_redis):
        cached.cache_clear()

    from worker.celery_app import app as celery_app

    monkeypatch.setattr(celery_app.conf, "broker_url", redis_url)
    with (
        Session(engine) as session,
        start_worker(celery_app, pool="solo", perform_ping_check=False, loglevel="WARNING"),
        TestClient(create_app(), base_url="https://testserver") as client,
    ):
        user = make_user(session, "integration@edt.tn", superadmin=True)
        sign_in(client, session, user)
        try:
            yield client
        finally:
            session.delete(user)  # its sessions and memberships cascade
            session.commit()

    for cached in (config.get_settings, db_session.get_engine, solves._shared_redis):
        cached.cache_clear()


@pytest.fixture
def establishment(live: TestClient) -> Iterator[str]:
    eid: str = live.post("/establishments", json={"name": "integration"}).json()["id"]
    yield eid
    live.delete(f"/establishments/{eid}")


def _import(client: TestClient, eid: str, name: str) -> dict[str, Any]:
    data = sample(name)
    assert client.post(f"/establishments/{eid}/import", json=data).status_code == 200
    return data


def _assignments(client: TestClient, eid: str, run_id: str) -> list[Assignment]:
    rows = client.get(f"/establishments/{eid}/solves/{run_id}/assignments").json()
    return [Assignment.model_validate(r) for r in rows]


def test_solve_end_to_end(live: TestClient, establishment: str) -> None:
    data = _import(live, establishment, "mini.json")
    run_id = live.post(f"/establishments/{establishment}/solves", json={"time_limit_s": 10}).json()[
        "id"
    ]

    with live.stream("GET", f"/establishments/{establishment}/solves/{run_id}/events") as response:
        events = sse_events(response)

    names = [name for name, _, _ in events]
    assert names[0] == "state" and names[-1] == "final"
    assert "progress" in names
    assert events[-1][1]["job_status"] == "succeeded"
    run = live.get(f"/establishments/{establishment}/solves/{run_id}").json()
    assert (run["job_status"], run["status"], run["objective_value"]) == (
        "succeeded",
        "OPTIMAL",
        40,
    )
    assert run["score"]["total"] == 40
    assignments = _assignments(live, establishment, run_id)
    assert len(assignments) == 10
    assert verify(Instance.model_validate(data), assignments) == []


def test_cancel_end_to_end(live: TestClient, establishment: str) -> None:
    data = _import(live, establishment, "m.json")
    run_id = live.post(
        f"/establishments/{establishment}/solves", json={"time_limit_s": 120}
    ).json()["id"]
    url = f"/establishments/{establishment}/solves/{run_id}"

    received: list[str] = []
    with live.stream("GET", f"{url}/events") as response:
        event = ""
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
                received.append(event)
            if event == "progress" and "cancel" not in received:
                assert live.post(f"{url}/cancel").status_code == 202
                received.append("cancel")
            if event == "final" and line == "":
                break

    run = live.get(url).json()
    assert received[-1] == "final"
    assert (run["job_status"], run["reason"]) == ("cancelled", "cancelled")
    assert run["status"] == "FEASIBLE"
    assignments = _assignments(live, establishment, run_id)
    assert assignments
    assert verify(Instance.model_validate(data), assignments) == []
