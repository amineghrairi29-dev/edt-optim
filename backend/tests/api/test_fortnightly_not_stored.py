"""Fortnightly sessions and volumes are solved (step A2) but not stored yet: refused,
never dropped."""

from fastapi.testclient import TestClient

from tests.api.conftest import assert_problem, imported, new_establishment, sample


def test_a_fortnightly_lesson_is_refused_not_dropped(client: TestClient) -> None:
    eid = imported(client)
    lesson = {
        "id": "Q1",
        "group_id": "G1",
        "subject_id": "MATH",
        "teacher_id": "T1",
        "sessions_per_week": 0,
        "fortnightly_sessions": 1,
    }

    body = assert_problem(
        client.post(f"/establishments/{eid}/lessons", json=lesson), 422, "invalid-data"
    )

    assert [e["code"] for e in body["errors"]] == ["not_supported_yet"]
    assert client.get(f"/establishments/{eid}/lessons/Q1").status_code == 404


def test_an_instance_with_fortnightly_sessions_is_refused(client: TestClient) -> None:
    eid = new_establishment(client)
    data = sample("mini.json")
    data["lessons"][0]["fortnightly_sessions"] = 1

    body = assert_problem(
        client.post(f"/establishments/{eid}/import", json=data), 422, "invalid-data"
    )

    assert [e["code"] for e in body["errors"]] == ["not_supported_yet"]
    assert client.get(f"/establishments/{eid}/lessons").json() == []


def test_volumes_and_a_semester_are_refused(client: TestClient) -> None:
    eid = new_establishment(client)
    data = sample("mini.json")
    del data["lessons"][0]["sessions_per_week"]
    data["lessons"][0]["volume_h"] = 42

    body = assert_problem(
        client.post(f"/establishments/{eid}/import", json=data), 422, "invalid-data"
    )
    assert "volume per semester" in body["errors"][0]["message"]

    data = sample("mini.json") | {"semester": {"weeks": 15}}
    body = assert_problem(
        client.post(f"/establishments/{eid}/import", json=data), 422, "invalid-data"
    )
    assert [e["code"] for e in body["errors"]] == ["not_supported_yet"]
