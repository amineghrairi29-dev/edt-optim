"""Manual edits of a draft timetable: apply one, check it, measure its effect.

Three kinds: move a session (day, start, week for a fortnightly session, and room if
needed), change its room, change the teacher of its lesson (every session: the teacher
belongs to the lesson in the solver's model, so the edit changes the version's copy of the
Instance). Hard constraints are never repaired afterwards: an edit that adds a violation of
``verify()`` is refused. Its effect on the score is measured by the independent ``score()``.
"""

from collections import defaultdict
from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

from solver.models import Day, Id, Instance, Lesson, Week
from solver.result import Assignment, Criterion, ScoreReport
from solver.score import score
from solver.verify import Violation, verify


class EditKind(StrEnum):
    MOVE = "move"
    ROOM = "room"
    TEACHER = "teacher"


_FIELDS: dict[EditKind, tuple[set[str], set[str]]] = {  # required, allowed
    EditKind.MOVE: ({"day", "start_period"}, {"day", "start_period", "week", "room_id"}),
    EditKind.ROOM: ({"room_id"}, {"room_id"}),
    EditKind.TEACHER: ({"teacher_id"}, {"teacher_id"}),
}


class Edit(BaseModel):
    """One edit of one session. ``move`` keeps the week of a fortnightly session unless
    ``week`` is given, and its room unless ``room_id`` is given."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: EditKind
    lesson_id: Id
    session_index: NonNegativeInt
    day: Day | None = None
    start_period: NonNegativeInt | None = None
    week: Week | None = None
    room_id: Id | None = None
    teacher_id: Id | None = None

    @model_validator(mode="after")
    def _fields_of_kind(self) -> Self:
        required, allowed = _FIELDS[self.kind]
        given = {
            f
            for f in ("day", "start_period", "week", "room_id", "teacher_id")
            if getattr(self, f) is not None
        }
        if missing := sorted(required - given):
            raise ValueError(f"{self.kind.value}: missing {', '.join(missing)}")
        if extra := sorted(given - allowed):
            raise ValueError(f"{self.kind.value}: unexpected {', '.join(extra)}")
        return self


class EditError(Exception):
    """An edit that cannot apply: ``code`` is what the interface translates."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Applied(BaseModel):
    """The timetable after an edit, and the session before / after (for the log)."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    instance: Instance
    assignments: list[Assignment]
    before: dict[str, Any]
    after: dict[str, Any]


def apply_edit(instance: Instance, assignments: Sequence[Assignment], edit: Edit) -> Applied:
    """Apply ``edit`` (``EditError`` if it names nothing or changes nothing). No check of
    the hard constraints here: see ``new_violations``."""
    key = (edit.lesson_id, edit.session_index)
    current = next((a for a in assignments if (a.lesson_id, a.session_index) == key), None)
    if current is None:
        raise EditError(
            "unknown_session",
            f"session {edit.lesson_id}#{edit.session_index} is not in this version",
        )
    lesson = next(x for x in instance.lessons if x.id == edit.lesson_id)
    before = {**current.model_dump(mode="json"), "teacher_id": lesson.teacher_id}

    if edit.kind is EditKind.TEACHER:
        assert edit.teacher_id is not None
        if edit.teacher_id not in {t.id for t in instance.teachers}:
            raise EditError("unknown_teacher", f"teacher '{edit.teacher_id}' does not exist")
        if edit.teacher_id == lesson.teacher_id:
            raise EditError("no_change", "the lesson already has this teacher")
        lessons = tuple(
            x.model_copy(update={"teacher_id": edit.teacher_id}) if x.id == lesson.id else x
            for x in instance.lessons
        )
        instance = instance.model_copy(update={"lessons": lessons})
        after = {**before, "teacher_id": edit.teacher_id}
        return Applied(instance=instance, assignments=list(assignments), before=before, after=after)

    update: dict[str, Any] = {}
    if edit.room_id is not None:
        if edit.room_id not in {r.id for r in instance.rooms}:
            raise EditError("unknown_room", f"room '{edit.room_id}' does not exist")
        update["room_id"] = edit.room_id
    if edit.kind is EditKind.MOVE:
        update |= {"day": edit.day, "start_period": edit.start_period}
        if edit.week is not None:
            if current.week is None:
                raise EditError(
                    "not_fortnightly", "only a session held every other week has a week"
                )
            update["week"] = edit.week
    moved = current.model_copy(update=update)
    if moved == current:
        raise EditError("no_change", "the session is already there")
    after = {**moved.model_dump(mode="json"), "teacher_id": lesson.teacher_id}
    new = [moved if (a.lesson_id, a.session_index) == key else a for a in assignments]
    return Applied(instance=instance, assignments=new, before=before, after=after)


def new_violations(
    instance: Instance,
    assignments: Sequence[Assignment],
    applied: Applied,
) -> list[Violation]:
    """Hard-constraint violations the edit adds (those already there, if any, are not
    its doing)."""
    already = {v.message for v in verify(instance, assignments)}
    return [v for v in verify(applied.instance, applied.assignments) if v.message not in already]


def score_summary(report: ScoreReport) -> dict[str, Any]:
    """What the log keeps of a score: total and penalty per criterion."""
    return {
        "total": report.total,
        "weeks": report.weeks,
        "criteria": {c.criterion.value: c.penalty for c in report.criteria},
    }


AudienceKind = Literal["teacher", "section", "group", "subgroup"]


class CriterionDelta(BaseModel):
    criterion: Criterion
    weight: int
    count_before: int
    count_after: int
    penalty_before: int
    penalty_after: int


class AudienceDelta(BaseModel):
    """A teacher or a student audience: its penalty points before and after."""

    kind: AudienceKind
    id: str
    name: str
    penalty_before: int
    penalty_after: int
    edited: bool = Field(description="The edited lesson's own audience or teacher")


class Effect(BaseModel):
    weeks: int
    total_before: int
    total_after: int
    criteria: list[CriterionDelta]
    audiences: list[AudienceDelta]


def effect(
    instance: Instance,
    report: ScoreReport,
    applied: Applied,
    lesson_id: str,
) -> tuple[ScoreReport, Effect]:
    """The score after the edit, and the change per criterion and per audience: those
    whose penalty changes, plus the edited lesson's audience and teachers."""
    after = score(applied.instance, applied.assignments)
    by_criterion = {c.criterion: c for c in report.criteria}
    criteria = []
    for c in after.criteria:
        was = by_criterion.get(c.criterion)
        criteria.append(
            CriterionDelta(
                criterion=c.criterion,
                weight=c.weight,
                count_before=was.count if was else 0,
                count_after=c.count,
                penalty_before=was.penalty if was else 0,
                penalty_after=c.penalty,
            )
        )

    edited: set[tuple[AudienceKind, str]] = set()
    for inst in (instance, applied.instance):
        edited |= _audience(next(x for x in inst.lessons if x.id == lesson_id))
    points_before = _points(report, instance)
    points_after = _points(after, applied.instance)
    names = _names(applied.instance)
    keys = edited | {
        k
        for k in points_before.keys() | points_after.keys()
        if points_before.get(k, 0) != points_after.get(k, 0)
    }
    order = {"teacher": 0, "section": 1, "group": 2, "subgroup": 3}
    audiences = [
        AudienceDelta(
            kind=kind,
            id=aid,
            name=names.get((kind, aid), aid),
            penalty_before=points_before.get((kind, aid), 0),
            penalty_after=points_after.get((kind, aid), 0),
            edited=(kind, aid) in edited,
        )
        for kind, aid in sorted(keys, key=lambda k: (order[k[0]], k[1]))
    ]
    return after, Effect(
        weeks=after.weeks,
        total_before=report.total,
        total_after=after.total,
        criteria=criteria,
        audiences=audiences,
    )


def _points(report: ScoreReport, instance: Instance) -> dict[tuple[AudienceKind, str], int]:
    """Penalty points per audience. A penalty of a lesson alone (late slot, Saturday,
    sessions on consecutive days) counts for its teacher and its audience."""
    weight = {c.criterion: c.weight for c in report.criteria}
    lessons = {x.id: x for x in instance.lessons}
    out: dict[tuple[AudienceKind, str], int] = defaultdict(int)
    for p in report.penalties:
        w = weight.get(p.criterion, 0)
        keys: list[tuple[AudienceKind, str]] = []
        if p.teacher_id:
            keys.append(("teacher", p.teacher_id))
        if p.group_id:
            keys.append(("group", p.group_id))
        if p.subgroup_id:
            keys.append(("subgroup", p.subgroup_id))
        if not keys and p.lesson_id in lessons:
            keys = sorted(_audience(lessons[p.lesson_id]))
        for key in keys:
            out[key] += w
    return out


def _audience(lesson: Lesson) -> set[tuple[AudienceKind, str]]:
    """The lesson's teacher and its audience (section, group or subgroup)."""
    out: set[tuple[AudienceKind, str]] = {("teacher", lesson.teacher_id)}
    if lesson.section_id:
        out.add(("section", lesson.section_id))
    if lesson.group_id:
        out.add(("group", lesson.group_id))
    if lesson.subgroup_id:
        out.add(("subgroup", lesson.subgroup_id))
    return out


def _names(instance: Instance) -> dict[tuple[AudienceKind, str], str]:
    names: dict[tuple[AudienceKind, str], str] = {}
    names |= {("teacher", t.id): t.name for t in instance.teachers}
    names |= {("section", s.id): s.name for s in instance.sections}
    names |= {("group", g.id): g.name for g in instance.groups}
    names |= {("subgroup", s.id): s.name for s in instance.subgroups}
    return names
