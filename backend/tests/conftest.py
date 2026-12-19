import json
import os
from pathlib import Path
from typing import Any

import pytest

from solver.models import Instance

# Cheap Argon2 in tests (set before the settings are first read): ~1 ms per hash.
os.environ.setdefault("ARGON2_TIME_COST", "1")
os.environ.setdefault("ARGON2_MEMORY_KIB", "8")
os.environ.setdefault("ARGON2_PARALLELISM", "1")

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"


@pytest.fixture
def mini_data() -> dict[str, Any]:
    """Raw content of mini.json, fresh for each test so it can be mutated."""
    data: dict[str, Any] = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    return data


@pytest.fixture
def mini_instance(mini_data: dict[str, Any]) -> Instance:
    return Instance.model_validate(mini_data)
