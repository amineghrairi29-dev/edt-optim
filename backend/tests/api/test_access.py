"""Access matrix, built from the route table: every route, every kind of caller.

- anonymous: 401 everywhere but the public routes;
- a member of another establishment: 404 on every route of this one, the same answer as
  for an establishment that does not exist;
- a reader: 403 on every state-changing route but starting an export, and on the admin
  screens (members, invitations); allowed to read everything else, the SSE stream and the
  exports included.

A new route is covered without editing this file; a route without an access dependency
fails ``test_every_route_has_an_access_check``.
"""

import re
import uuid
from typing import Any

import pytest
import redis
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import models as db
from app.main import PUBLIC_ROUTES, ROUTERS
from app.routers.deps import current_session
from app.routers.solves import stream_access
from tests.api.conftest import NewClient, add_member, imported, make_user, sample, sign_in

pytestmark = pytest.mark.redis  # SSE and exports read Redis

ESTABLISHMENT_PREFIX = "/establishments/{establishment_id}"
# State-changing routes a reader may use.
READER_MAY_WRITE = {
    ("POST", "/establishments/{establishment_id}/solves/{run_id}/exports"),
    ("POST", "/establishments/{establishment_id}/versions/{version_id}/exports"),
}
# Reading routes kept for admins.
ADMIN_ONLY_READS = {
    ("GET", "/establishments/{establishment_id}/members"),
    ("GET", "/establishments/{establishment_id}/invitations"),
    ("GET", "/establishments/{establishment_id}/public-link"),
    ("GET", "/establishments/{establishment_id}/public-link/qr.svg"),
    ("GET", "/establishments/{establishment_id}/group-aliases"),
    # The journal of typed sentences (they may name teachers).
    ("GET", "/establishments/{establishment_id}/nlp/interpretations"),
    ("GET", "/establishments/{establishment_id}/nlp/interpretations/{interpretation_id}"),
    ("GET", "/establishments/{establishment_id}/nlp/settings"),
}


def _api_routes(app: FastAPI) -> list[APIRoute]:
    """The app's own routes and those of its routers (FastAPI wraps included routers in a
    private object: ``app.routes`` does not list their routes)."""
    own = [r for r in app.routes if isinstance(r, APIRoute)]
    return own + [r for router in ROUTERS for r in router.routes if isinstance(r, APIRoute)]


def _routes(app: FastAPI) -> list[tuple[str, str]]:
    return sorted(
        (method, route.path) for route in _api_routes(app) for method in route.methods or ()
    )


def test_the_matrix_sees_every_route(app: FastAPI) -> None:
    documented = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }

    assert documented <= set(_routes(app))
    assert len(_establishment_routes(app)) > 40


def _calls(dependant: Dependant) -> set[Any]:
    found = {dependant.call}
    for sub in dependant.dependencies:
        found |= _calls(sub)
    return found


def test_every_route_has_an_access_check(app: FastAPI) -> None:
    unchecked = [
        (method, route.path)
        for route in _api_routes(app)
        for method in route.methods or ()
        if (method, route.path) not in PUBLIC_ROUTES
        and not _calls(route.dependant) & {current_session, stream_access}
    ]

    assert unchecked == []


def _establishment_routes(app: FastAPI) -> list[tuple[str, str]]:
    return [(m, p) for m, p in _routes(app) if p.startswith(ESTABLISHMENT_PREFIX)]


class World:
    """Establishment A (admin, reader) with data and a finished run; B with its admin."""

    def __init__(self, session: Session, client: TestClient, new_client: NewClient) -> None:
        self.a = imported(client)
        self.admin = client
        reader = make_user(session, "reader@a.tn")
        add_member(session, reader, self.a, "reader")
        self.reader = sign_in(new_client(), session, reader)
        self.reader_id = str(reader.id)
        outsider = make_user(session, "admin@b.tn")
        self.outsider = sign_in(new_client(), session, outsider)
        self.anonymous = new_client()
        b = imported(client)  # the superadmin creates B, then hands it over
        add_member(session, outsider, b, "admin")
        run = db.SolveRun(
            establishment_id=uuid.UUID(self.a),
            job_status=db.JobStatus.SUCCEEDED,
            params={"time_limit_s": 10, "seed": 0, "num_workers": 1},
            requested_mode="auto",
            instance_snapshot=sample("mini.json"),
        )
        session.add(run)
        session.commit()
        self.run_id = str(run.id)

    def path(self, template: str, establishment: str | None = None) -> str:
        values = {
            "establishment_id": establishment or self.a,
            "teacher_id": "T1",
            "room_id": "R1",
            "section_id": "G1",
            "group_id": "G1",
            "subgroup_id": "G1-A",
            "subject_id": "MATH",
            "lesson_id": "L1",
            "run_id": self.run_id,
            "export_id": str(uuid.uuid4()),
            "invitation_id": str(uuid.uuid4()),
            "user_id": self.reader_id,
            "term_id": str(uuid.uuid4()),
            "version_id": str(uuid.uuid4()),
            "alias_id": str(uuid.uuid4()),
            "scenario_id": str(uuid.uuid4()),
            "interpretation_id": str(uuid.uuid4()),
        }
        return re.sub(r"\{(\w+)\}", lambda m: values[m.group(1)], template)


@pytest.fixture
def world(
    session: Session, client: TestClient, new_client: NewClient, redis_client: redis.Redis
) -> World:
    return World(session, client, new_client)


def _call(test_client: TestClient, method: str, path: str) -> Any:
    body: dict[str, Any] | None = None if method in ("GET", "DELETE") else {}
    return test_client.request(method, path, json=body)


def test_anonymous_gets_401_everywhere_but_the_public_routes(app: FastAPI, world: World) -> None:
    wrong = {}
    for method, template in _routes(app):
        if (method, template) in PUBLIC_ROUTES:
            continue
        response = _call(world.anonymous, method, world.path(template))
        if response.status_code != 401:
            wrong[f"{method} {template}"] = response.status_code

    assert wrong == {}


def test_a_non_member_gets_the_404_of_an_unknown_establishment(app: FastAPI, world: World) -> None:
    unknown = str(uuid.uuid4())
    wrong = {}
    for method, template in _establishment_routes(app):
        response = _call(world.outsider, method, world.path(template))
        missing = _call(world.outsider, method, world.path(template, unknown))
        expected = missing.json()["detail"].replace(unknown, world.a)
        if response.status_code != 404 or response.json()["detail"] != expected:
            wrong[f"{method} {template}"] = (response.status_code, response.text[:120])

    assert wrong == {}


def test_a_reader_cannot_change_anything(app: FastAPI, world: World) -> None:
    wrong = {}
    for method, template in _establishment_routes(app):
        if method == "GET" and (method, template) not in ADMIN_ONLY_READS:
            continue
        if (method, template) in READER_MAY_WRITE:
            continue
        response = _call(world.reader, method, world.path(template))
        if response.status_code != 403 or response.json()["errors"][0]["code"] != "forbidden_role":
            wrong[f"{method} {template}"] = (response.status_code, response.text[:120])

    assert wrong == {}


def test_a_reader_reads_everything_else(app: FastAPI, world: World) -> None:
    refused = {}
    for method, template in _establishment_routes(app):
        allowed = (method == "GET" and (method, template) not in ADMIN_ONLY_READS) or (
            method,
            template,
        ) in READER_MAY_WRITE
        if not allowed:
            continue
        response = _call(world.reader, method, world.path(template))
        # 404 of a missing sub-entity (an expired export) is fine; never the establishment's.
        if response.status_code in (401, 403) or "establishment" in response.text[:200]:
            refused[f"{method} {template}"] = (response.status_code, response.text[:120])

    assert refused == {}


def test_a_reader_follows_a_run_and_exports_it(world: World) -> None:
    with world.reader.stream(
        "GET", world.path(f"{ESTABLISHMENT_PREFIX}/solves/{{run_id}}/events")
    ) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")

    export = world.reader.post(
        world.path(f"{ESTABLISHMENT_PREFIX}/solves/{{run_id}}/exports"),
        json={"format": "pdf", "view": "group"},
    )
    # The run has no assignments here: refused for that reason, not for the role.
    assert export.json()["errors"][0]["code"] == "no_timetable"


def test_the_sse_stream_checks_the_session_and_the_membership(world: World) -> None:
    path = world.path(f"{ESTABLISHMENT_PREFIX}/solves/{{run_id}}/events")

    assert world.anonymous.get(path).status_code == 401
    assert world.outsider.get(path).status_code == 404


def test_lists_show_only_my_establishments(world: World) -> None:
    mine = world.outsider.get("/establishments").json()

    assert [e["role"] for e in mine] == ["admin"]
    assert world.a not in {e["id"] for e in mine}
    assert [e["id"] for e in world.reader.get("/establishments").json()] == [world.a]


def test_only_a_superadmin_creates_an_establishment(world: World) -> None:
    response = world.outsider.post("/establishments", json={"name": "Mine"})

    assert response.status_code == 403
    assert response.json()["errors"][0]["code"] == "superadmin_required"
