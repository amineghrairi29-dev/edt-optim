"""Changes between two versions, through the API."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.api.conftest import assert_problem, imported
from tests.api.versions_helpers import finished_run, new_draft, new_term, publish


def _edit(client: TestClient, eid: str, vid: str, revision: int, **edit: object) -> None:
    response = client.post(
        f"/establishments/{eid}/versions/{vid}/edits", json={**edit, "revision": revision}
    )
    assert response.status_code == 201, response.text


def test_changes_of_a_revision_against_the_published_version(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    first = new_draft(
        client, eid, run_id=finished_run(client, session, eid), term_id=new_term(client, eid)
    )
    base = f"/establishments/{eid}/versions"
    # Nothing published yet: nothing to compare with.
    assert client.get(f"{base}/{first['id']}/diff").json() == {
        "version_id": first["id"],
        "against_id": None,
        "changes": [],
    }
    publish(client, eid, first["id"], None)

    draft = new_draft(client, eid, from_version_id=first["id"])
    _edit(
        client,
        eid,
        draft["id"],
        0,
        kind="move",
        lesson_id="L2",
        session_index=0,
        day="FRI",
        start_period=0,
    )
    _edit(
        client,
        eid,
        draft["id"],
        1,
        kind="teacher",
        lesson_id="L4",
        session_index=0,
        teacher_id="T3",
    )

    body = client.get(f"{base}/{draft['id']}/diff").json()
    assert body["against_id"] == first["id"]
    summary = [
        (c["lesson_id"], c["kind"], c["moved"], c["teacher_changed"]) for c in body["changes"]
    ]
    assert summary == [
        ("L2", "changed", True, False),
        ("L4", "changed", False, True),
        ("L4", "changed", False, True),
    ]
    l2 = body["changes"][0]
    assert (l2["before"]["day"], l2["after"]["day"], l2["group_ids"], l2["teacher_ids"]) == (
        "MON",
        "FRI",
        ["G1"],
        ["T2"],
    )

    by_group = client.get(f"{base}/{draft['id']}/diff", params={"group_id": "G2"}).json()["changes"]
    assert {c["lesson_id"] for c in by_group} == {"L4"}
    by_teacher = client.get(f"{base}/{draft['id']}/diff", params={"teacher_id": "T1"}).json()[
        "changes"
    ]
    assert {c["lesson_id"] for c in by_teacher} == {"L4"}  # T1 loses L4
    assert client.get(f"{base}/{draft['id']}/diff", params={"teacher_id": "T2"}).json()[
        "changes"
    ] == [l2]

    # Once published, it shows the same changes against the publication before it.
    publish(client, eid, draft["id"], first["id"])
    after = client.get(f"{base}/{draft['id']}/diff").json()
    assert after["against_id"] == first["id"] and after["changes"] == body["changes"]
    # And against any version, both ways.
    back = client.get(f"{base}/{first['id']}/diff", params={"against": draft["id"]}).json()
    assert [c["lesson_id"] for c in back["changes"]] == ["L2", "L4", "L4"]


def test_a_bad_reference(client: TestClient, session: Session) -> None:
    eid = imported(client)
    draft = new_draft(
        client, eid, run_id=finished_run(client, session, eid), term_id=new_term(client, eid)
    )
    base = f"/establishments/{eid}/versions/{draft['id']}/diff"
    assert (
        assert_problem(client.get(base, params={"against": "x"}), 422, "invalid-data")["errors"][0][
            "code"
        ]
        == "bad_against"
    )
    assert_problem(
        client.get(base, params={"against": "00000000-0000-0000-0000-000000000000"}),
        404,
        "not-found",
    )
