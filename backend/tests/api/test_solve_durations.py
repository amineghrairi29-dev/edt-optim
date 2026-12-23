"""Durations offered by the "Générer" screen, by instance size."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings, get_settings
from tests.api.conftest import imported, new_establishment


def _durations(client: TestClient, eid: str) -> dict[str, object]:
    response = client.get(f"/establishments/{eid}/solves/durations")
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_small_instance_gets_the_short_durations(client: TestClient) -> None:
    assert _durations(client, imported(client, "mini.json")) == {
        "sessions": 10,
        "large": False,
        "durations": [30, 60, 120],
        "default": 60,
    }
    assert _durations(client, new_establishment(client))["sessions"] == 0


def test_large_instance_gets_the_long_durations(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "solve_large_sessions", 10)  # mini.json: 10 sessions

    body = _durations(client, imported(client, "mini.json"))

    assert (body["large"], body["durations"], body["default"]) == (True, [60, 300, 600], 300)


def test_default_must_be_offered_and_within_the_limit() -> None:
    with pytest.raises(ValidationError, match="default duration"):
        Settings(solve_default_large=120)
    with pytest.raises(ValidationError, match="outside"):
        Settings(solve_durations_large=(60, 300, 900), solve_default_large=300)
    assert Settings().solve_durations(499)[1] == 60
    assert Settings().solve_durations(500) == ((60, 300, 600), 300)
