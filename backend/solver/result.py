"""Solver output models. No dependency on OR-Tools."""

from enum import StrEnum

from pydantic import Field, NonNegativeFloat, NonNegativeInt

from solver.models import Day, FrozenModel, Id


class SolveStatus(StrEnum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"

    @property
    def has_solution(self) -> bool:
        return self in (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


class Assignment(FrozenModel):
    """One placed session: lesson ``lesson_id``, its ``session_index``-th session of the week."""

    lesson_id: Id
    session_index: NonNegativeInt
    day: Day
    start_period: NonNegativeInt
    room_id: Id


class ModelStats(FrozenModel):
    num_variables: NonNegativeInt
    num_constraints: NonNegativeInt


class SolveResult(FrozenModel):
    status: SolveStatus
    assignments: tuple[Assignment, ...] = Field(default=())
    solve_time_s: NonNegativeFloat
    stats: ModelStats
