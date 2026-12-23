"""Realistic, seeded instance shaped like a Tunisian public university institution (size "U").

Shape, from an analysis of a real published timetable (orders of magnitude only; every
name here is generic, nothing comes from a real person):

- Grid Monday to Saturday, 6 periods of 1h30 in two blocks of three; Saturday afternoon
  is closed to students (unavailability of every section).
- Licence (3 years, 3 tracks): 61 groups in 23 sections, 7 units each. A section
  ("L1 Gestion 2") shares its lectures (C) in a lecture hall; each group has its
  tutorials (TD); computing groups are split in subgroups A / B for practicals (TP) in a
  computer lab. Lectures of a
  one-group section are held in a classroom (room kind set on the lesson). A few
  integrated courses (CI); business English tutorials of the third year go to the
  language lab (room kind of the subject for TD).
- Master: 24 one-group sections, sessions in 3-hour blocks (two periods), lectures in a
  classroom (room kind of the subject for C), a few workshops in a computer lab.
- Rooms: 10 lecture halls, 21 classrooms, 8 computer labs, 1 language lab.
- About 150 teachers, each with one or two subject families; about a quarter part-time,
  coming on 2 to 4 days only.

Feasibility by construction, as in ``bench.realistic``: a timetable is planted first,
lessons keep the sessions that could be placed, unavailabilities are drawn only on slots
the planted timetable leaves free.
"""

import random
from dataclasses import dataclass, field
from typing import Any

from bench.realistic import GeneratedCase, GenerationStats
from solver.models import Day, Instance
from solver.result import Assignment

_DAYS = [Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI, Day.SAT]
_PERIODS = [
    {"start": "08:00", "end": "09:30", "starts_block": True},
    {"start": "09:40", "end": "11:10", "starts_block": False},
    {"start": "11:10", "end": "12:40", "starts_block": False},
    {"start": "13:25", "end": "14:55", "starts_block": True},
    {"start": "14:55", "end": "16:25", "starts_block": False},
    {"start": "16:30", "end": "18:00", "starts_block": False},
]
_BLOCKS = [[0, 1, 2], [3, 4, 5]]
_CLOSED = {(Day.SAT, p) for p in (3, 4, 5)}  # Saturday afternoon

# (track, year, number of sections, groups per section, split for practicals)
_LICENCE: list[tuple[str, int, int, int, bool]] = [
    ("INFO", 1, 2, 3, True),
    ("INFO", 2, 1, 4, True),
    ("INFO", 3, 2, 2, True),  # two specialties
    ("GEST", 1, 3, 4, False),
    ("GEST", 2, 3, 3, False),  # two management sections, one accounting section
    ("GEST", 3, 1, 3, False),
    ("GEST", 3, 4, 2, False),  # four specialties
    ("ECO", 1, 2, 4, False),
    ("ECO", 2, 2, 2, False),
    ("ECO", 3, 3, 1, False),  # three specialties, one group each
]
_MASTERS = 24
_TRACK_NAMES = {"INFO": "Informatique de gestion", "GEST": "Gestion", "ECO": "Économie"}

# Subject families (teacher specialties) by track.
_FAMILIES = {
    "INFO": ["algo", "prog", "bdd", "si", "math", "gestion", "langue"],
    "GEST": ["compta", "finance", "management", "marketing", "droit", "math", "langue"],
    "ECO": ["eco", "stat", "math", "finance", "droit", "langue"],
    "MASTER": ["finance", "management", "eco", "si", "compta", "marketing"],
}

_STARTS = {d: [b[i] for b in _BLOCKS for i in range(len(b) - d + 1)] for d in (1, 2)}


@dataclass
class _Teacher:
    id: str
    families: list[str]
    capacity: int  # periods per week
    days: list[Day]
    part_time: bool
    load: int = 0


@dataclass
class _Lesson:
    id: str
    audience: tuple[str, str]  # (field, id): ("section_id", "L1G-1"), ...
    atoms: list[str]
    size: int
    subject: str
    family: str
    kind: str
    room_kind: str  # resolved, for planting
    own_room_kind: str | None  # set on the lesson
    sessions: int
    duration: int
    teacher: _Teacher | None = None
    planted: list[tuple[Day, int, str]] = field(default_factory=list)


def generate(seed: int) -> GeneratedCase:
    rng = random.Random(seed)
    sections: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []
    subgroups: list[dict[str, Any]] = []
    subjects: dict[str, dict[str, Any]] = {}
    lessons: list[_Lesson] = []

    def subject(sid: str, name: str, **extra: Any) -> str:
        subjects.setdefault(sid, {"id": sid, "name": name, **extra})
        return sid

    def add(
        audience: tuple[str, str],
        atoms: list[str],
        size: int,
        sid: str,
        family: str,
        kind: str,
        room_kind: str,
        sessions: int,
        duration: int = 1,
        own_room_kind: str | None = None,
    ) -> None:
        lessons.append(
            _Lesson(
                id=f"{audience[1]}-{sid}-{kind}",
                audience=audience,
                atoms=atoms,
                size=size,
                subject=sid,
                family=family,
                kind=kind,
                room_kind=room_kind,
                own_room_kind=own_room_kind,
                sessions=sessions,
                duration=duration,
            )
        )

    # --- licence ---------------------------------------------------------------------
    counters: dict[tuple[str, int], int] = {}
    for track, year, n_sections, n_groups, split in _LICENCE:
        families = _FAMILIES[track]
        # Curriculum of this track and year: 7 units (ECUE), each with its family.
        units = [
            (f"{track}{year}-U{u + 1}", families[(u + year) % len(families)]) for u in range(7)
        ]
        for _ in range(n_sections):
            counters[(track, year)] = counters.get((track, year), 0) + 1
            number = counters[(track, year)]
            section_id = f"L{year}{track}-{number}"
            sections.append({"id": section_id, "name": f"L{year} {_TRACK_NAMES[track]} {number}"})
            section_atoms: list[str] = []
            group_atoms: dict[str, list[str]] = {}
            sizes: dict[str, int] = {}
            for g in range(n_groups):
                group_id = f"{section_id}-G{g + 1}"
                group: dict[str, Any] = {
                    "id": group_id,
                    "name": f"Groupe {g + 1}",
                    "section_id": section_id,
                }
                size = rng.randint(24, 34)
                if split:
                    half = size // 2
                    for name, part in (("A", half), ("B", size - half)):
                        sub_id = f"{group_id}{name}"
                        subgroups.append(
                            {"id": sub_id, "name": name, "group_id": group_id, "size": part}
                        )
                        group_atoms.setdefault(group_id, []).append(sub_id)
                        sizes[sub_id] = part
                else:
                    group["size"] = size
                    group_atoms[group_id] = [group_id]
                    sizes[group_id] = size
                groups.append(group)
                section_atoms += group_atoms[group_id]
            section_size = sum(sizes[a] for a in section_atoms)
            one_group = n_groups == 1

            for u, (sid, family) in enumerate(units):
                subject(sid, f"Unité {u + 1} ({_TRACK_NAMES[track]}, L{year})")
                # Lectures: in a lecture hall, or a classroom for a one-group section.
                add(
                    ("section_id", section_id),
                    section_atoms,
                    section_size,
                    sid,
                    family,
                    "C",
                    "standard" if one_group else "amphi",
                    sessions=2 if u < 5 else 1,
                    own_room_kind="standard" if one_group else None,
                )
                if u >= 5:
                    continue
                for group_id, atoms in group_atoms.items():
                    size = sum(sizes[a] for a in atoms)
                    if u == 3 and track == "GEST" and year == 2:
                        add(("group_id", group_id), atoms, size, sid, family, "CI", "standard", 1)
                    elif split and u in (1, 2):
                        for atom in atoms:  # practicals per subgroup, in a lab
                            add(
                                ("subgroup_id", atom),
                                [atom],
                                sizes[atom],
                                sid,
                                family,
                                "TP",
                                "lab_info",
                                1,
                            )
                    else:
                        add(("group_id", group_id), atoms, size, sid, family, "TD", "standard", 1)
            if year == 1 and not split:  # office software, per group, in a lab
                sid = subject(f"BUR{track}", "Bureautique")
                for group_id, atoms in group_atoms.items():
                    size = sum(sizes[a] for a in atoms)
                    add(("group_id", group_id), atoms, size, sid, "si", "TP", "lab_info", 1)
            if year == 3:  # business English, in the language lab
                sid = subject("ANGAFF", "Anglais des affaires", room_kinds={"TD": "lab_lang"})
                for group_id, atoms in group_atoms.items():
                    size = sum(sizes[a] for a in atoms)
                    add(("group_id", group_id), atoms, size, sid, "langue", "TD", "lab_lang", 1)

    # --- masters ---------------------------------------------------------------------
    for m in range(_MASTERS):
        kind_name = "Pro" if m < 16 else "Recherche"
        year = 1 + m % 2
        section_id = f"M{year}-{m // 2 + 1:02d}"
        group_id = f"{section_id}-G1"
        size = rng.randint(14, 26)
        sections.append({"id": section_id, "name": f"M{year} {kind_name} {m // 2 + 1}"})
        groups.append({"id": group_id, "name": "Groupe 1", "section_id": section_id, "size": size})
        families = _FAMILIES["MASTER"]
        for u in range(rng.randint(5, 6)):
            family = families[(m + u) % len(families)]
            sid = subject(
                f"M{m // 2 + 1:02d}{year}-U{u + 1}",
                f"Master {m // 2 + 1}, unité {u + 1}",
                room_kinds={"C": "standard"},
            )
            add(
                ("section_id", section_id),
                [group_id],
                size,
                sid,
                family,
                "C",
                "standard",
                1,
                duration=2,
            )
        if m % 6 == 0:  # a workshop in a computer lab
            sid = subject(f"M{m // 2 + 1:02d}{year}-AT", "Atelier")
            add(
                ("group_id", group_id), [group_id], size, sid, "si", "TP", "lab_info", 1, duration=2
            )

    rooms = _rooms(rng)
    teachers = _teachers(rng, lessons)

    # --- planted timetable -------------------------------------------------------------
    busy: set[tuple[str, Day, int]] = set()
    dropped = 0
    order = sorted(
        lessons,
        key=lambda ls: (-ls.duration, ls.room_kind == "standard", -ls.size, rng.random()),
    )
    for lesson in order:
        _plant(rng, lesson, rooms, busy)
        dropped += lesson.sessions - len(lesson.planted)
    kept = [ls for ls in lessons if ls.planted]

    for section in sections:
        section["unavailable"] = [
            {"day": d.value, "period": p} for d, p in sorted(_CLOSED, key=lambda s: s[1])
        ]
    data: dict[str, Any] = {
        "grid": {"days": [d.value for d in _DAYS], "periods": _PERIODS},
        "teachers": _teacher_rows(rng, teachers, busy),
        "rooms": [{**room, "unavailable": _sparse(rng, room["id"], busy, 0.02)} for room in rooms],
        "sections": sections,
        "groups": groups,
        "subgroups": subgroups,
        "subjects": list(subjects.values()),
        "lessons": [
            {
                "id": ls.id,
                ls.audience[0]: ls.audience[1],
                "subject_id": ls.subject,
                "teacher_id": ls.teacher.id if ls.teacher else "",
                "kind": ls.kind,
                **({"room_kind": ls.own_room_kind} if ls.own_room_kind else {}),
                "sessions_per_week": len(ls.planted),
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
            sorted(ls.planted, key=lambda s: (week.index(s[0]), s[1]))
        )
    )
    n_slots = len(_DAYS) * len(_PERIODS)
    stats = GenerationStats(
        sessions=len(solution),
        periods=sum(ls.sessions_per_week * ls.duration for ls in instance.lessons),
        dropped_sessions=dropped,
        teacher_unavailable_pct=100
        * sum(len(t.unavailable) for t in instance.teachers)
        / (n_slots * len(teachers)),
        avoid_pct=100 * sum(len(t.avoid) for t in instance.teachers) / (n_slots * len(teachers)),
    )
    return GeneratedCase(instance=instance, solution=solution, stats=stats)


def _rooms(rng: random.Random) -> list[dict[str, Any]]:
    halls = [180, 180, 160, 150, 140, 140, 120, 120, 100, 100]
    rooms: list[dict[str, Any]] = [
        {"id": f"AMPHI{i + 1:02d}", "name": f"Amphi {i + 1:02d}", "capacity": cap, "kind": "amphi"}
        for i, cap in enumerate(halls)
    ]
    rooms += [
        {
            "id": f"S{i + 1:02d}",
            "name": f"Salle {i + 1:02d}",
            "capacity": rng.choice([36, 40, 40, 45]),
        }
        for i in range(21)
    ]
    rooms += [
        {
            "id": f"TP{i + 1:02d}",
            "name": f"Salle TP {i + 1:02d}",
            "capacity": rng.choice([20, 24, 26]),
            "kind": "lab_info",
        }
        for i in range(8)
    ]
    rooms.append({"id": "LABLANG", "name": "Labo de langues", "capacity": 36, "kind": "lab_lang"})
    return rooms


def _teachers(rng: random.Random, lessons: list[_Lesson]) -> list[_Teacher]:
    """Teachers follow the demand of each family; lessons go to the specialist with the most
    spare capacity (biggest lessons first)."""
    demand: dict[str, int] = {}
    for ls in lessons:
        demand[ls.family] = demand.get(ls.family, 0) + ls.sessions * ls.duration
    teachers: list[_Teacher] = []
    for family, need in sorted(demand.items()):
        covered = 0
        while covered < need * 1.15:  # some slack, as in a real staff
            part_time = rng.random() < 0.25
            capacity = rng.randint(3, 5) if part_time else rng.randint(7, 10)
            others = [f for f in demand if f != family]
            families = [family] + ([rng.choice(others)] if rng.random() < 0.3 else [])
            days = sorted(rng.sample(_DAYS, k=rng.randint(2, 4)), key=_DAYS.index)
            teachers.append(
                _Teacher(
                    id=f"T{len(teachers) + 1:03d}",
                    families=families,
                    capacity=capacity,
                    days=days if part_time else list(_DAYS),
                    part_time=part_time,
                )
            )
            covered += capacity
    for lesson in sorted(lessons, key=lambda ls: -ls.sessions * ls.duration):
        need = lesson.sessions * lesson.duration
        pool = [t for t in teachers if lesson.family in t.families]
        roomy = [t for t in pool if t.capacity - t.load >= need]
        teacher = max(roomy or pool, key=lambda t: t.capacity - t.load)
        teacher.load += need
        lesson.teacher = teacher
    return teachers


def _plant(
    rng: random.Random,
    lesson: _Lesson,
    rooms: list[dict[str, Any]],
    busy: set[tuple[str, Day, int]],
) -> None:
    assert lesson.teacher is not None
    teacher = lesson.teacher
    compatible = [
        r["id"]
        for r in rooms
        if r.get("kind", "standard") == lesson.room_kind and r["capacity"] >= lesson.size
    ]
    options = [
        (day, start, room)
        for day in teacher.days
        for start in _STARTS[lesson.duration]
        for room in compatible
    ]
    rng.shuffle(options)
    used_days: set[Day] = set()
    for day, start, room in options:
        if len(lesson.planted) == lesson.sessions:
            break
        covered = range(start, start + lesson.duration)
        owners = (teacher.id, room, *lesson.atoms)
        if (
            day in used_days
            or any((day, p) in _CLOSED for p in covered)
            or any((o, day, p) in busy for o in owners for p in covered)
        ):
            continue
        busy.update((o, day, p) for o in owners for p in covered)
        used_days.add(day)
        lesson.planted.append((day, start, room))


def _teacher_rows(
    rng: random.Random, teachers: list[_Teacher], busy: set[tuple[str, Day, int]]
) -> list[dict[str, Any]]:
    rows = []
    for t in teachers:
        unavailable: list[tuple[Day, int]] = []
        for day in _DAYS:
            free = [p for p in range(len(_PERIODS)) if (t.id, day, p) not in busy]
            if t.part_time and day not in t.days:
                unavailable += [(day, p) for p in free]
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


def _sparse(
    rng: random.Random, res_id: str, busy: set[tuple[str, Day, int]], rate: float
) -> list[dict[str, Any]]:
    return [
        {"day": day.value, "period": p}
        for day in _DAYS
        for p in range(len(_PERIODS))
        if (res_id, day, p) not in busy and (day, p) not in _CLOSED and rng.random() < rate
    ]
