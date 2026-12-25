"""Terms (semesters)."""

from fastapi.testclient import TestClient

from tests.api.conftest import assert_problem, new_establishment


def test_create_list_and_rename_terms(client: TestClient) -> None:
    eid = new_establishment(client)
    base = f"/establishments/{eid}/terms"
    first = client.post(base, json={"label": " 2025-2026 S1 ", "starts_on": "2025-09-15"})
    second = client.post(base, json={"label": "2025-2026 S2", "starts_on": "2026-02-02"})
    assert first.status_code == second.status_code == 201
    assert first.json()["label"] == "2025-2026 S1"  # trimmed

    assert [t["label"] for t in client.get(base).json()] == ["2025-2026 S2", "2025-2026 S1"]

    renamed = client.patch(f"{base}/{first.json()['id']}", json={"label": "S1", "starts_on": None})
    assert renamed.status_code == 200
    assert (renamed.json()["label"], renamed.json()["starts_on"]) == ("S1", None)


def test_term_labels_are_unique(client: TestClient) -> None:
    eid = new_establishment(client)
    base = f"/establishments/{eid}/terms"
    client.post(base, json={"label": "S1"})
    other = client.post(base, json={"label": "S2"}).json()

    body = assert_problem(client.post(base, json={"label": "S1"}), 409, "conflict")
    assert body["errors"][0]["code"] == "term_label_taken"
    body = assert_problem(
        client.patch(f"{base}/{other['id']}", json={"label": "S1"}), 409, "conflict"
    )
    assert body["errors"][0]["code"] == "term_label_taken"


def test_a_term_needs_a_label(client: TestClient) -> None:
    eid = new_establishment(client)
    assert client.post(f"/establishments/{eid}/terms", json={"label": "  "}).status_code == 422


def test_a_term_of_another_establishment_is_not_found(client: TestClient) -> None:
    a, b = new_establishment(client), new_establishment(client)
    term = client.post(f"/establishments/{a}/terms", json={"label": "S1"}).json()
    assert_problem(
        client.patch(f"/establishments/{b}/terms/{term['id']}", json={"label": "X"}),
        404,
        "not-found",
    )


def test_a_term_calendar_end_and_holiday_weeks(client: TestClient) -> None:
    eid = new_establishment(client)
    base = f"/establishments/{eid}/terms"
    term = client.post(
        base,
        json={
            "label": "S1",
            "starts_on": "2026-09-14",
            "ends_on": "2027-01-15",
            # Any day of a week names it; kept as its Monday, once, in order.
            "holiday_weeks": ["2026-12-30", "2026-10-29", "2026-12-21", "2026-10-26"],
        },
    )
    assert term.status_code == 201
    assert term.json()["ends_on"] == "2027-01-15"
    assert term.json()["holiday_weeks"] == ["2026-10-26", "2026-12-21", "2026-12-28"]

    cleared = client.patch(f"{base}/{term.json()['id']}", json={"holiday_weeks": []})
    assert cleared.json()["holiday_weeks"] == []


def test_a_term_calendar_is_checked(client: TestClient) -> None:
    eid = new_establishment(client)
    base = f"/establishments/{eid}/terms"
    body = assert_problem(
        client.post(base, json={"label": "S1", "starts_on": "2026-09-14", "ends_on": "2026-09-01"}),
        422,
        "invalid-data",
    )
    assert body["errors"][0]["code"] == "term_ends_before_start"

    body = assert_problem(
        client.post(base, json={"label": "S1", "holiday_weeks": ["2026-10-26"]}),
        422,
        "invalid-data",
    )
    assert body["errors"][0]["code"] == "holidays_need_dates"

    term = client.post(
        base, json={"label": "S1", "starts_on": "2026-09-16", "ends_on": "2027-01-15"}
    ).json()
    body = assert_problem(
        client.patch(f"{base}/{term['id']}", json={"holiday_weeks": ["2026-09-14", "2027-01-18"]}),
        422,
        "invalid-data",
    )
    # The first week counts from its Monday (the term starts on a Wednesday).
    assert [(e["code"], e["loc"]) for e in body["errors"]] == [
        ("holiday_outside_term", ["body", "holiday_weeks", 1])
    ]
    body = assert_problem(
        client.patch(f"{base}/{term['id']}", json={"ends_on": "2026-09-01"}),
        422,
        "invalid-data",
    )
    assert body["errors"][0]["code"] == "term_ends_before_start"
    listed = client.get(base)
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["ends_on"] == "2027-01-15"  # nothing written
