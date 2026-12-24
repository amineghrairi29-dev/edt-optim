"""Seeded random instances built around a planted solution.

A valid timetable is built first (sessions placed in free, compatible slots without any
conflict), then the lessons and unavailabilities are derived from it. Every generated
instance is therefore feasible by construction, and the planted timetable is a witness.
"""

import random
from dataclasses import dataclass
from datetime import time
from typing import Any

from solver.models import Day, Instance, Week
from solver.result import Assignment
from tests.builders import ALL_SOFT

_WEEK = list(Day)


@dataclass(frozen=True)
class PlantedCase:
    instance: Instance
    solution: tuple[Assignment, ...]


@dataclass
class _Session:
    day: Day
    start: int
    room_id: str
    week: Week | None = None  # None: weekly (held in both weeks); A or B: fortnightly


def _minutes_to_time(minutes: int) -> str:
    return time(minutes // 60, minutes % 60).strftime("%H:%M")


def _make_grid(rng: random.Random) -> tuple[dict[str, Any], list[list[int]]]:
    days = _WEEK[: rng.randint(4, 6)]
    block_sizes = [rng.randint(2, 3) for _ in range(2)]
    periods: list[dict[str, Any]] = []
    blocks: list[list[int]] = []
    minute = 8 * 60
    for size in block_sizes:
        blocks.append([])
        for i in range(size):
            blocks[-1].append(len(periods))
            periods.append(
                {
                    "start": _minutes_to_time(minute),
                    "end": _minutes_to_time(minute + 60),
                    "starts_block": i == 0,
                }
            )
            minute += 75
        minute += 45  # lunch break on top of the usual gap
    return {"days": [d.value for d in days], "periods": periods}, blocks


def planted_case(seed: int) -> PlantedCase:
    rng = random.Random(seed)
    grid, blocks = _make_grid(rng)
    days = [Day(d) for d in grid["days"]]
    n_periods = len(grid["periods"])
    all_slots = [(d, p) for d in days for p in range(n_periods)]

    rooms: list[dict[str, Any]] = [
        {"id": f"R{i}", "name": f"Salle {i}", "capacity": 30} for i in range(rng.randint(1, 2))
    ]
    has_lab = rng.random() < 0.6
    if has_lab:
        rooms.append({"id": "LAB", "name": "Labo", "capacity": 24, "kind": "lab"})

    subjects: list[dict[str, Any]] = [
        {"id": f"S{i}", "name": f"Matière {i}"} for i in range(rng.randint(2, 4))
    ]
    if has_lab:
        subjects.append({"id": "SLAB", "name": "TP", "room_kind": "lab"})

    teachers: list[dict[str, Any]] = [
        {"id": f"T{i}", "name": f"Enseignant {i}"} for i in range(rng.randint(2, 4))
    ]
    groups: list[dict[str, Any]] = [
        {"id": f"G{i}", "name": f"Groupe {i}", "size": rng.randint(10, 24)}
        for i in range(rng.randint(2, 4))
    ]

    busy: set[tuple[str, Day, int]] = set()  # (resource id, day, period)
    lessons: list[dict[str, Any]] = []
    placed: dict[str, list[_Session]] = {}

    for group in groups:
        for subject in rng.sample(subjects, k=rng.randint(1, len(subjects))):
            teacher = rng.choice(teachers)
            kind = subject.get("room_kind", "standard")
            compatible = [r["id"] for r in rooms if r.get("kind", "standard") == kind]
            duration = rng.choice([1, 1, 2])
            target = rng.randint(1, 3)
            starts = [b[i] for b in blocks for i in range(len(b) - duration + 1)]
            options = [(d, s, r) for d in days for s in starts for r in compatible]
            rng.shuffle(options)

            sessions: list[_Session] = []
            used_days: set[Day] = set()
            for day, start, room_id in options:
                if len(sessions) == target:
                    break
                covered = range(start, start + duration)
                owners = (teacher["id"], group["id"], room_id)
                if day in used_days or any((o, day, p) in busy for o in owners for p in covered):
                    continue
                busy.update((o, day, p) for o in owners for p in covered)
                used_days.add(day)
                sessions.append(_Session(day, start, room_id))

            if sessions:
                lesson_id = f"L{len(lessons)}"
                lessons.append(
                    {
                        "id": lesson_id,
                        "group_id": group["id"],
                        "subject_id": subject["id"],
                        "teacher_id": teacher["id"],
                        "sessions_per_week": len(sessions),
                        "duration": duration,
                    }
                )
                placed[lesson_id] = sessions

    # Unavailabilities only on slots the planted timetable leaves free for that resource.
    for resource in (*teachers, *groups, *rooms):
        resource["unavailable"] = [
            {"day": d.value, "period": p}
            for d, p in all_slots
            if (resource["id"], d, p) not in busy and rng.random() < 0.25
        ]
    # Avoided slots anywhere else, busy ones included: the planted timetable need not be
    # the best one, so the solver has something to improve.
    for teacher in teachers:
        unavailable = {(s["day"], s["period"]) for s in teacher["unavailable"]}
        teacher["avoid"] = [
            {"day": d.value, "period": p}
            for d, p in all_slots
            if (d.value, p) not in unavailable and rng.random() < 0.15
        ]

    instance = Instance.model_validate(
        {
            "grid": grid,
            "teachers": teachers,
            "rooms": rooms,
            "sections": [{"id": g["id"], "name": g["name"]} for g in groups],
            "groups": [{**g, "section_id": g["id"]} for g in groups],
            "subjects": subjects,
            "lessons": lessons,
            # Every criterion on, those off by default too (no random draw involved).
            "weights": ALL_SOFT.model_dump(),
        }
    )
    solution = tuple(
        Assignment(
            lesson_id=lesson_id,
            session_index=i,
            day=s.day,
            start_period=s.start,
            room_id=s.room_id,
        )
        for lesson_id, sessions in placed.items()
        for i, s in enumerate(sorted(sessions, key=lambda s: (_WEEK.index(s.day), s.start)))
    )
    return PlantedCase(instance=instance, solution=solution)


def _place(
    busy: set[tuple[str, Week, Day, int]],
    used: set[tuple[Week, Day]],
    sessions: list[_Session],
    owners: tuple[str, ...],
    duration: int,
    week: Week | None,
    day: Day,
    start: int,
    room_id: str,
) -> None:
    """Add the session if its owners are free in its weeks and the lesson has none that
    day in those weeks."""
    weeks = tuple(Week) if week is None else (week,)
    keys = [(o, w, day, p) for o in owners for w in weeks for p in range(start, start + duration)]
    if any((w, day) in used for w in weeks) or any(k in busy for k in keys):
        return
    busy.update(keys)
    used.update((w, day) for w in weeks)
    sessions.append(_Session(day, start, room_id, week))


# --- nested audiences ---------------------------------------------------------------------

_LEVEL_OF_KIND = {"C": "section", "TD": "group", "CI": "group", "TP": "subgroup"}
_ROOM_OF_KIND = {"C": "amphi", "TD": "standard", "CI": "standard", "TP": "lab_info"}


def nested_case(seed: int, *, max_duration: int = 2, fortnightly: bool = False) -> PlantedCase:
    """Planted instance with sections, groups split or not into subgroups, and lessons of
    every session kind at every level (some with their own room kind).

    With ``fortnightly``, lessons also get fortnightly sessions (some only those), placed
    in week A or B. Without it, the random draws, hence the instances, are unchanged."""
    rng = random.Random(seed)
    grid, blocks = _make_grid(rng)
    days = [Day(d) for d in grid["days"]]
    n_periods = len(grid["periods"])
    all_slots = [(d, p) for d in days for p in range(n_periods)]

    sections: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []
    subgroups: list[dict[str, Any]] = []
    atoms_of: dict[str, list[str]] = {}  # section, group or subgroup id -> atom ids
    for s in range(rng.randint(1, 2)):
        section_id = f"SEC{s}"
        sections.append({"id": section_id, "name": f"Section {s}"})
        atoms_of[section_id] = []
        for g in range(rng.randint(1, 3)):
            group_id = f"G{s}{g}"
            group: dict[str, Any] = {"id": group_id, "name": f"Groupe {s}{g}"}
            group["section_id"] = section_id
            if rng.random() < 0.5:
                atoms_of[group_id] = []
                for half in "AB":
                    sub_id = f"{group_id}{half}"
                    subgroups.append(
                        {
                            "id": sub_id,
                            "name": half,
                            "group_id": group_id,
                            "size": rng.randint(8, 14),
                        }
                    )
                    atoms_of[sub_id] = [sub_id]
                    atoms_of[group_id].append(sub_id)
            else:
                group["size"] = rng.randint(10, 24)
                atoms_of[group_id] = [group_id]
            groups.append(group)
            atoms_of[section_id] += atoms_of[group_id]
    size_of = {g["id"]: g["size"] for g in groups if "size" in g} | {
        s["id"]: s["size"] for s in subgroups
    }

    rooms: list[dict[str, Any]] = [
        {"id": "AMPHI", "name": "Amphi", "capacity": 150, "kind": "amphi"},
        *({"id": f"R{i}", "name": f"Salle {i}", "capacity": 50} for i in range(rng.randint(1, 2))),
        *(
            {"id": f"LAB{i}", "name": f"Labo {i}", "capacity": 25, "kind": "lab_info"}
            for i in range(rng.randint(1, 2))
        ),
    ]
    subjects: list[dict[str, Any]] = [
        {"id": f"S{i}", "name": f"Matière {i}"} for i in range(rng.randint(2, 3))
    ]
    teachers: list[dict[str, Any]] = [
        {"id": f"T{i}", "name": f"Enseignant {i}"} for i in range(rng.randint(3, 5))
    ]

    # Audiences of each level: sections; groups; subgroups, or groups without subgroups.
    by_level = {
        "section": [s["id"] for s in sections],
        "group": [g["id"] for g in groups],
        "subgroup": [s["id"] for s in subgroups] + [g["id"] for g in groups if "size" in g],
    }

    # (teacher, room or atom id, week, day, period); a weekly session fills both weeks
    busy: set[tuple[str, Week, Day, int]] = set()
    lessons: list[dict[str, Any]] = []
    placed: dict[str, list[_Session]] = {}
    for _ in range(rng.randint(6, 12)):
        kind = rng.choice(["C", "C", "TD", "TD", "TP", "CI"])
        target = rng.choice(by_level[_LEVEL_OF_KIND[kind]])
        own_kind = None
        room_kind = _ROOM_OF_KIND[kind]
        if kind == "C" and len(atoms_of[target]) == 1 and rng.random() < 0.5:
            own_kind = room_kind = "standard"  # a lecture of a one-group section, in a room
        size = sum(size_of[a] for a in atoms_of[target])
        compatible = [
            r["id"]
            for r in rooms
            if r.get("kind", "standard") == room_kind and r["capacity"] >= size
        ]
        teacher = rng.choice(teachers)
        duration = rng.randint(1, max_duration)
        wanted = rng.randint(1, 2)
        starts = [b[i] for b in blocks for i in range(len(b) - duration + 1)]
        options = [(d, s, r) for d in days for s in starts for r in compatible]
        rng.shuffle(options)
        wanted_q = 0
        if fortnightly:
            wanted_q = rng.choice([0, 0, 1])
            if not any(ls.get("fortnightly_sessions") for ls in lessons):
                wanted_q = 1  # at least one fortnightly lesson
            if wanted_q and rng.random() < 0.4:
                wanted = 0  # fortnightly sessions only

        owners = (teacher["id"], *atoms_of[target])
        sessions: list[_Session] = []
        used: set[tuple[Week, Day]] = set()

        for day, start, room_id in options:
            if len(sessions) == wanted:
                break
            _place(busy, used, sessions, (*owners, room_id), duration, None, day, start, room_id)
        weekly = len(sessions)
        if wanted_q:
            options_q = [
                (w, d, s, r) for w in Week for d in days for s in starts for r in compatible
            ]
            rng.shuffle(options_q)
            for week, day, start, room_id in options_q:
                if len(sessions) - weekly == wanted_q:
                    break
                _place(
                    busy, used, sessions, (*owners, room_id), duration, week, day, start, room_id
                )
        if not sessions:
            continue
        lesson_id = f"L{len(lessons)}"
        is_subgroup = any(s["id"] == target for s in subgroups)
        field = {
            "section": "section_id",
            "group": "group_id",
            "subgroup": "subgroup_id" if is_subgroup else "group_id",  # unsplit group
        }[_LEVEL_OF_KIND[kind]]
        lessons.append(
            {
                "id": lesson_id,
                field: target,
                "subject_id": rng.choice(subjects)["id"],
                "teacher_id": teacher["id"],
                "kind": kind,
                "sessions_per_week": weekly,
                **({"fortnightly_sessions": len(sessions) - weekly} if fortnightly else {}),
                "duration": duration,
                **({"room_kind": own_kind} if own_kind else {}),
            }
        )
        placed[lesson_id] = sessions

    def free(owner: str, d: Day, p: int) -> bool:
        return all((owner, w, d, p) not in busy for w in Week)

    # Unavailabilities only where every atom below the node is free.
    for node in (*sections, *groups, *subgroups):
        node["unavailable"] = [
            {"day": d.value, "period": p}
            for d, p in all_slots
            if all(free(a, d, p) for a in atoms_of[node["id"]]) and rng.random() < 0.15
        ]
    for resource in (*teachers, *rooms):
        resource["unavailable"] = [
            {"day": d.value, "period": p}
            for d, p in all_slots
            if free(resource["id"], d, p) and rng.random() < 0.2
        ]
    for teacher in teachers:
        off = {(s["day"], s["period"]) for s in teacher["unavailable"]}
        teacher["avoid"] = [
            {"day": d.value, "period": p}
            for d, p in all_slots
            if (d.value, p) not in off and rng.random() < 0.15
        ]

    instance = Instance.model_validate(
        {
            "grid": grid,
            "teachers": teachers,
            "rooms": rooms,
            "sections": sections,
            "groups": groups,
            "subgroups": subgroups,
            "subjects": subjects,
            "lessons": lessons,
        }
    )
    solution = tuple(
        Assignment(
            lesson_id=lesson_id,
            session_index=i,
            day=s.day,
            start_period=s.start,
            room_id=s.room_id,
            week=s.week,
        )
        for lesson_id, sessions in placed.items()
        for i, s in enumerate(
            sorted(
                sessions,
                key=lambda s: (s.week is not None, s.week or "", _WEEK.index(s.day), s.start),
            )
        )
    )
    return PlantedCase(instance=instance, solution=solution)
