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


class SolveMode(StrEnum):
    """How to solve. AUTO is TWO_PHASE, falling back to DIRECT if no room assignment exists."""

    AUTO = "auto"
    TWO_PHASE = "two_phase"  # slots first (exact room capacity), then rooms
    DIRECT = "direct"  # one model choosing slot and room together


class SolveReason(StrEnum):
    """Why a solve ended early: status UNKNOWN, or stopped on request."""

    TIME_LIMIT = "time_limit"  # no solution found within the time limit
    ROOM_PHASE_FAILED = "room_phase_failed"  # slots found, but no room assignment
    CANCELLED = "cancelled"  # stopped on request (any status: best solution kept)


class Assignment(FrozenModel):
    """One placed session: lesson ``lesson_id``, its ``session_index``-th session of the week."""

    lesson_id: Id
    session_index: NonNegativeInt
    day: Day
    start_period: NonNegativeInt
    room_id: Id


class Criterion(StrEnum):
    GROUP_GAP = "GROUP_GAP"
    TEACHER_GAP = "TEACHER_GAP"
    TEACHER_DAY = "TEACHER_DAY"
    TEACHER_AVOID = "TEACHER_AVOID"
    LESSON_SPREAD = "LESSON_SPREAD"


class SessionRef(FrozenModel):
    """A session of a timetable: the ``session_index``-th session of lesson ``lesson_id``."""

    lesson_id: Id
    session_index: NonNegativeInt


class Penalty(FrozenModel):
    """One penalised unit, with what it refers to (to explain it and show it on a timetable).

    - GROUP_GAP / TEACHER_GAP: ``group_id`` or ``teacher_id``, the free ``day``/``period``,
      and the sessions just before and after the gap. Student gaps are counted per atom:
      ``subgroup_id`` names the subgroup (``group_id`` its group), or is None for a group
      without subgroups;
    - TEACHER_DAY: ``teacher_id``, ``day`` and the teacher's sessions that day;
    - TEACHER_AVOID: ``teacher_id``, the avoided ``day``/``period`` and the session on it;
    - LESSON_SPREAD: ``lesson_id``, the first ``day`` and the sessions of both days.
    """

    criterion: Criterion
    message: str
    teacher_id: Id | None = None
    group_id: Id | None = None
    subgroup_id: Id | None = None
    lesson_id: Id | None = None
    day: Day | None = None
    period: NonNegativeInt | None = None
    sessions: tuple[SessionRef, ...] = ()


class CriterionScore(FrozenModel):
    criterion: Criterion
    weight: NonNegativeInt
    count: NonNegativeInt
    penalty: NonNegativeInt  # weight * count


class ScoreReport(FrozenModel):
    total: NonNegativeInt
    criteria: tuple[CriterionScore, ...]  # only criteria with a weight > 0
    penalties: tuple[Penalty, ...]


class DraftAssignment(FrozenModel):
    """A session of an intermediate solution. ``room_id`` is None during the slot phase."""

    lesson_id: Id
    session_index: NonNegativeInt
    day: Day
    start_period: NonNegativeInt
    room_id: Id | None


class Progress(FrozenModel):
    """An improving solution found during the search.

    Objectives decrease within one ``mode``. After a fallback from TWO_PHASE to DIRECT the
    search starts again, so the objective may go up once; ``elapsed_s`` keeps counting.
    """

    mode: SolveMode
    elapsed_s: NonNegativeFloat
    objective_value: NonNegativeInt
    best_bound: NonNegativeInt
    solution_count: int = Field(ge=1)  # rank of this improving solution
    # Current solution, when snapshots are requested (at most one per interval).
    assignments: tuple[DraftAssignment, ...] | None = None


class ModelStats(FrozenModel):
    num_variables: NonNegativeInt
    num_constraints: NonNegativeInt


class SolveResult(FrozenModel):
    """``objective_value``, ``best_bound`` and ``score`` are set only when a solution exists.

    ``objective_value`` equals ``score.total`` when the status is OPTIMAL, and is greater
    than or equal to it otherwise.

    ``mode`` is the mode that produced the result (never AUTO): DIRECT with
    ``fallback_used`` when AUTO had to fall back. ``reason`` explains an UNKNOWN status,
    or is CANCELLED when the search was stopped on request (best solution kept).
    ``stats`` describe the model that chose the slots.
    """

    status: SolveStatus
    mode: SolveMode
    fallback_used: bool = False
    reason: SolveReason | None = None
    assignments: tuple[Assignment, ...] = Field(default=())
    solve_time_s: NonNegativeFloat
    stats: ModelStats
    objective_value: NonNegativeInt | None = None
    best_bound: NonNegativeInt | None = None
    score: ScoreReport | None = None
