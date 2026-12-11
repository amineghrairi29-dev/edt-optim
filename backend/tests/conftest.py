import json
from pathlib import Path
from typing import Any

import pytest

from solver.models import Instance

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"


@pytest.fixture
def mini_data() -> dict[str, Any]:
    """Raw content of mini.json, fresh for each test so it can be mutated."""
    data: dict[str, Any] = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    return data


@pytest.fixture
def mini_instance(mini_data: dict[str, Any]) -> Instance:
    return Instance.model_validate(mini_data)
