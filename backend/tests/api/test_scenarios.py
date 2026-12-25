"""What-if scenarios: frozen base, control solved once and reused, comparison, publish guard."""

import copy
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import models as db
from solver.models import Day, Instance
from solver.result import Assignment, SolveStatus
from solver.verify import verify
from tests.api.conftest import NewClient, add_member, assert_problem, imported, make_user, sign_in
from tests.api.versions_helpers import (
    finished_run,
    mini_assignments,
    new_draft,
    new_term,
    publish,
)

ROOM = {"id": "R9", "name": "Salle 9", "capacity": 40}
ADD_ROOM = {"type": "add_room", "label": "Salle de la mairie", "room": ROOM}


def _published(client: TestClient, session: Session) -> tuple[str, str, str]:
    """An establishment with mini.json, a term and its published version."""
    eid = imported(client)
    term_id = new_term(client, eid)
    draft = new_draft(client, eid, run_id=finished_run(client, session, eid), term_id=term_id)
    assert publish(client, eid, draft["id"], None).status_code == 200
    return eid, term_id, draft["id"]


def _url(eid: str, term_id: str, *rest: str) -> str:
    return "/".join([f"/establishments/{eid}/terms/{term_id}/scenarios", *rest])


def _create(client: TestClient, eid: str, term_id: str, **body: Any) -> dict[str, Any]:
    response = client.post(_url(eid, term_id), json={"name": "Essai", **body})
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def _finish(session: Session, run_id: str, items: list[Assignment]) -> None:
    run = session.get_one(db.SolveRun, uuid.UUID(run_id))
    assert verify(Instance.model_validate(run.instance_snapshot), items) == []
    run.job_status = db.JobStatus.SUCCEEDED
    run.status = SolveStatus.FEASIBLE
    session.add_all(db.Assignment(solve_run_id=run.id, **a.model_dump()) for a in items)
    session.commit()


def _moved() -> list[Assignment]:
    """``MINI`` with the lab session L3 moved to Thursday: T3 comes one day less."""
    items = mini_assignments()
    i = next(k for k, a in enumerate(items) if (a.lesson_id, a.session_index) == ("L3", 0))
    items[i] = items[i].model_copy(update={"day": Day.THU, "start_period": 0})
    return items


def test_a_scenario_copies_the_published_version(client: TestClient, session: Session) -> None:
    eid, term_id, version_id = _published(client, session)
    scenario = _create(client, eid, term_id, changes=[ADD_ROOM])
    assert scenario["base_version_id"] == version_id
    assert scenario["base_version_number"] == 1
    stored = scenario["changes"][0]  # normalised: defaults filled in
    assert (stored["type"], stored["label"], stored["room"]["id"]) == (
        "add_room",
        "Salle de la mairie",
        "R9",
    )
    assert (scenario["change_count"], scenario["issues"], scenario["errors"]) == (1, [], [])
    assert scenario["latest_run"] is None and scenario["stale"] is False
    listed = client.get(_url(eid, term_id)).json()
    assert [s["id"] for s in listed] == [scenario["id"]]


def test_without_a_published_version_the_base_must_be_chosen(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    term_id = new_term(client, eid)
    response = client.post(_url(eid, term_id), json={"name": "Essai"})
    assert assert_problem(response, 409, "conflict")["errors"][0]["code"] == (
        "no_published_version"
    )
    draft = new_draft(client, eid, run_id=finished_run(client, session, eid), term_id=term_id)
    assert (
        _create(client, eid, term_id, base_version_id=draft["id"])["base_version_id"]
        == (draft["id"])
    )
    other = new_term(client, eid, "S2")  # a version of another term is not a base
    response = client.post(_url(eid, other), json={"name": "x", "base_version_id": draft["id"]})
    assert_problem(response, 404, "not-found")


def test_changes_that_cannot_apply_are_reported_and_refused_at_solve(
    client: TestClient, session: Session, dispatched: list[tuple[uuid.UUID, int]]
) -> None:
    eid, term_id, _ = _published(client, session)
    dispatched.clear()  # the solve of the published version
    scenario = _create(
        client, eid, term_id, changes=[ADD_ROOM, {"type": "remove_room", "room_id": "NOPE"}]
    )
    assert [(i["index"], i["code"]) for i in scenario["issues"]] == [(1, "scenario_unknown_room")]
    response = client.post(_url(eid, term_id, scenario["id"], "solves"), json={})
    body = assert_problem(response, 422, "invalid-data")
    assert [(e["code"], e["loc"]) for e in body["errors"]] == [
        ("scenario_unknown_room", ["changes", 1])
    ]
    assert dispatched == []


def test_an_invalid_scenario_shows_why(client: TestClient, session: Session) -> None:
    eid, term_id, _ = _published(client, session)
    # Without the lab, the lab lessons have no room of their kind.
    scenario = _create(client, eid, term_id, changes=[{"type": "remove_room", "room_id": "LAB"}])
    assert scenario["issues"] == [] and scenario["errors"]
    response = client.post(_url(eid, term_id, scenario["id"], "solves"), json={})
    assert assert_problem(response, 422, "invalid-data")["errors"] == scenario["errors"]


def test_the_control_is_solved_once_per_base_and_duration(
    client: TestClient, session: Session, dispatched: list[tuple[uuid.UUID, int]]
) -> None:
    eid, term_id, _ = _published(client, session)
    dispatched.clear()  # the solve of the published version
    first = _create(client, eid, term_id, changes=[ADD_ROOM])
    response = client.post(_url(eid, term_id, first["id"], "solves"), json={"time_limit_s": 30})
    assert response.status_code == 202, response.text
    sent = response.json()
    assert sent["control_reused"] is False
    assert (sent["control"]["kind"], sent["scenario"]["kind"]) == ("control", "scenario")
    assert sent["scenario"]["scenario_id"] == first["id"]
    # The control first, beside the scenario: it does not count as the active solve.
    assert [str(r) for r, _ in dispatched] == [sent["control"]["id"], sent["scenario"]["id"]]
    _finish(session, sent["scenario"]["id"], mini_assignments())

    # Another scenario of the same version, same duration: the control is reused.
    second = _create(client, eid, term_id, changes=[])
    again = client.post(_url(eid, term_id, second["id"], "solves"), json={"time_limit_s": 30})
    assert again.json()["control_reused"] is True
    assert again.json()["control"]["id"] == sent["control"]["id"]
    _finish(session, again.json()["scenario"]["id"], mini_assignments())

    # Another duration: another control.
    other = client.post(_url(eid, term_id, second["id"], "solves"), json={"time_limit_s": 60})
    assert other.json()["control_reused"] is False
    assert len(dispatched) == 5


def test_one_active_solve_per_establishment_scenario_or_not(
    client: TestClient, session: Session
) -> None:
    eid, term_id, _ = _published(client, session)
    scenario = _create(client, eid, term_id)
    sent = client.post(_url(eid, term_id, scenario["id"], "solves"), json={}).json()
    response = client.post(f"/establishments/{eid}/solves", json={})
    assert assert_problem(response, 409, "conflict")["errors"][0]["code"] == "solve_in_progress"
    response = client.post(_url(eid, term_id, scenario["id"], "solves"), json={})
    assert_problem(response, 409, "conflict")
    deleted = client.delete(_url(eid, term_id, scenario["id"]))
    assert_problem(deleted, 409, "conflict")

    _finish(session, sent["scenario"]["id"], mini_assignments())
    # Its control still queued does not block a solve of the data.
    assert client.post(f"/establishments/{eid}/solves", json={}).status_code == 202
    # Scenario solves are listed with their scenario, not with the data's.
    kinds = {r["kind"] for r in client.get(f"/establishments/{eid}/solves").json()}
    assert kinds == {"regular"}


def test_the_comparison_is_against_the_control_with_the_published_aside(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    eid, term_id, _ = _published(client, session)
    scenario = _create(client, eid, term_id, changes=[ADD_ROOM])
    url = _url(eid, term_id, scenario["id"], "comparison")
    empty = client.get(url).json()
    assert (empty["ready"], empty["feasible"], empty["deltas"]) == (False, None, [])
    assert empty["published_version_number"] == 1

    sent = client.post(_url(eid, term_id, scenario["id"], "solves"), json={}).json()
    _finish(session, sent["control"]["id"], mini_assignments())
    _finish(session, sent["scenario"]["id"], _moved())
    data = client.get(url).json()
    assert (data["ready"], data["feasible"], data["stale"]) == (True, True, False)
    assert data["threshold"] == get_settings().scenario_noise_threshold == 0.03
    deltas = {d["indicator"]: d for d in data["deltas"]}
    assert deltas["teacher_days"]["verdict"] == "better"  # 10/3 to 3 days: -10 %
    assert deltas["teacher_days"]["scenario"] < deltas["teacher_days"]["control"]
    # The published version is the control's timetable here: same values, never compared.
    assert all(d["published"] == d["control"] for d in data["deltas"])
    assert deltas["saturday"]["verdict"] == "not_significant"  # 0 and 0
    assert deltas["room_occupancy"]["verdict"] == "neutral"

    # Under a larger threshold, the same difference is noise.
    monkeypatch.setattr(get_settings(), "scenario_noise_threshold", 0.5)
    deltas = {d["indicator"]: d for d in client.get(url).json()["deltas"]}
    assert deltas["teacher_days"]["verdict"] == "not_significant"


def test_editing_the_changes_marks_the_result_obsolete(
    client: TestClient, session: Session
) -> None:
    eid, term_id, _ = _published(client, session)
    scenario = _create(client, eid, term_id, changes=[ADD_ROOM])
    sent = client.post(_url(eid, term_id, scenario["id"], "solves"), json={}).json()
    _finish(session, sent["scenario"]["id"], mini_assignments())
    response = client.patch(_url(eid, term_id, scenario["id"]), json={"changes": []})
    assert response.status_code == 200, response.text
    assert response.json()["stale"] is True
    assert response.json()["latest_run"]["id"] == sent["scenario"]["id"]  # kept
    assert client.get(_url(eid, term_id, scenario["id"], "comparison")).json()["stale"] is True
    renamed = client.patch(_url(eid, term_id, scenario["id"]), json={"name": "Autre"})
    assert renamed.json()["name"] == "Autre"
    nulled = client.patch(_url(eid, term_id, scenario["id"]), json={"name": None})
    assert_problem(nulled, 422, "invalid-data")


def test_neither_the_version_nor_the_data_change(client: TestClient, session: Session) -> None:
    eid, term_id, version_id = _published(client, session)
    version = client.get(f"/establishments/{eid}/versions/{version_id}/instance").json()
    data = client.get(f"/establishments/{eid}/instance").json()
    scenario = _create(client, eid, term_id, changes=[ADD_ROOM])
    sent = client.post(_url(eid, term_id, scenario["id"], "solves"), json={}).json()
    assert "R9" in {r["id"] for r in _snapshot(session, sent)}  # the scenario has it
    assert client.get(f"/establishments/{eid}/versions/{version_id}/instance").json() == version
    assert client.get(f"/establishments/{eid}/instance").json() == data
    assert "R9" not in {r["id"] for r in data["rooms"]}


def _snapshot(session: Session, sent: dict[str, Any]) -> list[dict[str, Any]]:
    run = session.get_one(db.SolveRun, uuid.UUID(sent["scenario"]["id"]))
    rooms: list[dict[str, Any]] = run.instance_snapshot["rooms"]
    return rooms


def _scenario_draft(client: TestClient, session: Session) -> tuple[str, str, dict[str, Any]]:
    eid, term_id, version_id = _published(client, session)
    scenario = _create(client, eid, term_id, changes=[ADD_ROOM])
    sent = client.post(_url(eid, term_id, scenario["id"], "solves"), json={}).json()
    _finish(session, sent["scenario"]["id"], mini_assignments())
    draft = new_draft(client, eid, run_id=sent["scenario"]["id"], term_id=term_id)
    return eid, version_id, draft


def test_publishing_a_scenario_draft_needs_its_changes_confirmed(
    client: TestClient, session: Session
) -> None:
    eid, published_id, draft = _scenario_draft(client, session)
    assert draft["from_scenario"] is True
    # A revision of it still depends on the scenario.
    revised = new_draft(client, eid, from_version_id=draft["id"])
    assert revised["from_scenario"] is True

    body = assert_problem(publish(client, eid, draft["id"], published_id), 409, "conflict")
    assert body["errors"] == [
        {
            "code": "scenario_changes_pending",
            "message": "Salle de la mairie",
            "entity": "change",
            "id": "0",
            "loc": None,
        }
    ]
    status = client.get(f"/establishments/{eid}/versions/{draft['id']}").json()["status"]
    assert status == "draft"
    response = client.post(
        f"/establishments/{eid}/versions/{draft['id']}/publish",
        json={"expected_published_id": published_id, "confirm_scenario_changes": True},
    )
    assert response.status_code == 200, response.text


def test_once_the_change_is_in_the_data_no_confirmation_is_needed(
    client: TestClient, session: Session
) -> None:
    eid, published_id, draft = _scenario_draft(client, session)
    assert client.post(f"/establishments/{eid}/rooms", json=copy.deepcopy(ROOM)).status_code == 201
    assert publish(client, eid, draft["id"], published_id).status_code == 200


def test_a_reader_reads_scenarios_but_does_not_create_them(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid, term_id, _ = _published(client, session)
    scenario = _create(client, eid, term_id)
    reader = make_user(session, "reader@a.tn")
    add_member(session, reader, eid, "reader")
    as_reader = sign_in(new_client(), session, reader)
    assert as_reader.get(_url(eid, term_id, scenario["id"])).status_code == 200
    assert as_reader.get(_url(eid, term_id, scenario["id"], "comparison")).status_code == 200
    response = as_reader.post(_url(eid, term_id), json={"name": "x"})
    assert assert_problem(response, 403, "forbidden")["errors"][0]["code"] == "forbidden_role"


def test_a_scenario_of_another_term_or_establishment_is_unknown(
    client: TestClient, session: Session
) -> None:
    eid, term_id, _ = _published(client, session)
    scenario = _create(client, eid, term_id)
    other_term = new_term(client, eid, "S2")
    assert_problem(client.get(_url(eid, other_term, scenario["id"])), 404, "not-found")
    other = imported(client)
    assert_problem(client.get(_url(other, term_id, scenario["id"])), 404, "not-found")


def test_deleting_a_scenario_keeps_the_drafts_made_from_it(
    client: TestClient, session: Session
) -> None:
    eid, _, draft = _scenario_draft(client, session)
    scenario_id = session.get_one(db.SolveRun, uuid.UUID(draft["source_run_id"])).scenario_id
    term_id = draft["term_id"]
    assert client.delete(_url(eid, term_id, str(scenario_id))).status_code == 204
    kept = client.get(f"/establishments/{eid}/versions/{draft['id']}").json()
    assert (kept["source_run_id"], kept["from_scenario"]) == (None, True)
