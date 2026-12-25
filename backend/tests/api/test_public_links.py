"""The public link of an establishment (admins): create, regenerate, revoke, QR codes."""

from fastapi.testclient import TestClient

from app.config import get_settings
from tests.api.conftest import assert_problem, imported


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
