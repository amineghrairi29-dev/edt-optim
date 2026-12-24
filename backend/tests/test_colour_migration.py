"""The migration that stored the subject colours gives the colours shown before it."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

# backend/ is mounted at /app in the test container, with data/ at /data: go from backend/.
BACKEND = Path(__file__).resolve().parents[1]
LEGACY = json.loads((BACKEND.parent / "data" / "tile-vectors.json").read_text("utf-8"))["legacy"]


def _migration() -> ModuleType:
    [path] = (BACKEND / "alembic" / "versions").glob("*_subject_colour.py")
    spec = importlib.util.spec_from_file_location("subject_colour_migration", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = _migration()


@pytest.mark.parametrize(("value", "expected"), LEGACY["hash"].items())
def test_hash_is_the_former_one(value: str, expected: int) -> None:
    assert MIGRATION._hash_id(value) == expected


@pytest.mark.parametrize("case", LEGACY["assignments"], ids=lambda c: c["name"])
def test_colours_are_the_former_ones(case: dict[str, Any]) -> None:
    """The vectors the screen, the PDF and the Excel export were checked on before."""
    assert MIGRATION.legacy_colours(case["subjects"]) == case["tiles"]


def test_palette_is_the_current_one() -> None:
    from app.export.tiles import PALETTE

    assert list(MIGRATION.PALETTE) == [c.value for c in PALETTE]
