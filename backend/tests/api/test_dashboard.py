"""A term's dashboard: published version's indicators, rooms, teachers, scenarios."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.api.conftest import NewClient, add_member, assert_problem, imported, make_user, sign_in
from tests.api.scenario_helpers import ADD_ROOM, create, finish, moved, published, url
from tests.api.versions_helpers import mini_assignments, new_term


def _dashboard(client: TestClient, eid: str, term_id: str) -> dict[str, Any]:
    response = client.get(f"/establishments/{eid}/terms/{term_id}/dashboard")
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def test_the_published_version_at_a_glance(client: TestClient, session: Session) -> None:
    eid, term_id, version_id = published(client, session)
    data = _dashboard(client, eid, term_id)
    assert data["version"]["id"] == version_id
    assert [i["indicator"] for i in data["indicators"]] == [
        "score",
        "student_gaps",
        "teacher_gaps",
        "teacher_days",
        "student_days",
        "late",
        "saturday",
        "room_occupancy",
    ]
    # mini.json: 5 days of 4 periods, two rooms; L1 and L2 on Monday morning.
    assert len(data["room_use"]) == 20
    monday = {u["period"]: u for u in data["room_use"] if u["day"] == "MON"}
    assert (monday[0]["used"], monday[0]["open"]) == (1, 2)
    t1 = next(t for t in data["teacher_loads"] if t["teacher_id"] == "T1")
    assert (t1["days"], t1["periods"]) == (4, 4)  # L1 on MON and TUE, L4 on WED and THU
    assert data["scenarios"] == []


def test_scenarios_are_summed_up_against_their_control(
    client: TestClient, session: Session
) -> None:
    eid, term_id, _ = published(client, session)
    waiting = create(client, eid, term_id, name="Pas encore")
    solved = create(client, eid, term_id, name="Avec salle", changes=[ADD_ROOM])
    sent = client.post(url(eid, term_id, solved["id"], "solves"), json={}).json()
    finish(session, sent["control"]["id"], mini_assignments())
    finish(session, sent["scenario"]["id"], moved())
    rows = {s["name"]: s for s in _dashboard(client, eid, term_id)["scenarios"]}
    assert rows["Pas encore"] == {
        "id": waiting["id"],
        "name": "Pas encore",
        "change_count": 0,
        "stale": False,
        "feasible": None,
        "ready": False,
        "better": 0,
        "worse": 0,
    }
    row = rows["Avec salle"]
    assert (row["ready"], row["feasible"], row["change_count"]) == (True, True, 1)
    assert row["better"] >= 1  # one day less for T3


def test_without_a_published_version_only_the_scenarios(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    term_id = new_term(client, eid)
    data = _dashboard(client, eid, term_id)
    assert (data["version"], data["indicators"], data["room_use"]) == (None, [], [])
    assert data["teacher_loads"] == [] and data["scenarios"] == []


def test_a_reader_reads_the_dashboard(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid, term_id, _ = published(client, session)
    reader = make_user(session, "reader@a.tn")
    add_member(session, reader, eid, "reader")
    assert _dashboard(sign_in(new_client(), session, reader), eid, term_id)["version"]
    other = imported(client)
    response = client.get(f"/establishments/{other}/terms/{term_id}/dashboard")
    assert_problem(response, 404, "not-found")
