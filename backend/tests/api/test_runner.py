"""The solve task, run directly on PostgreSQL (no Celery, events kept in memory)."""

import uuid
from contextlib import nullcontext
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as db
from app.events import EventType
from solver.models import Instance
from solver.result import Assignment
from solver.scenario import CHANGES, scenario_instance
from solver.verify import verify
from tests.api.conftest import imported, sample
from worker.runner import RunOptions, run_solve


class MemoryEvents:
    def __init__(self) -> None:
        self.events: list[tuple[EventType, dict[str, Any]]] = []

    def publish(self, event: EventType, data: dict[str, Any]) -> None:
        self.events.append((event, data))

    def of(self, event: EventType) -> list[dict[str, Any]]:
        return [data for e, data in self.events if e is event]


def _queued_run(
    session: Session,
    establishment_id: str,
    snapshot: dict[str, Any],
    *,
    time_limit_s: int = 10,
    mode: str = "auto",
) -> uuid.UUID:
    run = db.SolveRun(
        establishment_id=uuid.UUID(establishment_id),
        job_status=db.JobStatus.QUEUED,
        params={"time_limit_s": time_limit_s, "seed": 0, "num_workers": 8},
        requested_mode=mode,
        instance_snapshot=snapshot,
    )
    session.add(run)
    session.commit()
    return run.id


def _run(
    session: Session, run_id: uuid.UUID, cancel: Any = lambda: False
) -> tuple[db.JobStatus | None, MemoryEvents]:
    events = MemoryEvents()
    status = run_solve(
        run_id,
        lambda: nullcontext(session),
        events,
        cancel,
        RunOptions(num_workers=8, snapshot_interval_s=0.5),
    )
    session.expire_all()
    return status, events


def _assignments(session: Session, run_id: uuid.UUID) -> list[Assignment]:
    rows = session.scalars(select(db.Assignment).where(db.Assignment.solve_run_id == run_id))
    return [
        Assignment(
            lesson_id=r.lesson_id,
            session_index=r.session_index,
            day=r.day,
            start_period=r.start_period,
            room_id=r.room_id,
            week=r.week,
        )
        for r in rows
    ]


def test_run_succeeds_and_stores_a_verified_result(client: TestClient, session: Session) -> None:
    eid = imported(client)
    snapshot = sample("mini.json")
    run_id = _queued_run(session, eid, snapshot)

    status, events = _run(session, run_id)

    run = session.get_one(db.SolveRun, run_id)
    assert status is db.JobStatus.SUCCEEDED is run.job_status
    assert (run.status, run.objective_value, run.best_bound) == ("OPTIMAL", 40, 40)
    assert run.started_at is not None and run.finished_at is not None
    assert run.score is not None and run.score["total"] == 40
    assignments = _assignments(session, run_id)
    assert len(assignments) == 10
    assert verify(Instance.model_validate(snapshot), assignments) == []
    # Events: started, improving solutions, then the final one.
    assert events.events[0] == (EventType.STATUS, {"job_status": "running"})
    assert events.of(EventType.PROGRESS)
    assert events.events[-1][0] is EventType.FINAL
    assert events.events[-1][1]["job_status"] == "succeeded"
    first = events.of(EventType.PROGRESS)[0]
    assert len(first["assignments"]) == 10  # compact snapshot of the first solution
    assert first["assignments"][0][4] is None  # no room during the slot phase
    assert first["assignments"][0][5] is None  # every week: no fortnightly session


def test_fortnightly_sessions_are_stored_on_their_week(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    snapshot = sample("mini.json")
    snapshot["lessons"][0] |= {"sessions_per_week": 1, "fortnightly_sessions": 1}
    run_id = _queued_run(session, eid, snapshot)

    status, events = _run(session, run_id)

    assert status is db.JobStatus.SUCCEEDED
    assignments = _assignments(session, run_id)
    assert sorted(str(a.week) for a in assignments if a.lesson_id == "L1") == [
        "A",
        "None",
    ]  # symmetry: first Q on A
    assert verify(Instance.model_validate(snapshot), assignments) == []
    shown = [e["assignments"] for e in events.of(EventType.PROGRESS) if "assignments" in e]
    weeks = {a[5] for a in shown[-1] if a[0] == "L1"}
    assert weeks == {None, "A"}


def test_infeasible_snapshot_is_a_succeeded_job(client: TestClient, session: Session) -> None:
    eid = imported(client)
    snapshot = sample("mini.json")
    snapshot["lessons"][0]["sessions_per_week"] = 5  # T1 is off on Friday: 4 days only
    run_id = _queued_run(session, eid, snapshot)

    status, events = _run(session, run_id)

    run = session.get_one(db.SolveRun, run_id)
    assert status is db.JobStatus.SUCCEEDED
    assert run.status == "INFEASIBLE"
    assert _assignments(session, run_id) == []
    assert events.events[-1][1]["status"] == "INFEASIBLE"
    # Why, in counts: one session a day at most, and T1 has 4 days.
    assert run.diagnosis == {
        "proved": True,
        "causes": [
            {
                "code": "too_few_slots",
                "entity": "lesson",
                "id": snapshot["lessons"][0]["id"],
                "needed": 5,
                "available": 4,
                "changes": [],
                "together": False,
            }
        ],
    }
    read = client.get(f"/establishments/{eid}/solves/{run_id}").json()
    assert read["diagnosis"]["causes"][0]["code"] == "too_few_slots"


def test_a_scenario_without_timetable_names_the_change_that_blocks(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    base = sample("mini.json")
    changes: list[dict[str, Any]] = [
        {"type": "set_weight", "criterion": "group_gap", "value": 5},  # harmless
        {  # T1, already off on Friday, keeps Thursday only: L1 needs two days
            "type": "teacher_unavailable",
            "teacher_id": "T1",
            "slots": [{"day": "MON"}, {"day": "TUE"}, {"day": "WED"}],
        },
    ]
    term = db.Term(establishment_id=uuid.UUID(eid), label="S1")
    session.add(term)
    session.flush()
    scenario = db.Scenario(
        establishment_id=uuid.UUID(eid),
        term_id=term.id,
        name="Sans T1",
        base_version_number=1,
        base_snapshot=base,
        base_digest="0" * 64,
        changes=changes,
    )
    session.add(scenario)
    session.flush()
    snapshot = scenario_instance(base, CHANGES.validate_python(changes)).model_dump(mode="json")
    run_id = _queued_run(session, eid, snapshot)
    run = session.get_one(db.SolveRun, run_id)
    run.kind, run.scenario_id, run.scenario_changes = db.RunKind.SCENARIO, scenario.id, changes
    session.commit()

    status, _ = _run(session, run_id)

    run = session.get_one(db.SolveRun, run_id)
    assert (status, run.status) == (db.JobStatus.SUCCEEDED, "INFEASIBLE")
    assert run.diagnosis is not None
    first = run.diagnosis["causes"][0]
    assert (first["code"], first["changes"], first["together"]) == ("changes", [1], False)
    assert {c["code"] for c in run.diagnosis["causes"][1:]} == {"too_few_slots"}


def test_error_marks_the_run_failed(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id = _queued_run(session, eid, {"not": "an instance"})

    status, events = _run(session, run_id)

    run = session.get_one(db.SolveRun, run_id)
    assert status is db.JobStatus.FAILED is run.job_status
    assert run.error is not None and run.error.startswith("ValidationError")
    assert events.events[-1] == (
        EventType.FINAL,
        {
            "job_status": "failed",
            "status": None,
            "reason": None,
            "objective_value": None,
            "best_bound": None,
            "error": run.error,
        },
    )


def test_run_not_queued_is_left_untouched(client: TestClient, session: Session) -> None:
    """A redelivered task, or a run cancelled while waiting, does nothing."""
    eid = imported(client)
    run_id = _queued_run(session, eid, sample("mini.json"))
    session.get_one(db.SolveRun, run_id).job_status = db.JobStatus.CANCELLED
    session.commit()

    status, events = _run(session, run_id)

    assert status is None
    assert events.events == []
    assert session.get_one(db.SolveRun, run_id).started_at is None


def test_cancel_keeps_the_best_solution(client: TestClient, session: Session) -> None:
    eid = imported(client, "m.json")
    snapshot = sample("m.json")
    run_id = _queued_run(session, eid, snapshot, time_limit_s=60)
    events = MemoryEvents()

    def cancel() -> bool:  # cancel as soon as a first solution is known
        return bool(events.of(EventType.PROGRESS))

    status = run_solve(run_id, lambda: nullcontext(session), events, cancel)
    session.expire_all()

    run = session.get_one(db.SolveRun, run_id)
    assert status is db.JobStatus.CANCELLED is run.job_status
    assert (run.status, run.reason) == ("FEASIBLE", "cancelled")
    assignments = _assignments(session, run_id)
    assert assignments
    assert verify(Instance.model_validate(snapshot), assignments) == []
    assert run.started_at is not None and run.finished_at is not None
    assert (run.finished_at - run.started_at).total_seconds() < 30
    assert events.events[-1][1]["job_status"] == "cancelled"
