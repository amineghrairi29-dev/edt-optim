from typing import Any

import pytest
from fastapi.testclient import TestClient

from solver.models import Instance
from tests.api.conftest import assert_problem, imported, new_establishment, sample


def _canonical(data: dict[str, Any]) -> Any:
    """Dump of the validated Instance, with slot sets (unordered) in a stable order."""

    def sort_slots(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: sort_slots(v) for k, v in value.items()}
        if isinstance(value, list):
            items = [sort_slots(v) for v in value]
            if items and all(isinstance(v, dict) and set(v) == {"day", "period"} for v in items):
                return sorted(items, key=lambda s: (s["day"], s["period"]))
            return items
        return value

    return sort_slots(Instance.model_validate(data).model_dump(mode="json"))


@pytest.mark.parametrize("name", ["mini.json", "s.json", "m.json"])
def test_import_then_export_gives_the_same_instance(client: TestClient, name: str) -> None:
    original = sample(name)
    eid = imported(client, name)

    exported = client.get(f"/establishments/{eid}/export")

    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    assert Instance.model_validate(exported.json()) == Instance.model_validate(original)
    assert _canonical(exported.json()) == _canonical(original)
    assert _canonical(client.get(f"/establishments/{eid}/instance").json()) == _canonical(original)


def test_import_summary_and_listing(client: TestClient) -> None:
    eid = new_establishment(client)

    summary = client.post(f"/establishments/{eid}/import", json=sample("m.json")).json()

    assert summary == {
        "replaced": False,
        "teachers": 30,
        "rooms": 20,
        "sections": 15,
        "groups": 15,
        "subgroups": 0,
        "subjects": summary["subjects"],
        "lessons": summary["lessons"],
        "converted_groups": [],
    }
    assert len(client.get(f"/establishments/{eid}/lessons").json()) == summary["lessons"]


def test_import_into_non_empty_establishment_needs_replace(client: TestClient) -> None:
    eid = imported(client, "mini.json")
    url = f"/establishments/{eid}/import"

    assert_problem(client.post(url, json=sample("s.json")), 409, "conflict")

    replaced = client.post(url, params={"replace": True}, json=sample("s.json"))
    assert replaced.status_code == 200
    assert replaced.json()["replaced"] is True
    exported = client.get(f"/establishments/{eid}/export").json()
    assert Instance.model_validate(exported) == Instance.model_validate(sample("s.json"))


def test_invalid_import_writes_nothing(client: TestClient) -> None:
    eid = new_establishment(client)
    broken = sample("mini.json")
    broken["lessons"][0]["teacher_id"] = "T9"

    body = assert_problem(
        client.post(f"/establishments/{eid}/import", json=broken), 422, "invalid-data"
    )

    assert body["errors"][0]["code"] == "unknown_teacher"
    assert client.get(f"/establishments/{eid}/teachers").json() == []


def test_validate_reports_a_broken_reference_in_a_document(client: TestClient) -> None:
    eid = new_establishment(client)
    broken = sample("mini.json")
    broken["lessons"][2]["teacher_id"] = "T9"

    report = client.post(f"/establishments/{eid}/validate", json=broken)

    assert report.status_code == 200
    assert report.json() == {
        "valid": False,
        "errors": [
            {
                "code": "unknown_teacher",
                "message": "lesson 'L3': unknown teacher 'T9'",
                "entity": "lesson",
                "id": "L3",
                "loc": None,
            }
        ],
    }


def test_validate_stored_data_after_the_grid_shrinks(client: TestClient) -> None:
    eid = imported(client)
    assert client.post(f"/establishments/{eid}/validate").json() == {"valid": True, "errors": []}
    grid = sample("mini.json")["grid"]
    grid["days"] = ["MON", "TUE", "WED", "THU"]  # T1 is unavailable on Friday

    client.put(f"/establishments/{eid}/grid", json=grid)
    report = client.post(f"/establishments/{eid}/validate").json()

    assert report["valid"] is False
    assert {(e["code"], e["entity"], e["id"]) for e in report["errors"]} == {
        ("slot_outside_grid", "teacher", "T1")
    }
    body = assert_problem(client.get(f"/establishments/{eid}/instance"), 422, "invalid-data")
    assert len(body["errors"]) == 4  # one per Friday period


def test_validate_locates_field_errors(client: TestClient) -> None:
    eid = new_establishment(client)
    document = sample("mini.json")
    document["teachers"][1]["name"] = ""

    errors = client.post(f"/establishments/{eid}/validate", json=document).json()["errors"]

    assert [(e["code"], e["entity"], e["id"], e["loc"]) for e in errors] == [
        ("string_too_short", "teacher", "T2", ["teachers", 1, "name"])
    ]


def test_validate_empty_establishment(client: TestClient) -> None:
    eid = new_establishment(client)

    report = client.post(f"/establishments/{eid}/validate").json()

    assert report["valid"] is False
    assert {(e["entity"], e["code"]) for e in report["errors"]} == {
        ("grid", "missing"),
        ("room", "too_short"),
    }
