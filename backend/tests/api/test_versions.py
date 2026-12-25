"""Timetable versions: drafts, reading, deletion, access of readers."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import NewClient, add_member, assert_problem, imported, make_user, sign_in
from tests.api.versions_helpers import MINI, finished_run, new_draft, new_term, publish


def test_a_draft_from_a_finished_solve(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id, term_id = finished_run(client, session, eid), new_term(client, eid)
    response = client.post(
        f"/establishments/{eid}/versions", json={"run_id": run_id, "term_id": term_id, "note": "v1"}
    )
    assert response.status_code == 201, response.text
    draft = response.json()
    assert response.headers["location"] == f"/establishments/{eid}/versions/{draft['id']}"
    assert (draft["status"], draft["number"], draft["revision"]) == ("draft", 1, 0)
    assert (draft["source_run_id"], draft["parent_version_id"], draft["note"]) == (
        run_id,
        None,
        "v1",
    )
    assert draft["created_by"] == "Owner" and draft["published_at"] is None
    assert draft["score_total"] == draft["score"]["total"]

    base = f"/establishments/{eid}/versions/{draft['id']}"
    placed = client.get(f"{base}/assignments").json()
    assert [
        (a["lesson_id"], a["session_index"], a["day"], a["start_period"], a["room_id"])
        for a in placed
    ] == MINI
    assert client.get(f"{base}/instance").json()["lessons"][0]["id"] == "L1"
    assert client.get(base).json()["id"] == draft["id"]


def test_numbers_follow_each_other_in_a_term(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id = finished_run(client, session, eid)
    s1, s2 = new_term(client, eid, "S1"), new_term(client, eid, "S2")
    numbers = [new_draft(client, eid, run_id=run_id, term_id=t)["number"] for t in (s1, s1, s2, s1)]
    assert numbers == [1, 2, 1, 3]
    listed = client.get(f"/establishments/{eid}/versions", params={"term_id": s1}).json()
    assert [v["number"] for v in listed] == [3, 2, 1]


def test_a_solve_without_timetable_gives_no_draft(client: TestClient, session: Session) -> None:
    eid = imported(client)
    term_id = new_term(client, eid)
    queued = client.post(f"/establishments/{eid}/solves", json={}).json()
    response = client.post(
        f"/establishments/{eid}/versions", json={"run_id": queued["id"], "term_id": term_id}
    )
    assert assert_problem(response, 409, "conflict")["errors"][0]["code"] == "run_without_timetable"


def test_a_draft_needs_one_source_and_a_term(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id, term_id = finished_run(client, session, eid), new_term(client, eid)
    base = f"/establishments/{eid}/versions"
    assert client.post(base, json={"term_id": term_id}).status_code == 422
    assert client.post(base, json={"run_id": run_id}).status_code == 422
    unknown = client.post(base, json={"run_id": run_id, "term_id": str(uuid.uuid4())})
    assert_problem(unknown, 404, "not-found")


def test_revise_copies_a_version_in_its_term(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id, term_id = finished_run(client, session, eid), new_term(client, eid)
    first = new_draft(client, eid, run_id=run_id, term_id=term_id)
    copy = new_draft(client, eid, from_version_id=first["id"])
    assert (copy["term_id"], copy["number"], copy["parent_version_id"]) == (term_id, 2, first["id"])
    assert copy["source_run_id"] == run_id
    base = f"/establishments/{eid}/versions"
    assert (
        client.get(f"{base}/{copy['id']}/assignments").json()
        == client.get(f"{base}/{first['id']}/assignments").json()
    )


def test_only_a_draft_is_deleted(client: TestClient, session: Session) -> None:
    eid = imported(client)
    run_id, term_id = finished_run(client, session, eid), new_term(client, eid)
    published = new_draft(client, eid, run_id=run_id, term_id=term_id)
    assert publish(client, eid, published["id"], None).status_code == 200
    archived = published
    published = new_draft(client, eid, from_version_id=archived["id"])
    assert publish(client, eid, published["id"], archived["id"]).status_code == 200
    draft = new_draft(client, eid, from_version_id=published["id"])
    base = f"/establishments/{eid}/versions"

    for kept in (archived, published):
        body = assert_problem(client.delete(f"{base}/{kept['id']}"), 409, "conflict")
        assert body["errors"][0]["code"] == "version_not_draft"
        assert client.get(f"{base}/{kept['id']}").status_code == 200
    assert client.delete(f"{base}/{draft['id']}").status_code == 204
    assert_problem(client.get(f"{base}/{draft['id']}"), 404, "not-found")
    assert (
        session.query(db.VersionAssignment).filter_by(version_id=uuid.UUID(draft["id"])).count()
        == 0
    )


def test_readers_see_published_and_archived_versions_only(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid = imported(client)
    run_id, term_id = finished_run(client, session, eid), new_term(client, eid)
    archived = new_draft(client, eid, run_id=run_id, term_id=term_id)
    publish(client, eid, archived["id"], None)
    published = new_draft(client, eid, from_version_id=archived["id"])
    publish(client, eid, published["id"], archived["id"])
    draft = new_draft(client, eid, from_version_id=published["id"])
    reader = make_user(session, "reader@centre.tn")
    add_member(session, reader, eid, "reader")
    as_reader = sign_in(new_client(), session, reader)
    base = f"/establishments/{eid}/versions"

    assert [v["id"] for v in as_reader.get(base).json()] == [published["id"], archived["id"]]
    assert len(client.get(base).json()) == 3
    for path in ("", "/assignments", "/instance"):
        assert_problem(as_reader.get(f"{base}/{draft['id']}{path}"), 404, "not-found")
        assert as_reader.get(f"{base}/{published['id']}{path}").status_code == 200
