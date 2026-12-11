"""Seeded random instances built around a planted solution.

A valid timetable is built first (sessions placed in free, compatible slots without any
conflict), then the lessons and unavailabilities are derived from it. Every generated
instance is therefore feasible by construction, and the planted timetable is a witness.
"""

import random
from dataclasses import dataclass
from datetime import time
from typing import Any

from solver.models import Day, Instance
from solver.result import Assignment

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
            "groups": groups,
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
        )
        for lesson_id, sessions in placed.items()
        for i, s in enumerate(sorted(sessions, key=lambda s: (_WEEK.index(s.day), s.start)))
    )
    return PlantedCase(instance=instance, solution=solution)
