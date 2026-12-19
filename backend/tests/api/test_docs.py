"""Interactive API documentation: served in development, off in production (API_DOCS)."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

DOC_PATHS = ["/docs", "/redoc", "/openapi.json"]


@pytest.mark.parametrize("path", DOC_PATHS)
def test_served_by_default(path: str) -> None:
    with TestClient(create_app(Settings(api_docs=True))) as client:
        assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", [*DOC_PATHS, "/docs/oauth2-redirect"])
def test_absent_when_turned_off(path: str) -> None:
    with TestClient(create_app(Settings(api_docs=False))) as client:
        assert client.get(path).status_code == 404


def test_the_root_no_longer_points_to_the_docs_when_turned_off() -> None:
    with TestClient(create_app(Settings(api_docs=False))) as client:
        assert client.get("/", follow_redirects=False).status_code == 404


def test_the_environment_variable_turns_them_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_DOCS", "false")

    assert Settings().api_docs is False


def test_the_schema_is_still_built_for_the_frontend_types() -> None:
    """`npm run api:schema` calls app.openapi(), which does not depend on the route."""
    app = create_app(Settings(api_docs=False))

    assert "/health" in app.openapi()["paths"]
