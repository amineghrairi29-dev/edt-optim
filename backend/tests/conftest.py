import json
import os
import random
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from solver.models import Instance

# Cheap Argon2 in tests (set before the settings are first read): ~1 ms per hash.
os.environ.setdefault("ARGON2_TIME_COST", "1")
os.environ.setdefault("ARGON2_MEMORY_KIB", "8")
os.environ.setdefault("ARGON2_PARALLELISM", "1")

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"

# --- order and failure trail ---------------------------------------------------------
# EDT_TEST_SEED=<int> (or "random") shuffles the tests: an order-dependent failure is
# replayed with the seed printed in the header and the summary. Every failure is also
# appended to .pytest_cache/failures.jsonl, which a later --lf run does not erase.

_seed: int | None = None
_order: list[str] = []


def pytest_configure(config: pytest.Config) -> None:
    global _seed
    raw = os.environ.get("EDT_TEST_SEED", "").strip()
    if raw:
        _seed = random.SystemRandom().randrange(10**6) if raw == "random" else int(raw)


def pytest_report_header() -> str:
    return f"test order: shuffled, EDT_TEST_SEED={_seed}" if _seed is not None else ""


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if _seed is not None:
        random.Random(_seed).shuffle(items)
    _order[:] = [item.nodeid for item in items]


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if not report.failed:
        return
    trail = Path(__file__).resolve().parents[1] / ".pytest_cache" / "failures.jsonl"
    trail.parent.mkdir(exist_ok=True)
    position = _order.index(report.nodeid) if report.nodeid in _order else -1
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "test": report.nodeid,
        "when": report.when,
        "seed": _seed,
        "position": position,
        "before": _order[max(0, position - 5) : max(0, position)],
        "duration_s": round(report.duration, 3),
        "error": report.longreprtext[-4000:],
    }
    with trail.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry, ensure_ascii=False) + "\n")


def pytest_terminal_summary(terminalreporter: Any) -> None:
    # Also under -q, which hides the header: the seed replays the order.
    order = f"EDT_TEST_SEED={_seed}" if _seed is not None else "default order"
    failed = terminalreporter.stats.get("failed") or terminalreporter.stats.get("error")
    if failed:
        terminalreporter.write_line(
            f"{order}: failures appended to backend/.pytest_cache/failures.jsonl"
        )
    elif _seed is not None:
        terminalreporter.write_line(f"test order: {order}")


def _no_network(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
    raise RuntimeError(f"no network in tests: {request.method} {request.url.host}")


@pytest.fixture(autouse=True)
def no_outbound_http(monkeypatch: pytest.MonkeyPatch) -> None:
    """A language model is never called for real in tests: httpx's network transport refuses
    (tests give their own transport; FastAPI's test client does not use this one)."""
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _no_network)


@pytest.fixture
def mini_data() -> dict[str, Any]:
    """Raw content of mini.json, fresh for each test so it can be mutated."""
    data: dict[str, Any] = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    return data


@pytest.fixture
def mini_instance(mini_data: dict[str, Any]) -> Instance:
    return Instance.model_validate(mini_data)
