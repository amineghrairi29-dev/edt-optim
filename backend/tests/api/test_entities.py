from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import assert_problem, imported, new_establishment

TEACHER = {
    "id": "T9",
    "name": "M. Trabelsi",
    "unavailable": [{"day": "MON", "period": 0}],
    "avoid": [{"day": "TUE", "period": 3}],
}


def _url(eid: str, path: str) -> str:
    return f"/establishments/{eid}/{path}"


def test_teacher_crud(client: TestClient) -> None:
    eid = new_establishment(client)

    created = client.post(_url(eid, "teachers"), json=TEACHER)
    assert created.status_code == 201
    assert created.json() == TEACHER

    assert client.get(_url(eid, "teachers/T9")).json() == TEACHER

    patched = client.patch(
        _url(eid, "teachers/T9"), json={"name": "Mme Trabelsi", "avoid": []}
    ).json()
    assert patched["name"] == "Mme Trabelsi"
    assert patched["avoid"] == []
    assert patched["unavailable"] == TEACHER["unavailable"]  # absent fields are kept

    assert client.delete(_url(eid, "teachers/T9")).status_code == 204
    assert_problem(client.get(_url(eid, "teachers/T9")), 404, "not-found")


def test_lists_keep_creation_order(client: TestClient) -> None:
    eid = new_establishment(client)
    for tid in ("TB", "TA", "TC"):
        client.post(_url(eid, "teachers"), json={"id": tid, "name": tid})

    assert [t["id"] for t in client.get(_url(eid, "teachers")).json()] == ["TB", "TA", "TC"]


@pytest.mark.parametrize(
    ("path", "body", "patch", "field"),
    [
        ("rooms", {"id": "R9", "name": "Salle 9", "capacity": 30}, {"capacity": 40}, "capacity"),
        ("groups", {"id": "G9", "name": "Groupe 9", "size": 20}, {"size": 25}, "size"),
        ("subjects", {"id": "S9", "name": "Physique"}, {"room_kind": "lab"}, "room_kind"),
    ],
)
def test_other_entities_crud(
    client: TestClient, path: str, body: dict[str, Any], patch: dict[str, Any], field: str
) -> None:
    eid = new_establishment(client)
    entity_url = _url(eid, f"{path}/{body['id']}")

    assert client.post(_url(eid, path), json=body).status_code == 201
    assert client.patch(entity_url, json=patch).json()[field] == patch[field]
    assert client.get(entity_url).json()[field] == patch[field]
    assert client.delete(entity_url).status_code == 204
    assert client.get(_url(eid, path)).json() == []


def test_duplicate_id_is_a_conflict(client: TestClient) -> None:
    eid = new_establishment(client)
    client.post(_url(eid, "teachers"), json=TEACHER)

    body = assert_problem(client.post(_url(eid, "teachers"), json=TEACHER), 409, "conflict")

    assert body["errors"] == [
        {
            "code": "duplicate_id",
            "message": "teacher 'T9' already exists",
            "entity": "teacher",
            "id": "T9",
            "loc": None,
        }
    ]


def test_entity_rules_come_from_the_solver_model(client: TestClient) -> None:
    eid = new_establishment(client)

    body = assert_problem(
        client.post(_url(eid, "rooms"), json={"id": "R 1", "name": "x", "capacity": 0}),
        422,
        "invalid-data",
    )

    assert {tuple(e["loc"]) for e in body["errors"]} == {("id",), ("capacity",)}


@pytest.mark.parametrize(
    "patch",
    [{"name": None}, {"id": "T10"}, {"unknown": 1}, {"unavailable": [{"day": "XXX", "period": 0}]}],
)
def test_invalid_patch_is_refused(client: TestClient, patch: dict[str, Any]) -> None:
    eid = new_establishment(client)
    client.post(_url(eid, "teachers"), json=TEACHER)

    assert_problem(client.patch(_url(eid, "teachers/T9"), json=patch), 422, "invalid-data")
    assert client.get(_url(eid, "teachers/T9")).json() == TEACHER


def test_slot_both_avoided_and_unavailable_is_refused(client: TestClient) -> None:
    eid = new_establishment(client)
    overlap = {**TEACHER, "avoid": TEACHER["unavailable"]}

    body = assert_problem(client.post(_url(eid, "teachers"), json=overlap), 422, "invalid-data")

    assert body["errors"][0]["code"] == "avoid_unavailable_overlap"
    assert body["errors"][0]["id"] == "T9"


def test_lesson_with_unknown_references_is_refused(client: TestClient) -> None:
    eid = imported(client)
    lesson = {
        "id": "L9",
        "group_id": "G9",
        "subject_id": "MATH",
        "teacher_id": "T9",
        "sessions_per_week": 1,
    }

    body = assert_problem(client.post(_url(eid, "lessons"), json=lesson), 422, "invalid-data")

    assert [(e["code"], e["entity"], e["id"]) for e in body["errors"]] == [
        ("unknown_group", "lesson", "L9"),
        ("unknown_teacher", "lesson", "L9"),
    ]


def test_lesson_patch_checks_references(client: TestClient) -> None:
    eid = imported(client)

    body = assert_problem(
        client.patch(_url(eid, "lessons/L1"), json={"teacher_id": "T9"}), 422, "invalid-data"
    )

    assert body["errors"][0]["code"] == "unknown_teacher"


def test_entity_used_by_a_lesson_cannot_be_deleted(client: TestClient) -> None:
    eid = imported(client)  # mini: T1 teaches L1 and L4

    body = assert_problem(client.delete(_url(eid, "teachers/T1")), 409, "conflict")

    assert body["detail"] == "teacher 'T1' is used by lessons L1, L4"
    assert body["errors"][0]["code"] == "in_use"
    for lesson in ("L1", "L4"):
        assert client.delete(_url(eid, f"lessons/{lesson}")).status_code == 204
    assert client.delete(_url(eid, "teachers/T1")).status_code == 204
