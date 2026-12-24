"""A solved timetable to export, shared by the export tests."""

import json
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from app.export.labels import Locale, ViewKind
from app.export.model import ExportFormat, ExportInput, ExportRequest
from app.export.tiles import TileName
from solver.cpsat import solve
from solver.models import Day, Instance, Week
from solver.result import Assignment
from tests.conftest import SAMPLES_DIR

GENERATED_AT = datetime(2026, 12, 12, 13, 30, tzinfo=UTC)  # 14:30 in Tunis

# Arabic names, to check shaping and extraction (mini.json is in French).
ARABIC_SUBJECTS = {"MATH": "الرياضيات", "FR": "اللغة الفرنسية", "INFO": "الإعلامية"}
ARABIC_TEACHER = ("T1", "أ. بن صالح")


@lru_cache
def solved(
    sample: str = "mini.json", arabic: bool = False
) -> tuple[Instance, tuple[Assignment, ...]]:
    data: dict[str, Any] = json.loads((SAMPLES_DIR / sample).read_text(encoding="utf-8"))
    if arabic:
        for subject in data["subjects"]:
            subject["name"] = ARABIC_SUBJECTS.get(subject["id"], subject["name"])
        for teacher in data["teachers"]:
            if teacher["id"] == ARABIC_TEACHER[0]:
                teacher["name"] = ARABIC_TEACHER[1]
    instance = Instance.model_validate(data)
    result = solve(instance, time_limit_s=20, seed=1, num_workers=1)
    assert result.assignments
    return instance, tuple(result.assignments)


def export_input(
    view: ViewKind = "group",
    locale: Locale = "fr",
    fmt: ExportFormat = "pdf",
    ids: list[str] | None = None,
    sample: str = "mini.json",
    arabic: bool = False,
    colours: dict[str, TileName] | None = None,
) -> ExportInput:
    instance, assignments = solved(sample, arabic)
    return ExportInput(
        request=ExportRequest(format=fmt, view=view, ids=ids, locale=locale),
        establishment="Institut Ennour",
        instance=instance,
        assignments=list(assignments),
        score=40,
        optimal=True,
        generated_at=GENERATED_AT,
        colours=colours or {},
    )


def alternating_input(locale: Locale = "fr", fmt: ExportFormat = "pdf") -> ExportInput:
    """G1 on Wednesday morning: L3 (Informatique, double) on week A, the second session of
    L1 (Mathématiques) on week B; L1 keeps a weekly session on Monday."""
    data = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    for lesson in data["lessons"]:
        if lesson["id"] == "L1":
            lesson |= {"sessions_per_week": 1, "fortnightly_sessions": 1}
        if lesson["id"] == "L3":
            lesson |= {"sessions_per_week": 0, "fortnightly_sessions": 1}
    instance = Instance.model_validate(data)
    assignments = [
        Assignment(lesson_id="L1", session_index=0, day=Day.MON, start_period=0, room_id="R1"),
        Assignment(
            lesson_id="L1", session_index=1, day=Day.WED, start_period=0, room_id="R1", week=Week.B
        ),
        Assignment(
            lesson_id="L3", session_index=0, day=Day.WED, start_period=0, room_id="LAB", week=Week.A
        ),
    ]
    return ExportInput(
        request=ExportRequest(format=fmt, view="group", ids=["G1"], locale=locale),
        establishment="Institut Ennour",
        instance=instance,
        assignments=assignments,
        score=153,
        weeks=2,
        generated_at=GENERATED_AT,
    )
