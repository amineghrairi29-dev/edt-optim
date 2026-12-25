"""The diagnosis of a run without a timetable, stored with it (solver.diagnosis)."""

import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from solver.diagnosis import Cause, Feasible, blocking_changes, prechecks, solver_feasibility
from solver.models import Instance
from solver.result import SolveStatus
from solver.scenario import Change

CHECK_S = 10.0  # one feasibility test
BUDGET_S = 60.0  # all the tests of a scenario: past it, no claim is made


def budgeted(feasible: Feasible, budget_s: float, clock: Any = time.monotonic) -> Feasible:
    """``feasible`` until the budget is spent, then undecided (never a false claim)."""
    deadline = clock() + budget_s

    def check(instance: Instance) -> bool | None:
        return feasible(instance) if clock() < deadline else None

    return check


def diagnosis_data(
    instance: Instance,
    status: SolveStatus,
    scenario: tuple[Mapping[str, Any], Sequence[Change]] | None = None,
    feasible: Feasible | None = None,
) -> dict[str, Any]:
    """Sure counts first; for a scenario, the changes that block it."""
    causes: list[Cause] = []
    if scenario is not None and scenario[1]:
        check = feasible or budgeted(solver_feasibility(CHECK_S), BUDGET_S)
        blocking = blocking_changes(scenario[0], scenario[1], check)
        if blocking is not None:
            causes.append(blocking)
    causes += prechecks(instance)
    data = [{**asdict(c), "code": c.code.value, "changes": list(c.changes)} for c in causes]
    return {"proved": status is SolveStatus.INFEASIBLE, "causes": data[:3]}
