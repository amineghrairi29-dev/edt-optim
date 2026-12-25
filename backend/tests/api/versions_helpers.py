"""A finished solve of mini.json with a known timetable, and shortcuts for versions."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from solver.models import Instance
from solver.result import Assignment, SolveStatus
from solver.verify import verify

# A valid timetable of mini.json (G1, G2; R1 and the lab; T1 off on Friday, T3 off Monday
# morning). Monday to Thursday; Friday stays free to move sessions to.
MINI = [
    ("L1", 0, "MON", 0, "R1"),
    ("L1", 1, "TUE", 0, "R1"),
    ("L2", 0, "MON", 1, "R1"),
    ("L2", 1, "TUE", 1, "R1"),
    ("L3", 0, "WED", 0, "LAB"),
    ("L4", 0, "WED", 2, "R1"),
    ("L4", 1, "THU", 0, "R1"),
    ("L5", 0, "WED", 3, "R1"),
    ("L5", 1, "THU", 1, "R1"),
    ("L6", 0, "THU", 2, "LAB"),
]


def mini_assignments() -> list[Assignment]:
    return [
        Assignment(lesson_id=lesson, session_index=i, day=day, start_period=start, room_id=room)  # type: ignore[arg-type]
        for lesson, i, day, start, room in MINI
    ]


def finished_run(client: TestClient, session: Session, eid: str) -> str:
    """Start a solve through the API (its snapshot), then finish it with ``MINI``."""
    response = client.post(f"/establishments/{eid}/solves", json={})
    assert response.status_code == 202, response.text
    run = session.get_one(db.SolveRun, uuid.UUID(response.json()["id"]))
    assert verify(Instance.model_validate(run.instance_snapshot), mini_assignments()) == []
    run.job_status = db.JobStatus.SUCCEEDED
    run.status = SolveStatus.FEASIBLE
    session.add_all(
        db.Assignment(solve_run_id=run.id, **a.model_dump()) for a in mini_assignments()
    )
    session.commit()
    return str(run.id)


def new_term(client: TestClient, eid: str, label: str = "2025-2026 S1") -> str:
    response = client.post(f"/establishments/{eid}/terms", json={"label": label})
    assert response.status_code == 201, response.text
    term_id: str = response.json()["id"]
    return term_id


def new_draft(client: TestClient, eid: str, **body: Any) -> dict[str, Any]:
    response = client.post(f"/establishments/{eid}/versions", json=body)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def publish(client: TestClient, eid: str, version_id: str, expected: str | None) -> Any:
    return client.post(
        f"/establishments/{eid}/versions/{version_id}/publish",
        json={"expected_published_id": expected},
    )
