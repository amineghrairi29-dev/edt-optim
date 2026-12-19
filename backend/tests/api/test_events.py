"""SSE stream of a solve, on a real Redis (events written directly, no worker)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from app.events import EventType, RedisEvents, stream_key
from app.routers import solves
from app.worker_presence import SOLVE_QUEUE, announce, presence_cache
from solver.result import SolveStatus
from tests.api.conftest import assert_problem, imported, sse_events, stream_entries

pytestmark = pytest.mark.redis

PROGRESS_1 = {"mode": "two_phase", "objective_value": 70, "best_bound": 0, "solution_count": 1}
PROGRESS_2 = {"mode": "two_phase", "objective_value": 40, "best_bound": 40, "solution_count": 2}
FINAL = {
    "job_status": "succeeded",
    "status": "OPTIMAL",
    "reason": None,
    "objective_value": 40,
    "best_bound": 40,
    "error": None,
}


@pytest.fixture
def running(
    client: TestClient, session: Session, redis_client: redis.Redis
) -> tuple[str, uuid.UUID]:
    """A running solve (establishment id, run id)."""
    eid = imported(client)
    response = client.post(f"/establishments/{eid}/solves", json={})
    run = session.get_one(db.SolveRun, uuid.UUID(response.json()["id"]))
    run.job_status = db.JobStatus.RUNNING
    run.started_at = datetime.now(UTC)
    session.commit()
    return eid, run.id


@pytest.fixture
def on_state_sent(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """Actions run right after the state event is sent, before the first stream read."""
    actions: list[Any] = []

    async def hook() -> None:
        for action in actions:
            action()

    monkeypatch.setattr(solves, "_state_sent", hook)
    yield actions


def _follow(
    client: TestClient, eid: str, run_id: uuid.UUID, query: str = "", **headers: str
) -> list[Any]:
    url = f"/establishments/{eid}/solves/{run_id}/events{query}"
    with client.stream("GET", url, headers=headers) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        # Proxies must neither compress nor buffer the stream (see docs/decisions.md).
        assert "no-transform" in response.headers["cache-control"]
        assert response.headers["x-accel-buffering"] == "no"
        return sse_events(response)


def test_state_then_progress_then_final(
    client: TestClient,
    running: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    on_state_sent: list[Any],
) -> None:
    eid, run_id = running
    events = RedisEvents(redis_client, run_id)
    events.publish(EventType.STATUS, {"job_status": "running"})
    events.publish(EventType.PROGRESS, PROGRESS_1)  # before the client connects
    on_state_sent.append(lambda: events.publish(EventType.PROGRESS, PROGRESS_2))
    on_state_sent.append(lambda: events.publish(EventType.FINAL, FINAL))

    received = _follow(client, eid, run_id)

    assert [name for name, _, _ in received] == ["state", "progress", "final"]
    state = received[0][1]
    assert state["run"]["job_status"] == "running"
    assert state["progress"] == PROGRESS_1  # the last progress, for late clients
    assert received[1][1] == PROGRESS_2
    assert received[2][1] == FINAL
    assert received[0][2] is None and all(i for _, _, i in received[1:])


def test_event_published_between_state_and_first_read_is_not_lost(
    client: TestClient,
    running: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    on_state_sent: list[Any],
) -> None:
    """The stream position is read before the database: nothing falls in between."""
    eid, run_id = running
    events = RedisEvents(redis_client, run_id)
    events.publish(EventType.STATUS, {"job_status": "running"})
    # Published after the state was read from the database, before the first XREAD:
    # with the position taken after the state (or with "$"), it would be skipped.
    on_state_sent.append(lambda: events.publish(EventType.PROGRESS, PROGRESS_1))
    on_state_sent.append(lambda: events.publish(EventType.FINAL, FINAL))

    received = _follow(client, eid, run_id)

    assert [name for name, _, _ in received] == ["state", "progress", "final"]
    assert received[0][1]["progress"] is None
    assert received[1][1] == PROGRESS_1


def test_reconnection_resumes_after_last_event_id(
    client: TestClient, running: tuple[str, uuid.UUID], redis_client: redis.Redis
) -> None:
    eid, run_id = running
    events = RedisEvents(redis_client, run_id)
    published: list[tuple[EventType, dict[str, Any]]] = [
        (EventType.STATUS, {"job_status": "running"}),
        (EventType.PROGRESS, PROGRESS_1),
        (EventType.PROGRESS, PROGRESS_2),
        (EventType.FINAL, FINAL),
    ]
    for event, data in published:
        events.publish(event, data)
    ids = [entry_id for entry_id, _ in stream_entries(redis_client, stream_key(run_id))]

    received = _follow(client, eid, run_id, **{"Last-Event-ID": ids[1]})  # saw PROGRESS_1

    assert [(name, i) for name, _, i in received] == [
        ("state", None),
        ("progress", ids[2]),
        ("final", ids[3]),
    ]


def test_reconnection_with_the_query_parameter(
    client: TestClient, running: tuple[str, uuid.UUID], redis_client: redis.Redis
) -> None:
    """A new EventSource cannot set Last-Event-ID: the query parameter resumes the same way."""
    eid, run_id = running
    events = RedisEvents(redis_client, run_id)
    for event, data in ((EventType.PROGRESS, PROGRESS_1), (EventType.FINAL, FINAL)):
        events.publish(event, data)
    ids = [entry_id for entry_id, _ in stream_entries(redis_client, stream_key(run_id))]

    received = _follow(client, eid, run_id, f"?last_event_id={ids[0]}")

    assert [(name, i) for name, _, i in received] == [("state", None), ("final", ids[1])]


def test_malformed_last_event_id_query_is_refused(
    client: TestClient, running: tuple[str, uuid.UUID]
) -> None:
    eid, run_id = running

    response = client.get(f"/establishments/{eid}/solves/{run_id}/events?last_event_id=abc")

    assert response.status_code == 422


def test_finished_run_sends_state_and_final(
    client: TestClient, running: tuple[str, uuid.UUID], session: Session
) -> None:
    eid, run_id = running
    run = session.get_one(db.SolveRun, run_id)
    run.job_status, run.status, run.objective_value = (
        db.JobStatus.SUCCEEDED,
        SolveStatus.OPTIMAL,
        40,
    )
    session.commit()

    received = _follow(client, eid, run_id)

    assert [name for name, _, _ in received] == ["state", "final"]
    assert received[1][1]["job_status"] == "succeeded"


def test_final_from_database_when_the_worker_is_gone(
    client: TestClient,
    running: tuple[str, uuid.UUID],
    session: Session,
    on_state_sent: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No final event in the stream: the keepalive check reads the stored run."""
    eid, run_id = running
    monkeypatch.setattr(solves, "KEEPALIVE_S", 0.2)

    def fail_run() -> None:
        run = session.get_one(db.SolveRun, run_id)
        run.job_status, run.error = db.JobStatus.FAILED, "worker lost or stuck"
        session.commit()

    on_state_sent.append(fail_run)

    received = _follow(client, eid, run_id)

    assert [name for name, _, _ in received] == ["state", "final"]
    assert received[1][1]["job_status"] == "failed"


def test_the_stream_client_waits_longer_than_the_block() -> None:
    """redis-py's default read timeout (5 s) is shorter than the 15 s XREAD block."""
    client = solves.stream_client("redis://127.0.0.1:6379/15")

    timeout = client.connection_pool.connection_kwargs["socket_timeout"]

    assert timeout > solves.KEEPALIVE_S


def test_a_quiet_stream_survives_a_keepalive_longer_than_the_default_read_timeout(
    client: TestClient,
    running: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No event for one whole keepalive (6 s, more than redis-py's 5 s default): the stream
    sends a keepalive comment, then still delivers the next event."""
    eid, run_id = running
    monkeypatch.setattr(solves, "KEEPALIVE_S", 6.0)
    url = f"/establishments/{eid}/solves/{run_id}/events"

    with client.stream("GET", url) as response:
        assert response.status_code == 200
        lines = response.iter_lines()
        for line in lines:
            if line == ": keepalive":
                break
        RedisEvents(redis_client, run_id).publish(EventType.FINAL, FINAL)
        rest = list(lines)

    assert "event: final" in rest


@pytest.fixture
def queued(client: TestClient) -> tuple[str, uuid.UUID]:
    """A solve waiting in the queue (establishment id, run id)."""
    eid = imported(client)
    response = client.post(f"/establishments/{eid}/solves", json={})
    return eid, uuid.UUID(response.json()["id"])


def _state(received: list[Any]) -> dict[str, Any]:
    name, data, _ = received[0]
    assert name == "state"
    state: dict[str, Any] = data
    return state


def test_the_state_says_no_solve_worker_is_running(
    client: TestClient,
    queued: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    on_state_sent: list[Any],
) -> None:
    eid, run_id = queued
    on_state_sent.append(lambda: RedisEvents(redis_client, run_id).publish(EventType.FINAL, FINAL))

    received = _follow(client, eid, run_id)

    assert _state(received)["solve_worker"] is False


def test_the_state_says_a_solve_worker_is_running(
    client: TestClient,
    queued: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    on_state_sent: list[Any],
) -> None:
    eid, run_id = queued
    announce(redis_client, [SOLVE_QUEUE], "solver", ttl_s=30)
    on_state_sent.append(lambda: RedisEvents(redis_client, run_id).publish(EventType.FINAL, FINAL))

    received = _follow(client, eid, run_id)

    assert _state(received)["solve_worker"] is True


def test_a_worker_event_when_a_solve_worker_starts_while_the_run_waits(
    client: TestClient,
    queued: tuple[str, uuid.UUID],
    redis_client: redis.Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    eid, run_id = queued
    monkeypatch.setattr(solves, "KEEPALIVE_S", 0.2)
    monkeypatch.setattr(presence_cache, "ttl_s", 0)
    url = f"/establishments/{eid}/solves/{run_id}/events"

    with client.stream("GET", url) as response:
        lines = response.iter_lines()
        for line in lines:
            if line == ": keepalive":  # a quiet period without a worker: no worker event
                break
        announce(redis_client, [SOLVE_QUEUE], "solver", ttl_s=30)
        seen: list[str] = []
        for line in lines:
            seen.append(line)
            if line.startswith("data: ") and "solve_worker" in line:
                break
        RedisEvents(redis_client, run_id).publish(EventType.FINAL, FINAL)
        seen.extend(lines)

    assert "event: worker" in seen
    assert 'data: {"solve_worker":true}' in seen
    assert seen.count("event: worker") == 1  # only when it changes


def test_unknown_run_is_not_found(client: TestClient, running: tuple[str, uuid.UUID]) -> None:
    eid, _ = running

    response = client.get(f"/establishments/{eid}/solves/{uuid.uuid4()}/events")

    assert_problem(response, 404, "not-found")
