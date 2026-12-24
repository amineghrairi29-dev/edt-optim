"""Sections, subgroups, session kinds and room kinds through the API (step A1b)."""

from typing import Any

from fastapi.testclient import TestClient

from solver.models import Instance
from tests.api.conftest import assert_problem, imported, new_establishment, sample
from tests.generators import nested_case


def _url(eid: str, path: str) -> str:
    return f"/establishments/{eid}/{path}"


def _split_group(client: TestClient, eid: str) -> None:
    """G1 of mini.json split into subgroups A (12) and B (10)."""
    for sub in ("A", "B"):
        body = {"id": f"G1-{sub}", "name": f"G1 {sub}", "group_id": "G1", "size": 12}
        assert client.post(_url(eid, "subgroups"), json=body).status_code == 201
    assert client.patch(_url(eid, "groups/G1"), json={"size": None}).json().get("size") is None


def test_section_groups_and_subgroups_crud(client: TestClient) -> None:
    eid = new_establishment(client)
    section = {"id": "L1", "name": "1re année", "unavailable": [{"day": "SAT", "period": 2}]}
    group = {"id": "G1", "name": "G1", "section_id": "L1"}
    subgroup = {"id": "G1-A", "name": "A", "group_id": "G1", "size": 12}

    assert client.post(_url(eid, "sections"), json=section).status_code == 201
    assert client.post(_url(eid, "groups"), json=group).status_code == 201
    assert client.post(_url(eid, "subgroups"), json=subgroup).status_code == 201

    assert client.get(_url(eid, "sections/L1")).json() == section
    assert client.get(_url(eid, "groups/G1")).json() == {**group, "size": None, "unavailable": []}
    assert client.patch(_url(eid, "subgroups/G1-A"), json={"size": 14}).json()["size"] == 14


def test_references_are_checked(client: TestClient) -> None:
    eid = new_establishment(client)

    body = assert_problem(
        client.post(_url(eid, "groups"), json={"id": "G1", "name": "G1", "section_id": "X"}),
        422,
        "invalid-data",
    )
    assert body["errors"][0]["code"] == "unknown_section"

    body = assert_problem(
        client.post(
            _url(eid, "subgroups"), json={"id": "A", "name": "A", "group_id": "X", "size": 3}
        ),
        422,
        "invalid-data",
    )
    assert body["errors"][0]["code"] == "unknown_group"


def test_delete_refused_while_used(client: TestClient) -> None:
    eid = imported(client)
    _split_group(client, eid)

    for path, users in (
        ("sections/G1", "groups G1"),
        ("groups/G1", "subgroups G1-A, G1-B"),
    ):
        body = assert_problem(client.delete(_url(eid, path)), 409, "conflict")
        assert users in body["detail"]


def test_lesson_audiences_and_kinds(client: TestClient) -> None:
    eid = imported(client)
    _split_group(client, eid)
    lesson = {
        "id": "C1",
        "section_id": "G1",
        "subject_id": "MATH",
        "teacher_id": "T1",
        "sessions_per_week": 1,
        "kind": "C",
        "room_kind": "standard",
    }

    created = client.post(_url(eid, "lessons"), json=lesson)
    assert created.status_code == 201
    assert client.get(_url(eid, "lessons/C1")).json() == {
        **lesson,
        "group_id": None,
        "subgroup_id": None,
        "fortnightly_sessions": 0,
        "volume_h": None,
        "duration": 1,
    }

    # One audience field replaces the other.
    patched = client.patch(_url(eid, "lessons/C1"), json={"subgroup_id": "G1-A", "kind": "TP"})
    assert patched.status_code == 200, patched.text
    stored = client.get(_url(eid, "lessons/C1")).json()
    assert (stored["section_id"], stored["subgroup_id"], stored["kind"]) == (None, "G1-A", "TP")
    client.patch(_url(eid, "lessons/C1"), json={"room_kind": None})
    assert client.get(_url(eid, "lessons/C1")).json()["room_kind"] is None

    body = assert_problem(
        client.patch(_url(eid, "lessons/C1"), json={"subgroup_id": "NOPE"}), 422, "invalid-data"
    )
    assert body["errors"][0]["code"] == "unknown_subgroup"
    assert client.get(_url(eid, "instance")).status_code == 200


def test_subject_room_kinds_and_session_defaults(client: TestClient) -> None:
    eid = imported(client)

    subject = client.patch(
        _url(eid, "subjects/INFO"), json={"room_kind": None, "room_kinds": {"TP": "lab_info"}}
    ).json()
    assert (subject["room_kind"], subject["room_kinds"]["TP"]) == (None, "lab_info")

    kinds = {"C": "amphi", "TD": "standard", "TP": "lab", "CI": "standard"}
    assert client.put(_url(eid, "session-room-kinds"), json=kinds).json() == kinds
    assert client.get(_url(eid, "session-room-kinds")).json() == kinds
    assert client.get(_url(eid, "export")).json()["session_room_kinds"] == kinds


def test_nested_instance_round_trip(client: TestClient) -> None:
    instance = nested_case(3).instance
    data: dict[str, Any] = instance.model_dump(mode="json")
    eid = new_establishment(client)

    summary = client.post(_url(eid, "import"), json=data).json()

    assert (summary["sections"], summary["subgroups"]) == (
        len(instance.sections),
        len(instance.subgroups),
    )
    assert Instance.model_validate(client.get(_url(eid, "export")).json()) == instance


def test_import_converts_a_document_without_sections(client: TestClient) -> None:
    old = sample("mini.json")
    old.pop("sections")
    old["groups"] = [{k: v for k, v in g.items() if k != "section_id"} for g in old["groups"]]
    eid = new_establishment(client)

    summary = client.post(_url(eid, "import"), json=old).json()

    assert summary["converted_groups"] == ["G1", "G2"]
    assert client.get(_url(eid, "export")).json()["sections"][0] == {
        "id": "G1",
        "name": "Groupe 1",
        "unavailable": [],
    }
    assert client.post(_url(eid, "validate"), json=old).json() == {"valid": True, "errors": []}
