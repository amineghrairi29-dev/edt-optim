"""Export endpoints: job in Redis, payload for the worker, download."""

import io
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
import redis
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.db import models as db
from app.export.jobs import EXPORT_TTL_S, ExportStatus, file_key, job_key, run_export
from app.export.model import ExportInput
from solver.result import SolveStatus
from tests.api.conftest import assert_problem, imported
from tests.api.versions_helpers import finished_run, new_draft, new_term
from tests.export_helpers import solved

pytestmark = pytest.mark.redis

Sent = list[tuple[uuid.UUID, dict[str, Any]]]
FINISHED = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def _solved_run(client: TestClient, session: Session, eid: str, with_timetable: bool = True) -> str:
    """A succeeded run of mini.json, with the solver's assignments."""
    response = client.post(f"/establishments/{eid}/solves", json={"time_limit_s": 10})
    assert response.status_code == 202, response.text
    run = session.get_one(db.SolveRun, uuid.UUID(response.json()["id"]))
    run.job_status = db.JobStatus.SUCCEEDED
    run.status = SolveStatus.OPTIMAL if with_timetable else SolveStatus.INFEASIBLE
    run.finished_at = FINISHED
    if with_timetable:
        run.score = {"total": 40, "criteria": [], "penalties": []}
        _, assignments = solved()
        session.add_all(
            db.Assignment(solve_run_id=run.id, **a.model_dump(mode="json", exclude={"week"}))
            for a in assignments
        )
    session.commit()
    return str(run.id)


def _export(client: TestClient, eid: str, run_id: str, **body: Any) -> Any:
    return client.post(f"/establishments/{eid}/solves/{run_id}/exports", json=body)


def test_export_job_is_queued_with_everything_the_worker_needs(
    client: TestClient, session: Session, redis_client: redis.Redis, exports_sent: Sent
) -> None:
    eid = imported(client)
    run_id = _solved_run(client, session, eid)

    response = _export(client, eid, run_id, format="pdf", view="group", ids=["G1"], locale="ar")

    assert response.status_code == 202, response.text
    job = response.json()
    assert job["status"] == "queued" and job["file_name"] == "edt-groupe-G1-ar.pdf"
    assert (job["solve_id"], job["pages"], job["size"]) == (run_id, 1, None)
    assert response.headers["Location"] == f"/establishments/{eid}/exports/{job['id']}"
    assert 0 < redis_client.ttl(job_key(uuid.UUID(job["id"]))) <= EXPORT_TTL_S
    [(export_id, payload)] = exports_sent
    assert str(export_id) == job["id"]
    data = ExportInput.model_validate(payload)  # JSON for Celery, read back by the worker
    assert data.establishment == "Centre"
    assert (data.score, data.optimal, data.generated_at) == (40, True, FINISHED)
    assert data.request.locale == "ar" and data.request.ids == ["G1"]
    assert len(data.assignments) == len(solved()[1])
    # The stored colours, as on the screen (mini.json: given in import order).
    assert data.colours == {"MATH": "cobalt", "FR": "terracotta", "INFO": "sky"}
    assert client.get(f"/establishments/{eid}/exports/{job['id']}").json() == job


def test_workbook_export_from_job_to_download(
    client: TestClient,
    session: Session,
    redis_client: redis.Redis,
    exports_sent: Sent,
    redis_url: str,
) -> None:
    eid = imported(client)
    run_id = _solved_run(client, session, eid)
    job = _export(client, eid, run_id, format="xlsx", view="teacher").json()
    url = f"/establishments/{eid}/exports/{job['id']}"

    early = client.get(f"{url}/file")
    assert_problem(early, 409, "conflict")
    assert early.json()["errors"][0]["code"] == "export_not_ready"

    [(export_id, payload)] = exports_sent
    worker = redis.Redis.from_url(redis_url)  # what the export task does
    assert run_export(worker, export_id, payload) is ExportStatus.DONE
    assert run_export(worker, export_id, payload) is ExportStatus.DONE  # redelivered: no-op
    worker.close()

    done = client.get(url).json()
    response = client.get(f"{url}/file")
    assert done["status"] == "done" and done["pages"] == 3
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert response.headers["content-disposition"] == (
        "attachment; filename=\"edt-enseignants.xlsx\"; filename*=UTF-8''edt-enseignants.xlsx"
    )
    assert done["size"] == len(response.content)
    wb = load_workbook(io.BytesIO(response.content))
    assert wb.sheetnames == ["Enseignant Maths", "Enseignant Français", "Enseignant Informatique"]
    assert 0 < redis_client.ttl(file_key(export_id)) <= EXPORT_TTL_S


def test_failed_render_is_reported(
    client: TestClient,
    session: Session,
    redis_client: redis.Redis,
    exports_sent: Sent,
    redis_url: str,
) -> None:
    eid = imported(client)
    job = _export(client, eid, _solved_run(client, session, eid), format="pdf", view="room").json()
    [(export_id, payload)] = exports_sent
    payload["request"]["ids"] = ["NOPE"]  # what the API would refuse: the worker fails cleanly

    worker = redis.Redis.from_url(redis_url)
    assert run_export(worker, export_id, payload) is ExportStatus.FAILED
    worker.close()

    failed = client.get(f"/establishments/{eid}/exports/{job['id']}").json()
    assert failed["status"] == "failed" and "NOPE" in failed["error"]
    assert_problem(client.get(f"/establishments/{eid}/exports/{job['id']}/file"), 409, "conflict")


def test_solve_without_timetable_is_a_conflict(
    client: TestClient, session: Session, redis_client: redis.Redis, exports_sent: Sent
) -> None:
    eid = imported(client)
    run_id = _solved_run(client, session, eid, with_timetable=False)

    body = assert_problem(_export(client, eid, run_id, format="pdf", view="group"), 409, "conflict")

    assert body["errors"][0]["code"] == "no_timetable"
    assert exports_sent == []


def test_unknown_ids_are_refused(
    client: TestClient, session: Session, redis_client: redis.Redis, exports_sent: Sent
) -> None:
    eid = imported(client)
    run_id = _solved_run(client, session, eid)

    response = _export(client, eid, run_id, format="xlsx", view="room", ids=["R1", "G1", "X"])

    body = assert_problem(response, 422, "invalid-data")
    assert [(e["code"], e["entity"], e["id"]) for e in body["errors"]] == [
        ("unknown_export_id", "room", "G1"),
        ("unknown_export_id", "room", "X"),
    ]
    assert exports_sent == []


@pytest.mark.parametrize(
    "body",
    [
        {"format": "docx", "view": "group"},
        {"format": "pdf", "view": "subject"},
        {"format": "pdf", "view": "group", "locale": "en"},
        {"format": "pdf", "view": "group", "ids": []},
    ],
)
def test_request_is_validated(
    client: TestClient, session: Session, redis_client: redis.Redis, body: dict[str, Any]
) -> None:
    eid = imported(client)
    assert _export(client, eid, _solved_run(client, session, eid), **body).status_code == 422


def test_other_establishment_sees_nothing(
    client: TestClient, session: Session, redis_client: redis.Redis
) -> None:
    a, b = imported(client), imported(client)
    run_id = _solved_run(client, session, a)
    job = _export(client, a, run_id, format="pdf", view="group").json()

    assert_problem(_export(client, b, run_id, format="pdf", view="group"), 404, "not-found")
    assert_problem(client.get(f"/establishments/{b}/exports/{job['id']}"), 404, "not-found")
    assert_problem(client.get(f"/establishments/{b}/exports/{job['id']}/file"), 404, "not-found")
    assert_problem(client.get(f"/establishments/{a}/exports/{uuid.uuid4()}"), 404, "not-found")


def test_unreachable_queue_fails_the_job(
    client: TestClient, session: Session, redis_client: redis.Redis
) -> None:
    from app.routers import exports

    eid = imported(client)
    run_id = _solved_run(client, session, eid)

    def broken(_: uuid.UUID, __: dict[str, Any]) -> None:
        raise ConnectionError("broker down")

    client.app.dependency_overrides[exports.get_export_dispatcher] = lambda: broken  # type: ignore[attr-defined]
    response = _export(client, eid, run_id, format="pdf", view="group")

    assert_problem(response, 503, "queue-unavailable")
    keys = [k for k in redis_client.scan_iter("export:*")]
    assert len(keys) == 1
    assert '"status":"failed"' in str(redis_client.get(keys[0]))


def test_a_version_is_exported_with_its_own_sessions_and_teachers(
    client: TestClient, session: Session, redis_client: redis.Redis, exports_sent: Sent
) -> None:
    eid = imported(client)
    draft = new_draft(
        client, eid, run_id=finished_run(client, session, eid), term_id=new_term(client, eid)
    )
    base = f"/establishments/{eid}/versions/{draft['id']}"
    edit = {
        "kind": "teacher",
        "lesson_id": "L1",
        "session_index": 0,
        "teacher_id": "T2",
        "revision": 0,
    }
    assert client.post(f"{base}/edits", json=edit).status_code == 201

    response = client.post(f"{base}/exports", json={"format": "xlsx", "view": "teacher"})

    assert response.status_code == 202, response.text
    job = response.json()
    assert (job["version_id"], job["solve_id"]) == (draft["id"], None)
    [(_, payload)] = exports_sent
    data = ExportInput.model_validate(payload)
    assert next(x for x in data.instance.lessons if x.id == "L1").teacher_id == "T2"
    assert len(data.assignments) == 10 and data.optimal is False
