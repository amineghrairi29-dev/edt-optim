"""Sections, subgroups and session kinds exist in the solver, not yet in the database.

Until they can be stored (step A1b), the API refuses them with 422 ``not_supported_yet``
rather than accepting and silently dropping them.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import assert_problem, imported, new_establishment, sample


def _url(eid: str, path: str) -> str:
    return f"/establishments/{eid}/{path}"


def _codes(body: dict[str, Any]) -> set[tuple[str, str | None, str | None]]:
    return {(e["code"], e["entity"], e["id"]) for e in body["errors"]}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("groups", {"id": "G9", "name": "G9", "size": 20, "section_id": "L1"}),
        ("groups", {"id": "G9", "name": "G9"}),
        ("subjects", {"id": "S9", "name": "S9", "room_kinds": {"TD": "lab"}}),
        (
            "lessons",
            {"id": "L9", "section_id": "G1", "subject_id": "MATH", "teacher_id": "T1"}
            | {"sessions_per_week": 1},
        ),
        (
            "lessons",
            {"id": "L9", "group_id": "G1", "subject_id": "MATH", "teacher_id": "T1"}
            | {"sessions_per_week": 1, "kind": "C"},
        ),
        (
            "lessons",
            {"id": "L9", "group_id": "G1", "subject_id": "MATH", "teacher_id": "T1"}
            | {"sessions_per_week": 1, "room_kind": "amphi"},
        ),
    ],
)
def test_create_is_refused(client: TestClient, path: str, body: dict[str, Any]) -> None:
    eid = imported(client)

    problem = assert_problem(client.post(_url(eid, path), json=body), 422, "invalid-data")

    assert {e["code"] for e in problem["errors"]} == {"not_supported_yet"}
    assert client.get(_url(eid, f"{path}/{body['id']}")).status_code == 404


def test_update_is_refused(client: TestClient) -> None:
    # The partial update schemas do not have the new fields yet: refused as unknown.
    eid = imported(client)

    problem = assert_problem(
        client.patch(_url(eid, "lessons/L1"), json={"kind": "TP"}), 422, "invalid-data"
    )

    assert {e["code"] for e in problem["errors"]} == {"extra_forbidden"}
    assert client.get(_url(eid, "lessons/L1")).json()["kind"] == "TD"


def test_import_is_refused_and_writes_nothing(client: TestClient) -> None:
    eid = new_establishment(client)
    data = sample("mini.json")
    data["sections"] = [{"id": "SEC", "name": "Section"}]
    data["groups"][0]["section_id"] = "SEC"
    data["lessons"][0]["kind"] = "CI"

    problem = assert_problem(client.post(_url(eid, "import"), json=data), 422, "invalid-data")

    assert _codes(problem) == {
        ("not_supported_yet", None, None),
        ("not_supported_yet", "group", data["groups"][0]["id"]),
        ("not_supported_yet", "lesson", data["lessons"][0]["id"]),
    }
    assert client.get(_url(eid, "groups")).json() == []


def test_subject_without_room_kind_is_kept_as_such(client: TestClient) -> None:
    eid = imported(client)

    created = client.post(_url(eid, "subjects"), json={"id": "S9", "name": "Physique"})

    assert created.status_code == 201, created.text
    assert client.get(_url(eid, "subjects/S9")).json()["room_kind"] is None
