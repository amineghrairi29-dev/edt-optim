"""How much of the heavy tests to run.

Heavy tests (random instances, brute force, equality of the two-phase and direct optima)
are marked ``slow``. On every push they run on a first share of their cases; with
``EDT_FULL_TESTS=1`` (nightly workflow, or locally) they run on all of them:

    EDT_FULL_TESTS=1 pytest -m slow

No case is ever removed: a case left out of the quick share still runs every night.
"""

import os
from collections.abc import Iterable

FULL = os.environ.get("EDT_FULL_TESTS") == "1"


def seeds(full: Iterable[int], quick: int | Iterable[int]) -> list[int]:
    """Every seed of ``full`` in a full run; else the first ``quick`` ones, or exactly the
    ``quick`` seeds given."""
    every = list(full)
    if FULL:
        return every
    if isinstance(quick, int):
        return every[:quick]
    chosen = list(quick)
    assert set(chosen) <= set(every), "quick seeds are a subset of the full ones"
    return chosen


def iterations(full: int, quick: int) -> int:
    return full if FULL else quick
