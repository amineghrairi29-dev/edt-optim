"""The public link of an establishment (admins): create, regenerate, revoke, QR codes."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from tests.api.conftest import assert_problem, imported
from tests.api.versions_helpers import finished_run, new_draft, new_term, publish


def test_create_regenerate_and_revoke(client: TestClient) -> None:
    eid = imported(client)
    base = f"/establishments/{eid}/public-link"
    body = assert_problem(client.get(base), 404, "not-found")
    assert body["errors"][0]["code"] == "no_public_link"

    first = client.post(base)
    assert first.status_code == 201
    token = first.json()["token"]
    assert len(token) >= 43  # 32 random bytes, URL-safe
    assert first.json()["url"] == f"{get_settings().public_base_url}/p/{token}"
    assert client.get(base).json()["token"] == token

    second = client.post(base).json()["token"]
    assert second != token
    assert client.get(base).json()["token"] == second

    assert client.delete(base).status_code == 204
    assert_problem(client.get(base), 404, "not-found")
    assert_problem(client.delete(base), 404, "not-found")


def test_tokens_differ_between_establishments(client: TestClient) -> None:
    tokens = {
        client.post(f"/establishments/{imported(client)}/public-link").json()["token"]
        for _ in range(3)
    }
    assert len(tokens) == 3


def test_qr_codes(client: TestClient) -> None:
    eid = imported(client)
    base = f"/establishments/{eid}/public-link"
    assert_problem(client.get(f"{base}/qr.svg"), 404, "not-found")  # no link yet
    client.post(base)

    whole = client.get(f"{base}/qr.svg")
    assert whole.status_code == 200
    assert whole.headers["content-type"] == "image/svg+xml"
    assert whole.text.startswith("<svg")
    group = client.get(f"{base}/qr.svg", params={"group_id": "G1"})
    assert group.status_code == 200 and group.text != whole.text
    assert_problem(client.get(f"{base}/qr.svg", params={"group_id": "nope"}), 404, "not-found")


def test_print_the_qr_codes_of_the_published_groups(
    client: TestClient, session: Session, exports_sent: list[tuple[uuid.UUID, dict[str, Any]]]
) -> None:
    eid = imported(client)
    base = f"/establishments/{eid}/public-link"
    assert_problem(client.post(f"{base}/qr-codes", json={}), 404, "not-found")  # no link
    token = client.post(base).json()["token"]
    body = assert_problem(client.post(f"{base}/qr-codes", json={}), 409, "conflict")
    assert body["errors"][0]["code"] == "nothing_published"

    draft = new_draft(
        client, eid, run_id=finished_run(client, session, eid), term_id=new_term(client, eid)
    )
    publish(client, eid, draft["id"], None)
    started = client.post(f"{base}/qr-codes", json={})
    assert started.status_code == 202
    job = started.json()
    assert (job["status"], job["format"], job["pages"]) == ("queued", "pdf", 2)
    assert job["file_name"].startswith("qr-codes-")
    [(export_id, payload)] = exports_sent
    assert str(export_id) == job["id"]
    assert payload["qr"]["establishment"] == "Centre"
    assert payload["qr"]["term"] == "2025-2026 S1"
    url = get_settings().public_base_url
    assert payload["qr"]["sheets"] == [
        {"group": "Groupe 1", "url": f"{url}/p/{token}?g=G1"},
        {"group": "Groupe 2", "url": f"{url}/p/{token}?g=G2"},
    ]
    assert client.get(f"/establishments/{eid}/exports/{job['id']}").json()["status"] == "queued"

    one = client.post(f"{base}/qr-codes", json={"group_ids": ["G2"]}).json()
    assert one["pages"] == 1
    body = assert_problem(
        client.post(f"{base}/qr-codes", json={"group_ids": ["G9"]}), 422, "invalid-data"
    )
    assert body["errors"][0]["id"] == "G9"
