"""Changes between two versions of a timetable.

A change is one session: added, removed, or changed (moved to another day, period or week,
another room, another teacher; several at once). The sessions of one lesson are paired by
content, not by number: a new solve may hand the same placements to other session numbers,
which would read as moves. Identical sessions first, then the closest ones.

Each change carries the groups it concerns (before and after: a group, its subgroups, or
every group of a section) and the teachers (old and new), for the views by group and by
teacher.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from solver.models import Day, Instance, Lesson, Week
from solver.result import Assignment
from solver.verify import reach


class ChangeKind(StrEnum):
    ADDED = "added"
    REMOVED = "removed"
    CHANGED = "changed"


class Placement(BaseModel):
    """A session as the users see it."""

    model_config = ConfigDict(frozen=True)

    session_index: int
    day: Day
    start_period: int
    duration: int
    week: Week | None
    room_id: str
    teacher_id: str

    def slot(self) -> tuple[Day, int, Week | None]:
        return (self.day, self.start_period, self.week)

    def same(self, other: Placement) -> bool:
        """Same session for the users (the session number does not matter)."""
        return self.model_dump(exclude={"session_index"}) == other.model_dump(
            exclude={"session_index"}
        )


class Change(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ChangeKind
    lesson_id: str
    subject_id: str
    moved: bool = False
    room_changed: bool = False
    teacher_changed: bool = False
    before: Placement | None = None
    after: Placement | None = None
    group_ids: tuple[str, ...] = ()
    teacher_ids: tuple[str, ...] = ()


def diff(
    old: Instance,
    old_assignments: Iterable[Assignment],
    new: Instance,
    new_assignments: Iterable[Assignment],
) -> list[Change]:
    """Every change from ``old`` to ``new``, by lesson then by time."""
    before = _placements(old, old_assignments)
    after = _placements(new, new_assignments)
    groups_old, groups_new = _groups(old), _groups(new)
    subjects = {x.id: x.subject_id for x in old.lessons} | {x.id: x.subject_id for x in new.lessons}
    changes: list[Change] = []
    for lesson_id in sorted(before.keys() | after.keys()):
        groups = tuple(sorted(groups_old.get(lesson_id, set()) | groups_new.get(lesson_id, set())))
        for was, now in _pair(before.get(lesson_id, []), after.get(lesson_id, [])):
            if was is not None and now is not None and was.same(now):
                continue
            kind = (
                ChangeKind.ADDED
                if was is None
                else ChangeKind.REMOVED
                if now is None
                else ChangeKind.CHANGED
            )
            moved = room_changed = teacher_changed = False
            if was is not None and now is not None:
                moved = was.slot() != now.slot() or was.duration != now.duration
                room_changed = was.room_id != now.room_id
                teacher_changed = was.teacher_id != now.teacher_id
            changes.append(
                Change(
                    kind=kind,
                    lesson_id=lesson_id,
                    subject_id=subjects[lesson_id],
                    moved=moved,
                    room_changed=room_changed,
                    teacher_changed=teacher_changed,
                    before=was,
                    after=now,
                    group_ids=groups,
                    teacher_ids=tuple(sorted({p.teacher_id for p in (was, now) if p is not None})),
                )
            )
    return changes


def for_group(changes: Sequence[Change], group_id: str) -> list[Change]:
    return [c for c in changes if group_id in c.group_ids]


def for_teacher(changes: Sequence[Change], teacher_id: str) -> list[Change]:
    return [c for c in changes if teacher_id in c.teacher_ids]


def lessons_of(instance: Instance, group_id: str, subgroup_id: str | None = None) -> set[str]:
    """The lessons a group attends: its own, its section's and its subgroups'. With a
    subgroup, only those it attends: not the other subgroups' lessons."""
    group_of = {s.id: s.group_id for s in instance.subgroups}
    out: set[str] = set()
    for lesson_id, r in reach(instance).items():
        for kind, node_id in r.atoms:
            if kind == "group":
                hit = node_id == group_id
            else:
                hit = node_id == subgroup_id if subgroup_id else group_of[node_id] == group_id
            if hit:
                out.add(lesson_id)
                break
    return out


def for_audience(
    changes: Sequence[Change],
    old: Instance,
    new: Instance,
    group_id: str,
    subgroup_id: str | None = None,
) -> list[Change]:
    """The changes a group (or one of its subgroups) sees, in either version."""
    lessons = lessons_of(old, group_id, subgroup_id) | lessons_of(new, group_id, subgroup_id)
    return [c for c in changes if c.lesson_id in lessons]


def _placements(
    instance: Instance, assignments: Iterable[Assignment]
) -> dict[str, list[Placement]]:
    lessons: dict[str, Lesson] = {x.id: x for x in instance.lessons}
    out: dict[str, list[Placement]] = defaultdict(list)
    for a in sorted(assignments, key=lambda a: (a.lesson_id, a.session_index)):
        lesson = lessons[a.lesson_id]
        out[a.lesson_id].append(
            Placement(
                session_index=a.session_index,
                day=a.day,
                start_period=a.start_period,
                duration=lesson.duration,
                week=a.week,
                room_id=a.room_id,
                teacher_id=lesson.teacher_id,
            )
        )
    return out


def _groups(instance: Instance) -> dict[str, set[str]]:
    """The groups each lesson concerns."""
    group_of = {s.id: s.group_id for s in instance.subgroups}
    out: dict[str, set[str]] = {}
    for lesson_id, r in reach(instance).items():
        out[lesson_id] = {
            node_id if kind == "group" else group_of[node_id] for kind, node_id in r.atoms
        }
    return out


def _distance(a: Placement, b: Placement) -> int:
    if a.slot() == b.slot():
        return 1  # room or teacher only
    if a.day == b.day:
        return 2
    return 3


def _pair(
    olds: list[Placement], news: list[Placement]
) -> list[tuple[Placement | None, Placement | None]]:
    """Pairs of the same lesson's sessions: identical ones, then the closest (greedy, in
    order: deterministic). The rest are removed or added."""
    olds, news = list(olds), list(news)
    pairs: list[tuple[Placement | None, Placement | None]] = []
    for was in list(olds):
        now = next((n for n in news if was.same(n)), None)
        if now is not None:
            olds.remove(was)
            news.remove(now)
            pairs.append((was, now))
    candidates = sorted(
        ((_distance(w, n), i, j) for i, w in enumerate(olds) for j, n in enumerate(news)),
    )
    used_old: set[int] = set()
    used_new: set[int] = set()
    for _, i, j in candidates:
        if i not in used_old and j not in used_new:
            used_old.add(i)
            used_new.add(j)
            pairs.append((olds[i], news[j]))
    pairs += [(w, None) for i, w in enumerate(olds) if i not in used_old]
    pairs += [(None, n) for j, n in enumerate(news) if j not in used_new]
    return sorted(pairs, key=_order)


def _order(pair: tuple[Placement | None, Placement | None]) -> tuple[int, int, int, str]:
    p = pair[0] or pair[1]
    assert p is not None
    days = list(Day)
    return (days.index(p.day), p.start_period, p.session_index, p.week or "")
