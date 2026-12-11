"""Room side of the two-phase solve.

Phase 1 (slots) chooses (lesson, day, start) without rooms. ``add_room_capacity`` makes
sure every slot keeps enough rooms, exactly:

For a session, the compatible rooms are those of the subject's kind with a capacity at
least the group size. For one kind and one slot these sets are nested by capacity, so
Hall's condition reduces to one inequality per size threshold ``c``:

    #sessions covering the slot, of kind k, with group size >= c
        <= #rooms of kind k free on that slot with capacity >= c

Only group sizes present on the slot are needed as thresholds, and a threshold whose
right-hand side equals the previous one's is implied by it (same bound, fewer sessions).
When these hold, every slot on its own has a room assignment. Slots are only linked by
multi-period sessions that must keep the same room, so phase 1 is an exact relaxation
when every session lasts one period, and a relaxation otherwise.

Phase 2 (``assign_rooms``) fixes the slots and chooses the rooms with a small CP-SAT
model. It can fail only because of multi-period sessions; the caller then falls back.
"""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from solver.domain import Candidate, compatible_rooms
from solver.models import Day, Instance, RoomKind, TimeSlot
from solver.search import run_search


def add_room_capacity(
    model: cp_model.CpModel,
    instance: Instance,
    choices: list[tuple[Candidate, cp_model.IntVar]],
) -> None:
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    sizes = {group.id: group.size for group in instance.groups}
    kinds = {subject.id: subject.room_kind for subject in instance.subjects}

    covering: defaultdict[tuple[RoomKind, Day, int], list[tuple[int, cp_model.IntVar]]] = (
        defaultdict(list)
    )
    for candidate, var in choices:
        lesson = lessons[candidate.lesson_id]
        size = sizes[lesson.group_id]
        for p in candidate.periods:
            covering[(kinds[lesson.subject_id], candidate.day, p)].append((size, var))

    for (kind, day, period), items in covering.items():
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


@dataclass(frozen=True)
class RoomAssignment:
    rooms: list[str] | None  # room of each placement, None if no assignment was found
    wall_time_s: float


def assign_rooms(
    instance: Instance,
    placements: list[Candidate],
    *,
    time_limit_s: float,
    seed: int,
    num_workers: int,
) -> RoomAssignment:
    """Give each placed session a compatible room free on all its slots, without overlap.

    One variable per (session, room): a multi-period session keeps one room throughout.
    """
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    model = cp_model.CpModel()
    options: list[list[tuple[str, cp_model.IntVar]]] = []
    occupancy: defaultdict[tuple[str, Day, int], list[cp_model.IntVar]] = defaultdict(list)

    for i, placement in enumerate(placements):
        slots = placement.slots
        session_options: list[tuple[str, cp_model.IntVar]] = []
        for room in compatible_rooms(instance, lessons[placement.lesson_id]):
            if any(s in room.unavailable for s in slots):
                continue
            var = model.new_bool_var(f"x[{i},{room.id}]")
            session_options.append((room.id, var))
            for p in placement.periods:
                occupancy[(room.id, placement.day, p)].append(var)
        model.add_exactly_one(var for _, var in session_options)
        options.append(session_options)

    for slot_vars in occupancy.values():
        if len(slot_vars) > 1:
            model.add_at_most_one(slot_vars)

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
