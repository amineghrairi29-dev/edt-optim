"""Room side of the two-phase solve.

Phase 1 (slots) chooses (lesson, day, start) without rooms. ``add_room_capacity`` makes
sure every slot keeps enough rooms, exactly:

For a session, the compatible rooms are those of the lesson's one resolved room kind
(lesson, else subject, else establishment default for its session kind) with a capacity
at least the size of its whole audience. For one kind and one slot these sets are nested
by capacity, so Hall's condition reduces to one inequality per size threshold ``c``:

    #sessions covering the slot, of kind k, with audience size >= c
        <= #rooms of kind k free on that slot with capacity >= c

Exactness needs exactly one room kind per lesson: a lesson accepting several kinds would
break the nesting. Only audience sizes present on the slot are needed as thresholds, and
a threshold whose right-hand side equals the previous one's is implied by it (same bound,
fewer sessions).
When these hold, every slot on its own has a room assignment. Slots are only linked by
multi-period sessions that must keep the same room, so phase 1 is an exact relaxation
when every session lasts one period, and a relaxation otherwise.

Weeks: the inequality is written for each week of the cycle, a weekly session counting in
both weeks and a fortnightly one in its own. A weekly session keeps one room in both weeks
(it is one entry of the timetable); a fortnightly session of week A and one of week B may
share a room. Per-week Hall stays exact: give each weekly session the smallest free room
that holds it, largest sessions first. With nested room sets this uses, for every
threshold at once, as few rooms of at least that capacity as possible, so what is left
satisfies Hall's condition in each week for the fortnightly sessions (checked by a
brute-force test and by random instances, see the tests).

Phase 2 (``assign_rooms``) fixes the slots and chooses the rooms with a small CP-SAT
model. It can fail only because of multi-period sessions; the caller then falls back.
"""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from solver.domain import Candidate, Need, compatible_rooms
from solver.models import Day, Instance, RoomKind, TimeSlot, Week
from solver.search import add_at_most_one_each, run_search


def add_room_capacity(
    model: cp_model.CpModel,
    instance: Instance,
    needs: dict[str, Need],
    choices: list[tuple[Candidate, cp_model.IntVar]],
) -> None:
    cycle = instance.cycle
    covering: defaultdict[tuple[RoomKind, Week, Day, int], list[tuple[int, cp_model.IntVar]]] = (
        defaultdict(list)
    )
    for candidate, var in choices:
        need = needs[candidate.lesson_id]
        for week in candidate.weeks(cycle):
            for p in candidate.periods:
                covering[(need.room_kind, week, candidate.day, p)].append((need.size, var))

    for (kind, week, day, period), items in covering.items():
        if week is not cycle[0] and _same(items, covering.get((kind, cycle[0], day, period), [])):
            continue  # same sessions as in the first week: same inequalities
        capacities = [
            room.capacity
            for room in instance.rooms
            if room.kind == kind and TimeSlot(day=day, period=period) not in room.unavailable
        ]
        previous: int | None = None
        for threshold in sorted({size for size, _ in items}):
            available = sum(cap >= threshold for cap in capacities)
            if available == previous:
                continue
            previous = available
            sessions = [var for size, var in items if size >= threshold]
            if len(sessions) > available:
                model.add(cp_model.LinearExpr.sum(sessions) <= available)


def _same(
    items: list[tuple[int, cp_model.IntVar]], others: list[tuple[int, cp_model.IntVar]]
) -> bool:
    return [(size, var.index) for size, var in items] == [(size, var.index) for size, var in others]


@dataclass(frozen=True)
class RoomAssignment:
    rooms: list[str] | None  # room of each placement, None if no assignment was found
    wall_time_s: float


def assign_rooms(
    instance: Instance,
    needs: dict[str, Need],
    placements: list[Candidate],
    *,
    time_limit_s: float,
    seed: int,
    num_workers: int,
) -> RoomAssignment:
    """Give each placed session a compatible room free on all its slots, without overlap.

    One variable per (session, room): a multi-period session keeps one room throughout,
    and a weekly session the same room in both weeks of the cycle.
    """
    cycle = instance.cycle
    model = cp_model.CpModel()
    options: list[list[tuple[str, cp_model.IntVar]]] = []
    occupancy: defaultdict[tuple[str, Week, Day, int], list[cp_model.IntVar]] = defaultdict(list)

    for i, placement in enumerate(placements):
        slots = placement.slots
        session_options: list[tuple[str, cp_model.IntVar]] = []
        for room in compatible_rooms(instance, needs[placement.lesson_id]):
            if any(s in room.unavailable for s in slots):
                continue
            var = model.new_bool_var(f"x[{i},{room.id}]")
            session_options.append((room.id, var))
            for week in placement.weeks(cycle):
                for p in placement.periods:
                    occupancy[(room.id, week, placement.day, p)].append(var)
        model.add_exactly_one(var for _, var in session_options)
        options.append(session_options)

    add_at_most_one_each(model, occupancy.values())

    status, solver = run_search(
        model, time_limit_s=time_limit_s, seed=seed, num_workers=num_workers
    )
    if not status.has_solution:
        return RoomAssignment(rooms=None, wall_time_s=solver.wall_time)
    rooms = [
        next(room_id for room_id, var in session_options if solver.boolean_value(var))
        for session_options in options
    ]
    return RoomAssignment(rooms=rooms, wall_time_s=solver.wall_time)
