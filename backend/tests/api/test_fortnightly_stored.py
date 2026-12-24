"""Fortnightly sessions, semester volumes and the semester settings, stored (step A2)."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import assert_problem, imported, new_establishment, sample


def _with_q_and_volume() -> dict[str, Any]:
    data = sample("mini.json")
    data["lessons"][0] = {**data["lessons"][0], "sessions_per_week": 1, "fortnightly_sessions": 1}
    lesson = data["lessons"][1]
    del lesson["sessions_per_week"]
    lesson["volume_h"] = 42  # 2 sessions a week in the default table
    data["semester"] = {"weeks": 15, "period_hours": 1.5}
    return data


def test_an_instance_with_q_and_volumes_round_trips(client: TestClient, session: Session) -> None:
    eid = new_establishment(client)
    data = _with_q_and_volume()

    response = client.post(f"/establishments/{eid}/import", json=data)
    assert response.status_code == 200, response.text

    exported = client.get(f"/establishments/{eid}/export").json()
    assert exported["lessons"][0]["fortnightly_sessions"] == 1
    assert exported["lessons"][1]["volume_h"] == 42
    assert "sessions_per_week" not in exported["lessons"][1]  # the table gives them
    assert exported["semester"]["weeks"] == 15
    row = session.get_one(db.Lesson, (uuid.UUID(eid), "L2"))
    assert (row.volume_h, row.sessions_per_week, row.fortnightly_sessions) == (42, None, 0)
    instance = client.get(f"/establishments/{eid}/instance").json()
    assert instance["lessons"][1]["sessions_per_week"] == 2  # resolved by the table


def test_a_lesson_without_q_or_volume_exports_as_before(client: TestClient) -> None:
    eid = imported(client)

    exported = client.get(f"/establishments/{eid}/export").json()

    assert exported["lessons"][0] == sample("mini.json")["lessons"][0] | {
        "duration": 1,
        "kind": "TD",
    }
    assert "semester" not in exported


def test_a_lesson_switches_between_sessions_and_volume(client: TestClient) -> None:
    eid = imported(client)
    url = f"/establishments/{eid}/lessons/L1"

    q = client.patch(url, json={"sessions_per_week": 0, "fortnightly_sessions": 1})
    assert q.status_code == 200, q.text
    assert (q.json()["sessions_per_week"], q.json()["fortnightly_sessions"]) == (0, 1)

    volume = client.patch(url, json={"volume_h": 31.5})
    assert volume.status_code == 200, volume.text
    assert volume.json()["volume_h"] == 31.5
    assert client.get(f"/establishments/{eid}/export").json()["lessons"][0]["volume_h"] == 31.5

    back = client.patch(url, json={"sessions_per_week": 3})
    assert back.status_code == 200, back.text
    assert (back.json()["volume_h"], back.json()["sessions_per_week"]) == (None, 3)


def test_a_volume_the_table_does_not_hold_is_refused(client: TestClient) -> None:
    eid = imported(client)

    body = assert_problem(
        client.patch(f"/establishments/{eid}/lessons/L1", json={"volume_h": 25}),
        422,
        "invalid-data",
    )

    assert [e["code"] for e in body["errors"]] == ["volume_no_rhythm"]
    assert "accepts 7, 10.5, 14, 21, 31.5, 42, 63 h" in body["errors"][0]["message"]
    assert client.get(f"/establishments/{eid}/lessons/L1").json()["volume_h"] is None


def test_semester_settings(client: TestClient) -> None:
    eid = imported(client)
    url = f"/establishments/{eid}/semester"

    default = client.get(url).json()
    assert (default["weeks"], default["period_hours"], default["start"]) == (14, 1.5, None)
    assert [r["volume_h"] for r in default["rhythms"] if r["to_confirm"]] == [10.5, 31.5, 63]

    custom = default | {
        "start": "2027-02-01",
        "rhythms": [
            {"volume_h": 21, "sessions_per_week": 1},
            {"volume_h": 25, "sessions_per_week": 1},
        ],
    }
    response = client.put(url, json=custom)
    assert response.status_code == 200, response.text
    stored = client.get(url).json()
    assert stored["start"] == "2027-02-01"
    assert [r["volume_h"] for r in stored["rhythms"]] == [21, 25]

    # The new table converts 25 h; the default one did not.
    patched = client.patch(f"/establishments/{eid}/lessons/L1", json={"volume_h": 25})
    assert patched.status_code == 200, patched.text

    bad = client.put(url, json=default | {"rhythms": [{"volume_h": 21, "sessions_per_week": 0}]})
    assert_problem(bad, 422, "invalid-data")


def test_durations_count_fortnightly_sessions_and_volumes(client: TestClient) -> None:
    eid = new_establishment(client)
    client.post(f"/establishments/{eid}/import", json=_with_q_and_volume())

    body = client.get(f"/establishments/{eid}/solves/durations").json()

    # mini.json has 10 sessions: L1 2 -> 1 + 1 Q, L2 2 -> 42 h = 2 a week.
    assert body["sessions"] == 10


def test_a_run_tells_its_weeks(client: TestClient) -> None:
    plain = imported(client)
    q = new_establishment(client, "Avec Q")
    client.post(f"/establishments/{q}/import", json=_with_q_and_volume())

    weeks = []
    for eid in (plain, q):
        run = client.post(f"/establishments/{eid}/solves", json={"time_limit_s": 10})
        assert run.status_code == 202, run.text
        weeks.append(run.json()["weeks"])
        listed = client.get(f"/establishments/{eid}/solves").json()
        assert listed[0]["weeks"] == weeks[-1]

    assert weeks == [1, 2]
