import uuid

from fastapi.testclient import TestClient

from solver.models import Weights
from tests.api.conftest import assert_problem, imported, new_establishment, sample


def test_establishment_crud(client: TestClient) -> None:
    eid = new_establishment(client, "Centre A")

    assert client.get(f"/establishments/{eid}").json()["name"] == "Centre A"
    assert [e["id"] for e in client.get("/establishments").json()] == [eid]

    renamed = client.patch(f"/establishments/{eid}", json={"name": "Centre B"})
    assert renamed.json()["name"] == "Centre B"

    assert client.delete(f"/establishments/{eid}").status_code == 204
    assert_problem(client.get(f"/establishments/{eid}"), 404, "not-found")


def test_unknown_establishment_is_a_problem(client: TestClient) -> None:
    missing = uuid.uuid4()

    body = assert_problem(client.get(f"/establishments/{missing}/teachers"), 404, "not-found")

    assert body["detail"] == f"establishment '{missing}' does not exist"


def test_malformed_request_is_a_problem(client: TestClient) -> None:
    assert_problem(client.get("/establishments/not-a-uuid"), 422, "invalid-data")
    body = assert_problem(client.post("/establishments", json={"name": " "}), 422, "invalid-data")
    assert body["errors"][0]["loc"] == ["name"]


def test_deleting_an_establishment_deletes_its_data(client: TestClient) -> None:
    eid = imported(client)

    assert client.delete(f"/establishments/{eid}").status_code == 204

    assert_problem(client.get(f"/establishments/{eid}/teachers"), 404, "not-found")


def test_grid_round_trip(client: TestClient) -> None:
    eid = new_establishment(client)
    grid = sample("mini.json")["grid"]
    grid["closed"] = [{"day": "FRI", "period": 3}, {"day": "MON", "period": 2}]

    assert_problem(client.get(f"/establishments/{eid}/grid"), 404, "not-found")
    assert client.put(f"/establishments/{eid}/grid", json=grid).status_code == 200

    stored = client.get(f"/establishments/{eid}/grid").json()
    assert stored["days"] == grid["days"]
    assert len(stored["periods"]) == len(grid["periods"])
    assert stored["closed"] == [{"day": "MON", "period": 2}, {"day": "FRI", "period": 3}]


def test_invalid_grid_is_refused(client: TestClient) -> None:
    eid = new_establishment(client)
    grid = sample("mini.json")["grid"]
    grid["periods"][0]["starts_block"] = False

    body = assert_problem(client.put(f"/establishments/{eid}/grid", json=grid), 422, "invalid-data")

    assert "the first period must start a block" in body["errors"][0]["message"]


def test_weights_default_and_update(client: TestClient) -> None:
    eid = new_establishment(client)

    assert client.get(f"/establishments/{eid}/weights").json() == Weights().model_dump()

    updated = client.put(f"/establishments/{eid}/weights", json={"teacher_day": 0})

    assert updated.json()["teacher_day"] == 0
    assert client.get(f"/establishments/{eid}/weights").json()["teacher_day"] == 0


def test_openapi_has_tags_and_problem_schema(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    tags = {t["name"] for t in spec["tags"]}
    assert {"teachers", "rooms", "groups", "subjects", "lessons", "instance"} <= tags
    assert "Problem" in spec["components"]["schemas"]
    create_teacher = spec["paths"]["/establishments/{establishment_id}/teachers"]["post"]
    assert "409" in create_teacher["responses"]
