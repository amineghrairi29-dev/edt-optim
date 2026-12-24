"""Realistic, seeded instances of a Tunisian private training centre.

Shape of the centre
-------------------
- Grid Monday to Saturday, 4 periods of 1h30 (2 in the morning, 2 in the afternoon).
- Two tracks: "Informatique" groups (many lab sessions, mostly double 3h practicals) and
  "Gestion" groups (general subjects, one office-software practical). Each group follows
  its track's curriculum, with one optional subject added or dropped at random.
- Teachers have one or two specialties. About 75 % are permanent staff (10-14 periods a
  week); the others are part-time ("vacataires", 3-6 periods) who only come on 2-4 days.
- Rooms: standard classrooms and a few lab_info rooms.

Feasibility by construction
---------------------------
A timetable is planted first (hardest sessions first, random free compatible slot), then
the lessons keep the sessions that could be placed, and unavailabilities are drawn only on
slots the planted timetable leaves free for that resource. Avoided slots are drawn anywhere
else, busy slots included, so the planted timetable is a feasible but not optimal witness.
"""

import random
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from solver.models import Day, Instance
from solver.result import Assignment

_DAYS = [Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI, Day.SAT]
_PERIODS = [
    {"start": "08:30", "end": "10:00", "starts_block": True},
    {"start": "10:15", "end": "11:45", "starts_block": False},
    {"start": "13:00", "end": "14:30", "starts_block": True},
    {"start": "14:45", "end": "16:15", "starts_block": False},
]
_STARTS = {1: [0, 1, 2, 3], 2: [0, 2]}  # valid start periods per duration


class Size(StrEnum):
    S = "S"
    M = "M"
    L = "L"
    U = "U"  # nested audiences, public university institution shape: see bench.university
    U_Q = "U-Q"  # the same, with fortnightly sessions and volumes in hours


@dataclass(frozen=True)
class SizeSpec:
    teachers: int
    standard_rooms: int
    lab_rooms: int
    groups: int


SIZES = {
    Size.S: SizeSpec(teachers=8, standard_rooms=5, lab_rooms=1, groups=4),
    Size.M: SizeSpec(teachers=30, standard_rooms=14, lab_rooms=6, groups=15),
    Size.L: SizeSpec(teachers=60, standard_rooms=26, lab_rooms=9, groups=30),
}

# id -> (name, room kind)
_SUBJECTS: dict[str, tuple[str, str]] = {
    "MATH": ("Mathématiques", "standard"),
    "FR": ("Français", "standard"),
    "ANG": ("Anglais", "standard"),
    "AR": ("Arabe", "standard"),
    "COMM": ("Communication", "standard"),
    "GEST": ("Gestion", "standard"),
    "COMPTA": ("Comptabilité", "standard"),
    "ECO": ("Économie", "standard"),
    "DROIT": ("Droit", "standard"),
    "MARK": ("Marketing", "standard"),
    "ALGO": ("Algorithmique", "lab_info"),
    "PROG": ("Programmation", "lab_info"),
    "BDD": ("Bases de données", "lab_info"),
    "RES": ("Réseaux", "lab_info"),
    "WEB": ("Développement web", "lab_info"),
    "BUR": ("Bureautique", "lab_info"),
}

# track -> [(subject, sessions per week, duration)], plus optional extras
_CURRICULA: dict[str, list[tuple[str, int, int]]] = {
    "INFO": [
        ("MATH", 2, 1),
        ("FR", 1, 1),
        ("ANG", 2, 1),
        ("COMM", 1, 1),
        ("ALGO", 1, 2),
        ("PROG", 2, 2),
        ("BDD", 1, 2),
        ("RES", 1, 2),
    ],
    "GEST": [
        ("MATH", 2, 1),
        ("FR", 2, 1),
        ("ANG", 2, 1),
        ("AR", 1, 1),
        ("GEST", 2, 1),
        ("COMPTA", 2, 1),
        ("ECO", 1, 1),
        ("DROIT", 1, 1),
        ("BUR", 1, 2),
    ],
}
_EXTRAS: dict[str, list[tuple[str, int, int]]] = {
    "INFO": [("WEB", 1, 2), ("AR", 1, 1), ("ECO", 1, 1)],
    "GEST": [("MARK", 1, 1), ("COMM", 1, 1)],
}


@dataclass(frozen=True)
class GenerationStats:
    sessions: int
    periods: int  # session periods per week, all groups together
    dropped_sessions: int  # wanted by a curriculum but impossible to plant
    teacher_unavailable_pct: float
    avoid_pct: float


@dataclass(frozen=True)
class GeneratedCase:
    instance: Instance
    solution: tuple[Assignment, ...]
    stats: GenerationStats


@dataclass
class _Teacher:
    id: str
    specialties: list[str]
    capacity: int  # periods per week
    part_time: bool
    days: list[Day]  # days a part-timer may come
    load: int = 0


@dataclass
class _Lesson:
    id: str
    group_id: str
    group_size: int
    subject: str
    sessions: int
    duration: int
    teacher: _Teacher | None = None


def generate(size: Size | str, seed: int) -> GeneratedCase:
    if Size(size) in (Size.U, Size.U_Q):
        from bench import university

        return university.generate(seed, fortnightly=Size(size) is Size.U_Q)
    spec = SIZES[Size(size)]
    rng = random.Random(seed)

    groups = _make_groups(rng, spec)
    lessons = _make_lessons(rng, groups)
    teachers = _make_teachers(rng, spec, lessons)
    _assign_teachers(lessons, teachers)
    rooms = _make_rooms(rng, spec)

    busy: set[tuple[str, Day, int]] = set()
    planted: dict[str, list[tuple[Day, int, str]]] = {}
    dropped = 0
    order = sorted(
        lessons,
        key=lambda ls: (-ls.duration, _SUBJECTS[ls.subject][1] == "standard", rng.random()),
    )
    for lesson in order:
        sessions = _plant(rng, lesson, rooms, busy)
        dropped += lesson.sessions - len(sessions)
        if sessions:
            planted[lesson.id] = sessions
    kept = [ls for ls in lessons if ls.id in planted]

    teacher_rows = _teacher_rows(rng, teachers, busy)
    data: dict[str, Any] = {
        "grid": {"days": [d.value for d in _DAYS], "periods": _PERIODS},
        "teachers": teacher_rows,
        "rooms": [
            {**room, "unavailable": _sparse_unavailable(rng, room["id"], busy, 0.03)}
            for room in rooms
        ],
        # A training centre's group is taught alone: the only group of its section.
        "sections": [{"id": g["id"], "name": g["name"]} for g in groups],
        "groups": [
            {
                "id": g["id"],
                "name": g["name"],
                "section_id": g["id"],
                "size": g["size"],
                "unavailable": _sparse_unavailable(rng, g["id"], busy, 0.02),
            }
            for g in groups
        ],
        "subjects": [
            {"id": sid, "name": name, "room_kind": kind} for sid, (name, kind) in _SUBJECTS.items()
        ],
        "lessons": [
            {
                "id": ls.id,
                "group_id": ls.group_id,
                "subject_id": ls.subject,
                "teacher_id": ls.teacher.id if ls.teacher else "",
                "sessions_per_week": len(planted[ls.id]),
                "duration": ls.duration,
            }
            for ls in kept
        ],
    }
    instance = Instance.model_validate(data)

    week = list(Day)
    solution = tuple(
        Assignment(lesson_id=ls.id, session_index=i, day=day, start_period=start, room_id=room)
        for ls in kept
        for i, (day, start, room) in enumerate(
            sorted(planted[ls.id], key=lambda s: (week.index(s[0]), s[1]))
        )
    )

    n_slots = len(_DAYS) * len(_PERIODS)
    n_unavailable = sum(len(t.unavailable) for t in instance.teachers)
    n_avoid = sum(len(t.avoid) for t in instance.teachers)
    stats = GenerationStats(
        sessions=len(solution),
        periods=sum(ls.sessions_per_week * ls.duration for ls in instance.lessons),
        dropped_sessions=dropped,
        teacher_unavailable_pct=100 * n_unavailable / (n_slots * len(teachers)),
        avoid_pct=100 * n_avoid / (n_slots * len(teachers)),
    )
    return GeneratedCase(instance=instance, solution=solution, stats=stats)


def _make_groups(rng: random.Random, spec: SizeSpec) -> list[dict[str, Any]]:
    n_info = round(spec.groups * 0.45)
    groups = []
    for i in range(spec.groups):
        track = "INFO" if i < n_info else "GEST"
        index = i + 1 if track == "INFO" else i - n_info + 1
        groups.append(
            {
                "id": f"{track}-{index:02d}",
                "name": f"{'Informatique' if track == 'INFO' else 'Gestion'} {index}",
                # practical groups are smaller so they fit in labs
                "size": rng.randint(14, 24) if track == "INFO" else rng.randint(18, 30),
                "track": track,
            }
        )
    return groups


def _make_lessons(rng: random.Random, groups: list[dict[str, Any]]) -> list[_Lesson]:
    lessons: list[_Lesson] = []
    for group in groups:
        curriculum = list(_CURRICULA[group["track"]])
        if rng.random() < 0.6:
            curriculum.append(rng.choice(_EXTRAS[group["track"]]))
        elif rng.random() < 0.3:
            curriculum.remove(rng.choice([c for c in curriculum if c[1] == 1]))
        for subject, sessions, duration in curriculum:
            lessons.append(
                _Lesson(
                    id=f"{group['id']}-{subject}",
                    group_id=group["id"],
                    group_size=group["size"],
                    subject=subject,
                    sessions=sessions,
                    duration=duration,
                )
            )
    return lessons


def _make_teachers(rng: random.Random, spec: SizeSpec, lessons: list[_Lesson]) -> list[_Teacher]:
    """Specialties follow the demand: each new teacher covers the least covered subject."""
    demand: dict[str, int] = {}
    for ls in lessons:
        demand[ls.subject] = demand.get(ls.subject, 0) + ls.sessions * ls.duration
    covered = dict.fromkeys(demand, 0)

    n_part_time = round(spec.teachers * 0.25)
    teachers: list[_Teacher] = []
    for i in range(spec.teachers):
        part_time = i >= spec.teachers - n_part_time
        capacity = rng.randint(3, 6) if part_time else rng.randint(10, 14)
        by_need = sorted(demand, key=lambda s: covered[s] - demand[s])
        specialties = [by_need[0]]
        if not part_time:
            family = _SUBJECTS[by_need[0]][1]
            second = [s for s in by_need[1:] if _SUBJECTS[s][1] == family]
            if second:
                specialties.append(second[0])
        for s in specialties:
            covered[s] += capacity // len(specialties)
        days = sorted(rng.sample(_DAYS, k=rng.randint(2, 4)), key=_DAYS.index)
        teachers.append(
            _Teacher(
                id=f"T{i + 1:02d}",
                specialties=specialties,
                capacity=capacity,
                part_time=part_time,
                days=days if part_time else list(_DAYS),
            )
        )
    return teachers


def _assign_teachers(lessons: list[_Lesson], teachers: list[_Teacher]) -> None:
    """Biggest lessons first, to the specialist with the most spare capacity."""
    for lesson in sorted(lessons, key=lambda ls: -ls.sessions * ls.duration):
        need = lesson.sessions * lesson.duration
        specialists = [t for t in teachers if lesson.subject in t.specialties]
        pool = [t for t in specialists if t.capacity - t.load >= need] or specialists or teachers
        teacher = max(pool, key=lambda t: t.capacity - t.load)
        teacher.load += need
        lesson.teacher = teacher


def _make_rooms(rng: random.Random, spec: SizeSpec) -> list[dict[str, Any]]:
    rooms: list[dict[str, Any]] = [
        {
            "id": f"S{101 + i}",
            "name": f"Salle {101 + i}",
            "capacity": rng.choice([24, 28, 30, 32, 35]),
        }
        for i in range(spec.standard_rooms)
    ]
    rooms += [
        {
            "id": f"LAB{i + 1}",
            "name": f"Labo informatique {i + 1}",
            "capacity": rng.choice([20, 24, 24, 26]),
            "kind": "lab_info",
        }
        for i in range(spec.lab_rooms)
    ]
    return rooms


def _plant(
    rng: random.Random,
    lesson: _Lesson,
    rooms: list[dict[str, Any]],
    busy: set[tuple[str, Day, int]],
) -> list[tuple[Day, int, str]]:
    assert lesson.teacher is not None
    teacher = lesson.teacher
    kind = _SUBJECTS[lesson.subject][1]
    compatible = [
        r["id"]
        for r in rooms
        if r.get("kind", "standard") == kind and r["capacity"] >= lesson.group_size
    ]
    options = [
        (day, start, room)
        for day in teacher.days
        for start in _STARTS[lesson.duration]
        for room in compatible
    ]
    rng.shuffle(options)

    sessions: list[tuple[Day, int, str]] = []
    used_days: set[Day] = set()
    for day, start, room in options:
        if len(sessions) == lesson.sessions:
            break
        covered = range(start, start + lesson.duration)
        owners = (teacher.id, lesson.group_id, room)
        if day in used_days or any((o, day, p) in busy for o in owners for p in covered):
            continue
        busy.update((o, day, p) for o in owners for p in covered)
        used_days.add(day)
        sessions.append((day, start, room))
    return sessions


def _teacher_rows(
    rng: random.Random, teachers: list[_Teacher], busy: set[tuple[str, Day, int]]
) -> list[dict[str, Any]]:
    rows = []
    for t in teachers:
        unavailable: list[tuple[Day, int]] = []
        for day in _DAYS:
            free = [p for p in range(len(_PERIODS)) if (t.id, day, p) not in busy]
            if t.part_time and day not in t.days:
                unavailable += [(day, p) for p in free]  # part-timer never comes that day
            elif not t.part_time:
                unavailable += [(day, p) for p in free if rng.random() < 0.04]
        off = set(unavailable)
        avoid = [
            (day, p)
            for day in _DAYS
            for p in range(len(_PERIODS))
            if (day, p) not in off and rng.random() < 0.10
        ]
        rows.append(
            {
                "id": t.id,
                "name": f"Enseignant {t.id[1:]}",
                "unavailable": [{"day": d.value, "period": p} for d, p in unavailable],
                "avoid": [{"day": d.value, "period": p} for d, p in avoid],
            }
        )
    return rows


def _sparse_unavailable(
    rng: random.Random, res_id: str, busy: set[tuple[str, Day, int]], rate: float
) -> list[dict[str, Any]]:
    return [
        {"day": day.value, "period": p}
        for day in _DAYS
        for p in range(len(_PERIODS))
        if (res_id, day, p) not in busy and rng.random() < rate
    ]
