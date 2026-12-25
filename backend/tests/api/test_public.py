"""Public timetable pages: no account, the establishment's token, published versions only."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import models as db
from app.routers.public import get_public_redis, public_today
from solver.models import Instance
from tests.api.conftest import NewClient, imported

START = date(2026, 9, 14)  # a Monday
END = date(2026, 12, 18)
HOLIDAY = date(2026, 10, 26)  # calendar week 7


def instance() -> dict[str, Any]:
    """Section S: G1 (subgroups G1a, G1b) and G2. A lecture for S, a practical for each
    subgroup (G1a's every two weeks, week A), a tutorial for G2."""
    data: dict[str, Any] = {
        "grid": {
            "days": ["MON", "TUE", "WED"],
            "periods": [
                {"start": "08:30", "end": "10:00", "starts_block": True},
                {"start": "10:15", "end": "11:45"},
            ],
        },
        "teachers": [{"id": t, "name": f"Enseignant {t}"} for t in ("T1", "T2", "T3")],
        "sections": [{"id": "S", "name": "Section S"}],
        "groups": [
            {"id": "G1", "name": "Groupe 1", "section_id": "S"},
            {"id": "G2", "name": "Groupe 2", "section_id": "S", "size": 20},
        ],
        "subgroups": [
            {"id": "G1a", "name": "G1 A", "group_id": "G1", "size": 10},
            {"id": "G1b", "name": "G1 B", "group_id": "G1", "size": 10},
        ],
        "rooms": [
            {"id": "R1", "name": "Salle R1", "capacity": 60, "kind": "amphi"},
            {"id": "R2", "name": "Salle R2", "capacity": 30, "kind": "lab_info"},
            {"id": "R3", "name": "Salle R3", "capacity": 30},
        ],
        "subjects": [{"id": "M", "name": "Maths"}, {"id": "P", "name": "Physique"}],
        "lessons": [
            {"id": "LS", "section_id": "S", "subject_id": "M", "teacher_id": "T1",
             "sessions_per_week": 1, "kind": "C"},
            {"id": "LA", "subgroup_id": "G1a", "subject_id": "P", "teacher_id": "T2",
             "sessions_per_week": 0, "fortnightly_sessions": 1, "kind": "TP"},
            {"id": "LB", "subgroup_id": "G1b", "subject_id": "P", "teacher_id": "T3",
             "sessions_per_week": 1, "kind": "TP"},
            {"id": "LG2", "group_id": "G2", "subject_id": "M", "teacher_id": "T2",
             "sessions_per_week": 1},
        ],
    }  # fmt: skip
    Instance.model_validate(data)
    return data


SESSIONS: list[dict[str, Any]] = [
    {"lesson_id": "LS", "session_index": 0, "day": "MON", "start_period": 0, "room_id": "R1"},
    {"lesson_id": "LA", "session_index": 0, "day": "TUE", "start_period": 0, "room_id": "R2",
     "week": "A"},
    {"lesson_id": "LB", "session_index": 0, "day": "TUE", "start_period": 1, "room_id": "R2"},
    {"lesson_id": "LG2", "session_index": 0, "day": "WED", "start_period": 0, "room_id": "R3"},
]  # fmt: skip


class Site:
    def __init__(self, session: Session, client: TestClient, anonymous: TestClient) -> None:
        self.session, self.admin, self.anonymous = session, client, anonymous
        self.eid = imported(client)
        self.token = client.post(f"/establishments/{self.eid}/public-link").json()["token"]
        self.term = db.Term(
            establishment_id=uuid.UUID(self.eid),
            label="2026-2027 S1",
            starts_on=START,
            ends_on=END,
            holiday_weeks=[HOLIDAY],
        )
        session.add(self.term)
        session.flush()
        self.versions: list[db.TimetableVersion] = []

    def version(
        self,
        status: db.VersionStatus,
        sessions: list[dict[str, Any]] = SESSIONS,
        term: db.Term | None = None,
    ) -> db.TimetableVersion:
        term = term or self.term
        published = status is not db.VersionStatus.DRAFT
        version = db.TimetableVersion(
            establishment_id=term.establishment_id,
            term_id=term.id,
            number=len(self.versions) + 1,
            status=status,
            instance_snapshot=instance(),
            score={},
            published_at=datetime.now(UTC) + timedelta(minutes=len(self.versions))
            if published
            else None,
        )
        self.session.add(version)
        self.session.flush()
        self.session.add_all(
            db.VersionAssignment(version_id=version.id, **{"week": None, **s}) for s in sessions
        )
        self.session.commit()
        self.versions.append(version)
        return version

    def republish(self, sessions: list[dict[str, Any]]) -> db.TimetableVersion:
        for v in self.versions:
            if v.status is db.VersionStatus.PUBLISHED:
                v.status = db.VersionStatus.ARCHIVED
        self.session.flush()
        return self.version(db.VersionStatus.PUBLISHED, sessions)

    def get(self, path: str = "", **params: Any) -> Any:
        return self.anonymous.get(f"/public/{self.token}{path}", params=params)


@pytest.fixture
def site(session: Session, client: TestClient, new_client: NewClient) -> Site:
    return Site(session, client, new_client())


@pytest.fixture
def today(app: FastAPI) -> Any:
    def set_today(day: date) -> None:
        app.dependency_overrides[public_today] = lambda: day

    return set_today


def moved(lesson: str, **changes: Any) -> list[dict[str, Any]]:
    return [{**s, **changes} if s["lesson_id"] == lesson else s for s in SESSIONS]


def test_the_index_lists_the_term_and_the_groups(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    response = site.get()
    assert response.status_code == 200
    body = response.json()
    assert body["establishment"] == "Centre"
    assert body["term"] == {
        "label": "2026-2027 S1",
        "starts_on": "2026-09-14",
        "ends_on": "2026-12-18",
        "holiday_weeks": ["2026-10-26"],
    }
    assert body["groups"] == [
        {
            "id": "G1",
            "name": "Groupe 1",
            "subgroups": [{"id": "G1a", "name": "G1 A"}, {"id": "G1b", "name": "G1 B"}],
        },
        {"id": "G2", "name": "Groupe 2", "subgroups": []},
    ]


def test_headers_keep_the_pages_private_and_out_of_search_engines(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    for response in (site.get(), site.get("/groups/G1"), site.get("/groups/nope")):
        assert response.headers["X-Robots-Tag"] == "noindex, nofollow, noarchive"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    page = site.get("/groups/G1")
    assert page.headers["Cache-Control"] == "private, no-cache"
    assert page.headers["ETag"].startswith('"')


def test_whatever_does_not_exist_gets_the_same_404(
    site: Site, client: TestClient, new_client: NewClient
) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    anonymous = new_client()
    # An establishment with a link but nothing published.
    empty = imported(client)
    empty_token = client.post(f"/establishments/{empty}/public-link").json()["token"]
    answers = [
        anonymous.get("/public/not-a-token"),
        anonymous.get(f"/public/{empty_token}"),
        site.get("/groups/nope"),
        site.get("/groups/G1", subgroup="nope"),
        site.get("/groups/G2", subgroup="G1a"),  # another group's subgroup
        site.get("/groups/nope/calendar.ics"),
    ]
    old = site.token
    client.post(f"/establishments/{site.eid}/public-link")  # regenerated
    answers.append(anonymous.get(f"/public/{old}"))
    client.delete(f"/establishments/{site.eid}/public-link")  # revoked
    answers.append(anonymous.get(f"/public/{empty_token}/groups/G1"))
    assert {r.status_code for r in answers} == {404}
    assert len({r.content for r in answers}) == 1


def test_only_the_published_version_is_shown(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    site.version(db.VersionStatus.DRAFT, moved("LG2", day="TUE"))
    sessions = site.get("/groups/G2").json()["sessions"]
    [tutorial] = [s for s in sessions if s["audience"] == "Groupe 2"]
    assert tutorial["day"] == "WED"


def test_nothing_internal_is_shown(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    body = site.get("/groups/G1").json()
    assert set(body) == {
        "establishment",
        "term",
        "published_at",
        "group",
        "subgroup",
        "days",
        "periods",
        "sessions",
        "week",
        "changes",
        "calendar",
    }
    assert set(body["sessions"][0]) == {
        "day",
        "start_period",
        "duration",
        "week",
        "subject",
        "kind",
        "room",
        "teacher",
        "audience",
        "colour",
    }


def test_a_group_and_one_of_its_subgroups(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)

    def subjects(**params: Any) -> list[tuple[str, str]]:
        body = site.get("/groups/G1", **params).json()
        return [(s["audience"], s["subject"]) for s in body["sessions"]]

    assert subjects() == [("Section S", "Maths"), ("G1 A", "Physique"), ("G1 B", "Physique")]
    assert subjects(subgroup="G1b") == [("Section S", "Maths"), ("G1 B", "Physique")]
    page = site.get("/groups/G1", subgroup="G1a").json()
    assert page["subgroup"] == {"id": "G1a", "name": "G1 A"}
    [practical] = [s for s in page["sessions"] if s["subject"] == "Physique"]
    assert (practical["week"], practical["room"], practical["teacher"]) == (
        "A",
        "Salle R2",
        "Enseignant T2",
    )


def test_where_today_falls_in_the_term(site: Site, today: Any) -> None:
    site.version(db.VersionStatus.PUBLISHED)

    def week(day: date) -> dict[str, Any]:
        today(day)
        body: dict[str, Any] = site.get("/groups/G1").json()["week"]
        return body

    # Weeks 1-6 teach (A B A B A B), week 7 is a holiday, week 8 is A again.
    assert week(START - timedelta(days=2))["phase"] == "before"
    teaching = week(START + timedelta(weeks=5, days=1))
    assert teaching["phase"] == "teaching"
    assert teaching["current"] == {"number": 6, "week": "B", "monday": "2026-10-19"}
    assert teaching["next"] == {"number": 7, "week": "A", "monday": "2026-11-02"}
    holiday = week(HOLIDAY + timedelta(days=2))
    assert (holiday["phase"], holiday["current"]) == ("holiday", None)
    assert holiday["next"]["monday"] == "2026-11-02"
    assert week(END + timedelta(days=1))["phase"] == "after"


def test_what_changed_for_a_group_at_the_last_publication(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    assert site.get("/groups/G1").json()["changes"] is None  # first publication

    site.republish(moved("LA", day="WED", start_period=1, room_id="R1"))
    changes = site.get("/groups/G1", subgroup="G1a").json()["changes"]
    [change] = changes["items"]
    assert change["subject"] == "Physique" and change["moved"] and change["room_changed"]
    assert change["before"]["day"] == "TUE" and change["after"]["day"] == "WED"
    assert change["after"]["room"] == "Salle R1"
    assert site.get("/groups/G1", subgroup="G1b").json()["changes"]["items"] == []
    assert site.get("/groups/G2").json()["changes"]["items"] == []


def test_a_new_publication_changes_the_etag(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    first = site.get("/groups/G1")
    etag = first.headers["ETag"]
    again = site.anonymous.get(f"/public/{site.token}/groups/G1", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b""
    assert again.headers["ETag"] == etag
    assert again.headers["X-Robots-Tag"]

    assert site.get("/groups/G1", subgroup="G1a").headers["ETag"] != etag
    site.republish(moved("LS", day="WED"))
    after = site.anonymous.get(f"/public/{site.token}/groups/G1", headers={"If-None-Match": etag})
    assert after.status_code == 200 and after.headers["ETag"] != etag


def test_the_calendar_of_a_subgroup(site: Site) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    response = site.get("/groups/G1/calendar.ics", subgroup="G1a")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    text = response.text
    # 14 calendar weeks, one holiday: 13 teaching weeks. The lecture every week, G1a's
    # practical in the 7 A weeks, never G1b's.
    assert text.count("BEGIN:VEVENT") == 13 + 7
    assert "20261026" not in text and "20261027" not in text  # the holiday week
    assert "Enseignant T3" not in text
    assert "X-WR-CALNAME:Centre · Groupe 1 · G1 A" in text
    etag = response.headers["ETag"]
    again = site.anonymous.get(
        f"/public/{site.token}/groups/G1/calendar.ics",
        params={"subgroup": "G1a"},
        headers={"If-None-Match": etag},
    )
    assert again.status_code == 304


def test_no_calendar_for_a_term_without_dates(site: Site) -> None:
    site.term.ends_on = None
    site.term.holiday_weeks = []
    site.version(db.VersionStatus.PUBLISHED)
    assert site.get("/groups/G1").json()["calendar"] is False
    assert site.get("/groups/G1").json()["week"] is None
    assert site.get("/groups/G1/calendar.ics").status_code == 404


@pytest.mark.redis
def test_a_burst_from_one_campus_ip_passes(site: Site, redis_client: redis.Redis) -> None:
    """Right after a publication, hundreds of students behind one NAT open the page."""
    site.version(db.VersionStatus.PUBLISHED)
    etag = site.get("/groups/G1").headers["ETag"]
    statuses = set()
    for i in range(600):
        if i % 3 == 0:
            statuses.add(site.get().status_code)
        elif i % 3 == 1:
            statuses.add(site.get("/groups/G1", subgroup="G1a").status_code)
        else:
            statuses.add(
                site.anonymous.get(
                    f"/public/{site.token}/groups/G1", headers={"If-None-Match": etag}
                ).status_code
            )
    assert statuses == {200, 304}


@pytest.mark.redis
def test_a_looping_robot_is_stopped(
    site: Site, redis_client: redis.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    monkeypatch.setattr(get_settings(), "public_requests_per_ip", 5)
    statuses = [site.get().status_code for _ in range(7)]
    assert statuses == [200] * 5 + [429] * 2
    blocked = site.get()
    assert 0 < int(blocked.headers["Retry-After"]) <= get_settings().public_window_s
    assert blocked.headers["X-Robots-Tag"]


def test_served_when_the_limiter_is_down(site: Site, app: FastAPI) -> None:
    site.version(db.VersionStatus.PUBLISHED)
    app.dependency_overrides[get_public_redis] = lambda: redis.Redis(
        port=1, socket_connect_timeout=0.2
    )
    assert site.get().status_code == 200
