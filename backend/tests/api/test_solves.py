"""Solve endpoints (no Celery: the dispatcher is recorded)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db
from app.events import EventType, cancel_key, stream_key
from app.routers import solves
from solver.models import Instance
from solver.result import SolveStatus
from tests.api.conftest import (
    assert_problem,
    imported,
    new_establishment,
    sample,
    stream_entries,
)


def _start(client: TestClient, eid: str, **body: object) -> dict[str, object]:
    response = client.post(f"/establishments/{eid}/solves", json=body)
    assert response.status_code == 202, response.text
    data: dict[str, object] = response.json()
    assert response.headers["location"] == f"/establishments/{eid}/solves/{data['id']}"
    return data


def test_start_creates_a_queued_run_and_dispatches_it(
    client: TestClient, session: Session, dispatched: list[tuple[uuid.UUID, int]]
) -> None:
    eid = imported(client)

    run = _start(client, eid, time_limit_s=30, seed=3, mode="direct")

    assert run["job_status"] == "queued"
    assert run["requested_mode"] == "direct"
    assert run["params"] == {"time_limit_s": 30, "seed": 3, "num_workers": 8}
    assert dispatched == [(uuid.UUID(str(run["id"])), 30)]
    stored = session.get_one(db.SolveRun, uuid.UUID(str(run["id"])))
    assert Instance.model_validate(stored.instance_snapshot) == Instance.model_validate(
        sample("mini.json")
    )


def test_start_refuses_an_invalid_instance(client: TestClient) -> None:
    eid = new_establishment(client)

    body = assert_problem(
        client.post(f"/establishments/{eid}/solves", json={}), 422, "invalid-data"
    )

    assert {e["entity"] for e in body["errors"]} == {"grid", "room"}
    assert client.get(f"/establishments/{eid}/solves").json() == []


@pytest.mark.parametrize("body", [{"time_limit_s": 0}, {"time_limit_s": 601}, {"mode": "fast"}])
def test_start_validates_parameters(client: TestClient, body: dict[str, object]) -> None:
    eid = imported(client)

    assert_problem(client.post(f"/establishments/{eid}/solves", json=body), 422, "invalid-data")


def test_one_active_run_per_establishment(client: TestClient) -> None:
    eid = imported(client)
    run = _start(client, eid)

    body = assert_problem(client.post(f"/establishments/{eid}/solves", json={}), 409, "conflict")

    assert body["errors"][0]["code"] == "solve_in_progress"
    assert body["errors"][0]["id"] == run["id"]
    _start(client, imported(client))  # another establishment is free


def test_database_enforces_one_active_run(client: TestClient, session: Session) -> None:
    eid = uuid.UUID(imported(client))
    for _ in range(2):
        session.add(
            db.SolveRun(
                establishment_id=eid,
                job_status=db.JobStatus.RUNNING,
                params={"time_limit_s": 10, "seed": 0, "num_workers": 8},
                requested_mode="auto",
                instance_snapshot={},
            )
        )

    with pytest.raises(IntegrityError, match="uq_solve_run_one_active"):
        session.flush()


def test_unreachable_queue_fails_the_run(client: TestClient) -> None:
    def broken(_: uuid.UUID, __: int) -> None:
        raise ConnectionError("no broker")

    client.app.dependency_overrides[solves.get_dispatcher] = lambda: broken  # type: ignore[attr-defined]
    eid = imported(client)

    assert_problem(client.post(f"/establishments/{eid}/solves", json={}), 503, "queue-unavailable")

    runs = client.get(f"/establishments/{eid}/solves").json()
    assert [r["job_status"] for r in runs] == ["failed"]


def test_list_get_and_assignments(client: TestClient, session: Session) -> None:
    eid = imported(client)
    first = _start(client, eid)
    run = session.get_one(db.SolveRun, uuid.UUID(str(first["id"])))
    run.job_status = db.JobStatus.SUCCEEDED
    run.status, run.objective_value, run.best_bound = SolveStatus.OPTIMAL, 40, 40
    # now() is constant inside the test transaction: date the first run earlier.
    run.created_at = datetime.now(UTC) - timedelta(minutes=1)
    session.add(
        db.Assignment(
            solve_run_id=run.id,
            lesson_id="L1",
            session_index=0,
            day="MON",
            start_period=0,
            room_id="R1",
        )
    )
    session.commit()
    second = _start(client, eid)

    listed = client.get(f"/establishments/{eid}/solves").json()
    detail = client.get(f"/establishments/{eid}/solves/{first['id']}").json()
    assignments = client.get(f"/establishments/{eid}/solves/{first['id']}/assignments").json()

    assert [r["id"] for r in listed] == [second["id"], first["id"]]
    assert (detail["status"], detail["objective_value"], detail["gap_pct"]) == ("OPTIMAL", 40, 0.0)
    assert assignments == [
        {
            "lesson_id": "L1",
            "session_index": 0,
            "day": "MON",
            "start_period": 0,
            "room_id": "R1",
            "week": None,
        }
    ]


def test_run_of_another_establishment_is_not_found(client: TestClient) -> None:
    a, b = imported(client), imported(client)
    run = _start(client, a)

    assert_problem(client.get(f"/establishments/{b}/solves/{run['id']}"), 404, "not-found")
    assert_problem(client.get(f"/establishments/{b}/solves/{run['id']}/instance"), 404, "not-found")


def test_instance_is_the_snapshot_taken_at_start(client: TestClient) -> None:
    """Data changed after the start does not change the solve's instance."""
    eid = imported(client)
    run = _start(client, eid)
    assert client.delete(f"/establishments/{eid}/lessons/L6").status_code == 204

    response = client.get(f"/establishments/{eid}/solves/{run['id']}/instance")

    assert response.status_code == 200
    instance = Instance.model_validate(response.json())
    assert instance == Instance.model_validate(sample("mini.json"))
    assert "L6" in {lesson.id for lesson in instance.lessons}


def _database_now(session: Session) -> datetime:
    """The time the reaper compares with: the database's ``now()``, which stands still for
    the whole test (one outer transaction), not this process's clock."""
    return session.scalars(select(func.now())).one()


def test_stuck_running_run_is_reaped(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run = session.get_one(db.SolveRun, uuid.UUID(str(_start(client, eid, time_limit_s=10)["id"])))
    run.job_status = db.JobStatus.RUNNING
    run.started_at = _database_now(session) - timedelta(seconds=10 + 121)  # limit + margin passed
    session.commit()

    detail = client.get(f"/establishments/{eid}/solves/{run.id}").json()

    assert detail["job_status"] == "failed"
    assert detail["error"].startswith("worker lost or stuck")
    _start(client, eid)  # the establishment is free again


def test_running_run_within_its_limit_is_kept(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run = session.get_one(db.SolveRun, uuid.UUID(str(_start(client, eid, time_limit_s=10)["id"])))
    run.job_status = db.JobStatus.RUNNING
    run.started_at = _database_now(session) - timedelta(seconds=60)
    session.commit()

    assert client.get(f"/establishments/{eid}/solves/{run.id}").json()["job_status"] == "running"


@pytest.mark.redis
def test_cancel_queued_run(client: TestClient, redis_client: redis.Redis) -> None:
    eid = imported(client)
    run = _start(client, eid)

    response = client.post(f"/establishments/{eid}/solves/{run['id']}/cancel")

    assert response.status_code == 202
    assert response.json()["job_status"] == "cancelled"
    entries = stream_entries(redis_client, stream_key(uuid.UUID(str(run["id"]))))
    assert [fields["event"] for _, fields in entries] == [EventType.FINAL.value]
    _start(client, eid)


@pytest.mark.redis
def test_cancel_running_run_sets_the_flag(
    client: TestClient, session: Session, redis_client: redis.Redis
) -> None:
    eid = imported(client)
    run = session.get_one(db.SolveRun, uuid.UUID(str(_start(client, eid)["id"])))
    run.job_status = db.JobStatus.RUNNING
    run.started_at = datetime.now(UTC)
    session.commit()

    response = client.post(f"/establishments/{eid}/solves/{run.id}/cancel")

    assert response.status_code == 202
    assert response.json()["job_status"] == "running"  # the worker stops it
    assert redis_client.exists(cancel_key(run.id))


def test_cancel_finished_run_is_a_conflict(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run = session.get_one(db.SolveRun, uuid.UUID(str(_start(client, eid)["id"])))
    run.job_status = db.JobStatus.SUCCEEDED
    session.commit()

    body = assert_problem(
        client.post(f"/establishments/{eid}/solves/{run.id}/cancel"), 409, "conflict"
    )

    assert body["errors"][0]["code"] == "solve_finished"


def test_root_redirects_to_the_docs(client: TestClient) -> None:
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/docs"


def test_a_run_records_who_started_it(
    client: TestClient, session: Session, superadmin: db.User
) -> None:
    eid = imported(client)

    started = client.post(f"/establishments/{eid}/solves", json={"time_limit_s": 5}).json()

    run = session.get(db.SolveRun, uuid.UUID(started["id"]))
    assert run is not None and run.created_by == superadmin.id
    assert started["started_by"] == "Owner"
    assert client.get(f"/establishments/{eid}/solves").json()[0]["started_by"] == "Owner"
    # The account deleted, the run stays, its author unknown.
    session.delete(superadmin)
    session.commit()
    session.refresh(run)
    assert run.created_by is None
