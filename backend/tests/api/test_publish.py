"""Publishing a version: one published per term, admins only, checked again."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import NewClient, add_member, assert_problem, imported, make_user, sign_in
from tests.api.versions_helpers import finished_run, new_draft, new_term, publish


def _setup(client: TestClient, session: Session) -> tuple[str, str, str]:
    eid = imported(client)
    return eid, finished_run(client, session, eid), new_term(client, eid)


def test_publishing_archives_the_previous_version(client: TestClient, session: Session) -> None:
    eid, run_id, term_id = _setup(client, session)
    first = new_draft(client, eid, run_id=run_id, term_id=term_id)
    response = publish(client, eid, first["id"], None)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "published"
    assert response.json()["published_by"] == "Owner" and response.json()["published_at"]

    second = new_draft(client, eid, from_version_id=first["id"])
    assert publish(client, eid, second["id"], first["id"]).json()["status"] == "published"
    statuses = {v["id"]: v["status"] for v in client.get(f"/establishments/{eid}/versions").json()}
    assert statuses == {first["id"]: "archived", second["id"]: "published"}


def test_two_publications_from_the_same_view_only_one_passes(
    client: TestClient, session: Session
) -> None:
    eid, run_id, term_id = _setup(client, session)
    a = new_draft(client, eid, run_id=run_id, term_id=term_id)
    b = new_draft(client, eid, run_id=run_id, term_id=term_id)
    # Both admins saw no published version.
    assert publish(client, eid, a["id"], None).status_code == 200
    body = assert_problem(publish(client, eid, b["id"], None), 409, "conflict")
    assert body["errors"][0] == {
        "code": "published_changed",
        "message": "another version was published in this term meanwhile",
        "entity": "version",
        "id": a["id"],
        "loc": None,
    }
    statuses = {v["id"]: v["status"] for v in client.get(f"/establishments/{eid}/versions").json()}
    assert statuses == {a["id"]: "published", b["id"]: "draft"}


def test_terms_publish_independently(client: TestClient, session: Session) -> None:
    eid, run_id, s1 = _setup(client, session)
    s2 = new_term(client, eid, "S2")
    for term in (s1, s2):
        draft = new_draft(client, eid, run_id=run_id, term_id=term)
        assert publish(client, eid, draft["id"], None).status_code == 200


def test_only_a_draft_is_published(client: TestClient, session: Session) -> None:
    eid, run_id, term_id = _setup(client, session)
    version = new_draft(client, eid, run_id=run_id, term_id=term_id)
    publish(client, eid, version["id"], None)
    body = assert_problem(publish(client, eid, version["id"], version["id"]), 409, "conflict")
    assert body["errors"][0]["code"] == "version_not_draft"


def test_a_version_with_conflicts_is_not_published(client: TestClient, session: Session) -> None:
    eid, run_id, term_id = _setup(client, session)
    draft = new_draft(client, eid, run_id=run_id, term_id=term_id)
    row = session.get_one(db.VersionAssignment, (uuid.UUID(draft["id"]), "L2", 0))
    row.start_period = 0  # on top of L1, same group, same room
    session.commit()
    body = assert_problem(publish(client, eid, draft["id"], None), 409, "conflict")
    assert {e["code"] for e in body["errors"]} >= {"group_conflict", "room_conflict"}
    assert client.get(f"/establishments/{eid}/versions/{draft['id']}").json()["status"] == "draft"


def test_a_reader_does_not_publish(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid, run_id, term_id = _setup(client, session)
    draft = new_draft(client, eid, run_id=run_id, term_id=term_id)
    reader = make_user(session, "reader@centre.tn")
    add_member(session, reader, eid, "reader")
    body = assert_problem(
        publish(sign_in(new_client(), session, reader), eid, draft["id"], None), 403, "forbidden"
    )
    assert body["errors"][0]["code"] == "forbidden_role"


def test_solving_again_leaves_the_published_version_alone(
    client: TestClient, session: Session
) -> None:
    eid, run_id, term_id = _setup(client, session)
    published = new_draft(client, eid, run_id=run_id, term_id=term_id)
    publish(client, eid, published["id"], None)
    base = f"/establishments/{eid}/versions/{published['id']}"
    before = client.get(f"{base}/assignments").json()

    teacher = client.get(f"{base}/instance").json()["teachers"][0]
    renamed = client.patch(
        f"/establishments/{eid}/teachers/{teacher['id']}", json={"name": "Autre"}
    )
    assert renamed.status_code == 200, renamed.text

    new_run = finished_run(client, session, eid)  # a new solve on the changed data
    draft = new_draft(client, eid, run_id=new_run, term_id=term_id)

    assert draft["number"] == 2 and draft["status"] == "draft"
    assert client.get(base).json()["status"] == "published"
    assert client.get(f"{base}/assignments").json() == before
    assert client.get(f"{base}/instance").json()["teachers"][0]["name"] == teacher["name"]
