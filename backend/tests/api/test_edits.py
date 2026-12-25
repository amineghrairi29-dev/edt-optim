"""Manual edits of a draft: checked, guarded by the revision, logged."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from tests.api.conftest import assert_problem, imported
from tests.api.versions_helpers import finished_run, new_draft, new_term, publish


def _draft(client: TestClient, session: Session) -> tuple[str, dict[str, Any]]:
    eid = imported(client)
    room = {"id": "R2", "name": "Salle 2", "capacity": 30}
    assert client.post(f"/establishments/{eid}/rooms", json=room).status_code == 201
    draft = new_draft(
        client, eid, run_id=finished_run(client, session, eid), term_id=new_term(client, eid)
    )
    return eid, draft


def _move(lesson: str, index: int, day: str, start: int, **kw: Any) -> dict[str, Any]:
    return {
        "kind": "move",
        "lesson_id": lesson,
        "session_index": index,
        "day": day,
        "start_period": start,
        **kw,
    }


def _placed(client: TestClient, eid: str, vid: str, lesson: str, index: int) -> dict[str, Any]:
    items = client.get(f"/establishments/{eid}/versions/{vid}/assignments").json()
    found: dict[str, Any] = next(
        a for a in items if (a["lesson_id"], a["session_index"]) == (lesson, index)
    )
    return found


def _logged(session: Session, vid: str) -> list[db.TimetableEdit]:
    return session.query(db.TimetableEdit).filter_by(version_id=uuid.UUID(vid)).all()


def test_preview_shows_the_effect_and_writes_nothing(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    preview = client.post(f"{base}/edits/preview", json=_move("L2", 0, "FRI", 0))
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["allowed"] and body["violations"] == []
    effect = body["effect"]
    assert effect["total_before"] == draft["score_total"]
    assert {c["criterion"] for c in effect["criteria"]} >= {"TEACHER_DAY", "GROUP_GAP"}
    edited = {(a["kind"], a["id"]) for a in effect["audiences"] if a["edited"]}
    assert edited == {("teacher", "T2"), ("group", "G1")}
    assert client.get(base).json()["revision"] == 0
    assert _placed(client, eid, draft["id"], "L2", 0)["day"] == "MON"


def test_preview_of_a_conflicting_edit(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    # Thursday period 1: T2 teaches L5 there, in R1.
    body = client.post(
        f"/establishments/{eid}/versions/{draft['id']}/edits/preview", json=_move("L2", 0, "THU", 1)
    ).json()
    assert not body["allowed"] and body["effect"] is None
    assert {v["code"] for v in body["violations"]} == {"teacher_conflict", "room_conflict"}


def test_an_edit_is_applied_and_logged(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    preview = client.post(f"{base}/edits/preview", json=_move("L2", 0, "FRI", 0)).json()["effect"]
    response = client.post(
        f"{base}/edits",
        json={**_move("L2", 0, "FRI", 0, room_id="R2"), "revision": 0, "reason": "salle libre"},
    )
    assert response.status_code == 201, response.text
    version, edit = response.json()["version"], response.json()["edit"]
    assert version["revision"] == 1
    assert version["score_total"] == preview["total_after"]
    placed = _placed(client, eid, draft["id"], "L2", 0)
    assert (placed["day"], placed["start_period"], placed["room_id"]) == ("FRI", 0, "R2")

    assert edit["kind"] == "move" and edit["revision"] == 1 and edit["user"] == "Owner"
    assert edit["before"] == {
        "lesson_id": "L2",
        "session_index": 0,
        "day": "MON",
        "start_period": 1,
        "room_id": "R1",
        "week": None,
        "teacher_id": "T2",
    }
    assert (edit["after"]["day"], edit["after"]["room_id"]) == ("FRI", "R2")
    assert edit["after_publication"] is False and edit["reason"] == "salle libre"
    assert edit["score_before"]["total"] == draft["score_total"]
    assert edit["score_after"]["total"] == version["score_total"]
    assert set(edit["score_after"]["criteria"]) == {c["criterion"] for c in preview["criteria"]}
    assert client.get(f"{base}/edits").json() == [edit]


def test_two_concurrent_edits_on_one_draft_only_one_passes(
    client: TestClient, session: Session
) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    # Both users read revision 0.
    first = client.post(f"{base}/edits", json={**_move("L2", 0, "FRI", 0), "revision": 0})
    second = client.post(f"{base}/edits", json={**_move("L2", 1, "FRI", 1), "revision": 0})
    assert first.status_code == 201
    assert assert_problem(second, 409, "conflict")["errors"][0]["code"] == "stale_revision"
    assert client.get(base).json()["revision"] == 1
    assert _placed(client, eid, draft["id"], "L2", 1)["day"] == "TUE"  # nothing written
    assert len(_logged(session, draft["id"])) == 1


def test_a_conflicting_edit_writes_nothing(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    body = assert_problem(
        client.post(f"{base}/edits", json={**_move("L2", 0, "THU", 1), "revision": 0}),
        409,
        "conflict",
    )
    assert {e["code"] for e in body["errors"]} == {"teacher_conflict", "room_conflict"}
    assert client.get(base).json()["revision"] == 0
    assert _logged(session, draft["id"]) == []


def test_a_teacher_change_checks_the_new_teacher(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    to_t3 = {
        "kind": "teacher",
        "lesson_id": "L1",
        "session_index": 0,
        "teacher_id": "T3",
        "revision": 0,
    }
    body = assert_problem(client.post(f"{base}/edits", json=to_t3), 409, "conflict")
    assert {e["code"] for e in body["errors"]} == {"unavailable"}  # T3 is off on Monday morning

    to_t2 = {**to_t3, "teacher_id": "T2"}
    response = client.post(f"{base}/edits", json=to_t2)
    assert response.status_code == 201, response.text
    assert response.json()["edit"]["kind"] == "teacher"
    lesson = next(x for x in client.get(f"{base}/instance").json()["lessons"] if x["id"] == "L1")
    assert lesson["teacher_id"] == "T2"
    live = client.get(f"/establishments/{eid}/lessons/L1").json()
    assert live["teacher_id"] == "T1"  # the establishment's data is untouched


def test_a_room_change(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    edit = {"kind": "room", "lesson_id": "L1", "session_index": 0, "room_id": "R2", "revision": 0}
    assert client.post(f"{base}/edits", json=edit).status_code == 201
    assert _placed(client, eid, draft["id"], "L1", 0)["room_id"] == "R2"
    lab = {**edit, "room_id": "LAB", "revision": 1}  # a lab for a maths lesson
    body = assert_problem(client.post(f"{base}/edits", json=lab), 409, "conflict")
    assert body["errors"][0]["code"] == "room_incompatible"


def test_an_edit_that_names_nothing(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    edit = {"kind": "room", "lesson_id": "L1", "session_index": 0, "room_id": "R9", "revision": 0}
    body = assert_problem(
        client.post(f"/establishments/{eid}/versions/{draft['id']}/edits", json=edit),
        422,
        "invalid-edit",
    )
    assert body["errors"][0]["code"] == "unknown_room"
    assert (
        client.post(
            f"/establishments/{eid}/versions/{draft['id']}/edits",
            json={"kind": "add", "revision": 0},
        ).status_code
        == 422
    )


def test_published_versions_are_not_edited_and_revisions_are_flagged(
    client: TestClient, session: Session
) -> None:
    eid, draft = _draft(client, session)
    publish(client, eid, draft["id"], None)
    edit = {**_move("L2", 0, "FRI", 0), "revision": 0}
    base = f"/establishments/{eid}/versions/{draft['id']}"
    for path, sent in (("edits", edit), ("edits/preview", _move("L2", 0, "FRI", 0))):
        body = assert_problem(client.post(f"{base}/{path}", json=sent), 409, "conflict")
        assert body["errors"][0]["code"] == "version_not_draft"

    revision = new_draft(client, eid, from_version_id=draft["id"])
    response = client.post(f"/establishments/{eid}/versions/{revision['id']}/edits", json=edit)
    assert response.json()["edit"]["after_publication"] is True


def test_the_log_outlives_its_draft(client: TestClient, session: Session) -> None:
    eid, draft = _draft(client, session)
    base = f"/establishments/{eid}/versions/{draft['id']}"
    edit_id = client.post(f"{base}/edits", json={**_move("L2", 0, "FRI", 0), "revision": 0}).json()[
        "edit"
    ]["id"]
    assert client.delete(base).status_code == 204
    session.expire_all()
    row = session.get_one(db.TimetableEdit, uuid.UUID(edit_id))
    assert row.version_id is None and row.kind == "move"
