"""Compact builder for tiny hand-made instances used by the soft-constraint tests."""

from collections.abc import Sequence
from typing import Any

from solver.models import Instance, Weights

NO_SOFT = Weights(
    group_gap=0,
    teacher_gap=0,
    teacher_day=0,
    teacher_avoid=0,
    lesson_spread=0,
    late_slot=0,
    saturday=0,
)
# Every criterion on: the defaults, plus the criteria that are off by default.
ALL_SOFT = Weights(late_slot=3, saturday=2)


def only(**weights: int) -> Weights:
    """Weights with every criterion off except the given ones."""
    return NO_SOFT.model_copy(update=weights)


def slots(*pairs: tuple[str, int]) -> list[dict[str, Any]]:
    return [{"day": d, "period": p} for d, p in pairs]


def tiny(
    *,
    lessons: Sequence[tuple[str, str, str, int] | tuple[str, str, str, int, int]],
    days: Sequence[str] = ("MON",),
    blocks: Sequence[int] = (3,),
    teachers: dict[str, dict[str, Any]] | None = None,
    groups: dict[str, dict[str, Any]] | None = None,
    weights: Weights = NO_SOFT,
) -> Instance:
    """Build an instance with one subject and one big room per lesson.

    ``lessons`` items are (id, group, teacher, sessions_per_week[, duration]).
    ``teachers`` / ``groups`` map an id to extra fields (unavailable, avoid); ids used
    by lessons are created automatically. A room per lesson keeps rooms out of the way.
    """
    teachers = dict(teachers or {})
    groups = dict(groups or {})
    for lesson in lessons:
        groups.setdefault(lesson[1], {})
        teachers.setdefault(lesson[2], {})

    periods: list[dict[str, Any]] = []
    for size in blocks:
        for i in range(size):
            hour = 8 + len(periods)
            periods.append(
                {"start": f"{hour:02d}:00", "end": f"{hour:02d}:50", "starts_block": i == 0}
            )

    return Instance.model_validate(
        {
            "grid": {"days": list(days), "periods": periods},
            "teachers": [{"id": t, "name": t, **extra} for t, extra in teachers.items()],
            "sections": [{"id": g, "name": g} for g in groups],
            "groups": [
                {"id": g, "name": g, "section_id": g, "size": 20, **extra}
                for g, extra in groups.items()
            ],
            "rooms": [
                {"id": f"R{i}", "name": f"R{i}", "capacity": 30} for i in range(len(lessons))
            ],
            "subjects": [{"id": "S", "name": "S"}],
            "lessons": [
                {
                    "id": lesson[0],
                    "group_id": lesson[1],
                    "subject_id": "S",
                    "teacher_id": lesson[2],
                    "sessions_per_week": lesson[3],
                    "duration": lesson[4] if len(lesson) > 4 else 1,
                }
                for lesson in lessons
            ],
            "weights": weights.model_dump(),
        }
    )
