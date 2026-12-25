"""Scenarios of mini.json for the API tests: a published version, scenarios, solves."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from solver.models import Day, Instance
from solver.result import Assignment, SolveStatus
from solver.verify import verify
from tests.api.conftest import imported
from tests.api.versions_helpers import finished_run, mini_assignments, new_draft, new_term, publish

ROOM = {"id": "R9", "name": "Salle 9", "capacity": 40}
ADD_ROOM = {"type": "add_room", "label": "Salle de la mairie", "room": ROOM}


def published(client: TestClient, session: Session) -> tuple[str, str, str]:
    """An establishment with mini.json, a term and its published version."""
    eid = imported(client)
    term_id = new_term(client, eid)
    draft = new_draft(client, eid, run_id=finished_run(client, session, eid), term_id=term_id)
    assert publish(client, eid, draft["id"], None).status_code == 200
    return eid, term_id, draft["id"]


def url(eid: str, term_id: str, *rest: str) -> str:
    return "/".join([f"/establishments/{eid}/terms/{term_id}/scenarios", *rest])


def create(client: TestClient, eid: str, term_id: str, **body: Any) -> dict[str, Any]:
    response = client.post(url(eid, term_id), json={"name": "Essai", **body})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def finish(session: Session, run_id: str, items: list[Assignment]) -> None:
    run = session.get_one(db.SolveRun, uuid.UUID(run_id))
    assert verify(Instance.model_validate(run.instance_snapshot), items) == []
    run.job_status = db.JobStatus.SUCCEEDED
    run.status = SolveStatus.FEASIBLE
    session.add_all(db.Assignment(solve_run_id=run.id, **a.model_dump()) for a in items)
    session.commit()


def moved() -> list[Assignment]:
    """``MINI`` with the lab session L3 moved to Thursday: T3 comes one day less."""
    items = mini_assignments()
    i = next(k for k, a in enumerate(items) if (a.lesson_id, a.session_index) == ("L3", 0))
    items[i] = items[i].model_copy(update={"day": Day.THU, "start_period": 0})
    return items
