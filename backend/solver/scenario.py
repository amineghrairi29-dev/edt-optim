"""What-if scenarios: an Instance and a list of named changes (phase D).

The base is never modified: ``apply_changes`` works on a copy of its JSON form. A change
that cannot apply (an unknown id, an id taken) is reported with its index and skipped; the
result is then validated as an Instance like any other input.
"""

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import Field, NonNegativeInt, PositiveInt, StringConstraints, TypeAdapter

from solver.models import Day, FrozenModel, Id, Instance, Name, Room, Weights

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MAX_CHANGES = 50


class DaySlot(FrozenModel):
    """A period of a day, or the whole day (``period`` None)."""

    day: Day
    period: NonNegativeInt | None = None


class _Change(FrozenModel):
    label: Label | None = None  # the admin's own name for the change


class AddRoom(_Change):
    type: Literal["add_room"] = "add_room"
    room: Room


class RemoveRoom(_Change):
    type: Literal["remove_room"] = "remove_room"
    room_id: Id


class TeacherUnavailable(_Change):
    type: Literal["teacher_unavailable"] = "teacher_unavailable"
    teacher_id: Id
    slots: tuple[DaySlot, ...] = Field(min_length=1, max_length=100)


class TeacherAvoid(_Change):
    """Slots the teacher would rather not teach (the soft criterion ``teacher_avoid``)."""

    type: Literal["teacher_avoid"] = "teacher_avoid"
    teacher_id: Id
    slots: tuple[DaySlot, ...] = Field(min_length=1, max_length=100)


class CloseSlot(_Change):
    """Closed to everyone (the grid's ``closed``)."""

    type: Literal["close_slot"] = "close_slot"
    slot: DaySlot


class OpenSlot(_Change):
    """Opened to everyone. A day outside the grid is added to it (only the period given,
    or the whole day)."""

    type: Literal["open_slot"] = "open_slot"
    slot: DaySlot


WeightName = Literal[
    "group_gap",
    "teacher_gap",
    "teacher_day",
    "teacher_avoid",
    "lesson_spread",
    "late_slot",
    "saturday",
]


class SetWeight(_Change):
    type: Literal["set_weight"] = "set_weight"
    criterion: WeightName
    value: NonNegativeInt = Field(le=1000)


class AddGroup(_Change):
    """A group like ``like_group_id``: same section, its subgroups and its lessons (same
    teachers), with new ids suffixed by the new group's id. ``size`` only for a group
    without subgroups (the subgroups' sizes are copied)."""

    type: Literal["add_group"] = "add_group"
    group_id: Id
    name: Name
    like_group_id: Id
    size: PositiveInt | None = None  # default: the size of the model group


Change = Annotated[
    AddRoom
    | RemoveRoom
    | TeacherUnavailable
    | TeacherAvoid
    | CloseSlot
    | OpenSlot
    | SetWeight
    | AddGroup,
    Field(discriminator="type"),
]
# A list of changes as stored (JSON) or sent.
CHANGES: TypeAdapter[list[Change]] = TypeAdapter(list[Change])


class ChangeIssueCode(StrEnum):
    UNKNOWN_ROOM = "scenario_unknown_room"
    ROOM_EXISTS = "scenario_room_exists"
    UNKNOWN_TEACHER = "scenario_unknown_teacher"
    UNKNOWN_DAY = "scenario_unknown_day"
    UNKNOWN_PERIOD = "scenario_unknown_period"
    UNKNOWN_GROUP = "scenario_unknown_group"
    ID_EXISTS = "scenario_id_exists"
    SIZE_WITH_SUBGROUPS = "scenario_size_with_subgroups"


@dataclass(frozen=True)
class ChangeIssue:
    index: int  # position of the change in the list
    code: ChangeIssueCode
    message: str


def _slot(day: Day, period: int) -> dict[str, Any]:
    return {"day": day.value, "period": period}


def _periods(data: Mapping[str, Any], slot: DaySlot) -> list[int]:
    count = len(data["grid"]["periods"])
    return list(range(count)) if slot.period is None else [slot.period]


def _add_slots(target: list[dict[str, Any]], slots: Sequence[dict[str, Any]]) -> None:
    for s in slots:
        if s not in target:
            target.append(s)


def apply_changes(
    base: Mapping[str, Any], changes: Sequence[Change]
) -> tuple[dict[str, Any], list[ChangeIssue]]:
    """A copy of ``base`` (an Instance in its JSON form) with the changes applied, in order."""
    data: dict[str, Any] = copy.deepcopy(dict(base))
    issues: list[ChangeIssue] = []
    for index, change in enumerate(changes):
        problem = _apply(data, change)
        if problem is not None:
            issues.append(ChangeIssue(index, *problem))
    return data, issues


def _apply(data: dict[str, Any], change: Change) -> tuple[ChangeIssueCode, str] | None:
    grid = data["grid"]
    match change:
        case AddRoom(room=room):
            if any(r["id"] == room.id for r in data["rooms"]):
                return ChangeIssueCode.ROOM_EXISTS, f"room '{room.id}' exists already"
            data["rooms"].append(room.model_dump(mode="json"))
        case RemoveRoom(room_id=room_id):
            if not any(r["id"] == room_id for r in data["rooms"]):
                return ChangeIssueCode.UNKNOWN_ROOM, f"unknown room '{room_id}'"
            data["rooms"] = [r for r in data["rooms"] if r["id"] != room_id]
        case (
            TeacherUnavailable(teacher_id=teacher_id, slots=slots)
            | TeacherAvoid(teacher_id=teacher_id, slots=slots)
        ):
            teacher = next((t for t in data["teachers"] if t["id"] == teacher_id), None)
            if teacher is None:
                return ChangeIssueCode.UNKNOWN_TEACHER, f"unknown teacher '{teacher_id}'"
            for s in slots:
                if (problem := _check_slot(data, s)) is not None:
                    return problem
            key = "unavailable" if isinstance(change, TeacherUnavailable) else "avoid"
            target = teacher.setdefault(key, [])
            for s in slots:
                _add_slots(target, [_slot(s.day, p) for p in _periods(data, s)])
        case CloseSlot(slot=s):
            if (problem := _check_slot(data, s)) is not None:
                return problem
            _add_slots(grid.setdefault("closed", []), [_slot(s.day, p) for p in _periods(data, s)])
        case OpenSlot(slot=s):
            if s.period is not None and s.period >= len(grid["periods"]):
                return ChangeIssueCode.UNKNOWN_PERIOD, f"no period {s.period} in the grid"
            if s.day.value not in grid["days"]:
                order = list(Day)
                grid["days"] = sorted(
                    [*grid["days"], s.day.value], key=lambda d: order.index(Day(d))
                )
                if s.period is not None:  # that period only: the others of the new day closed
                    others = [p for p in range(len(grid["periods"])) if p != s.period]
                    _add_slots(grid.setdefault("closed", []), [_slot(s.day, p) for p in others])
                return None
            opened = [_slot(s.day, p) for p in _periods(data, s)]
            grid["closed"] = [c for c in grid.get("closed", []) if c not in opened]
        case SetWeight(criterion=criterion, value=value):
            data.setdefault("weights", Weights().model_dump(mode="json"))[criterion] = value
        case AddGroup():
            return _add_group(data, change)
    return None


def _check_slot(data: Mapping[str, Any], s: DaySlot) -> tuple[ChangeIssueCode, str] | None:
    if s.day.value not in data["grid"]["days"]:
        return ChangeIssueCode.UNKNOWN_DAY, f"day {s.day.value} is not in the grid"
    if s.period is not None and s.period >= len(data["grid"]["periods"]):
        return ChangeIssueCode.UNKNOWN_PERIOD, f"no period {s.period} in the grid"
    return None


def _add_group(data: dict[str, Any], change: AddGroup) -> tuple[ChangeIssueCode, str] | None:
    like = next((g for g in data["groups"] if g["id"] == change.like_group_id), None)
    if like is None:
        return ChangeIssueCode.UNKNOWN_GROUP, f"unknown group '{change.like_group_id}'"
    new = change.group_id
    subgroups = [s for s in data.get("subgroups", []) if s["group_id"] == like["id"]]
    if subgroups and change.size is not None:
        message = f"group '{like['id']}' has subgroups: their sizes are copied, not a group size"
        return ChangeIssueCode.SIZE_WITH_SUBGROUPS, message
    sub_ids = {s["id"]: f"{s['id']}-{new}" for s in subgroups}
    lessons = [
        lesson
        for lesson in data["lessons"]
        if lesson.get("group_id") == like["id"] or lesson.get("subgroup_id") in sub_ids
    ]
    lesson_ids = {lesson["id"]: f"{lesson['id']}-{new}" for lesson in lessons}
    audiences = {x["id"] for key in ("sections", "groups", "subgroups") for x in data.get(key, [])}
    taken = (
        [i for i in (new, *sub_ids.values()) if i in audiences]
        + [i for i in lesson_ids.values() if any(x["id"] == i for x in data["lessons"])]
        + [i for i in (*sub_ids.values(), *lesson_ids.values()) if len(i) > 64]
    )
    if taken:
        return ChangeIssueCode.ID_EXISTS, f"id '{taken[0]}' is taken or too long"
    group = {**copy.deepcopy(like), "id": new, "name": change.name}
    if change.size is not None:
        group["size"] = change.size
    data["groups"].append(group)
    for s in subgroups:
        data.setdefault("subgroups", []).append(
            {**copy.deepcopy(s), "id": sub_ids[s["id"]], "group_id": new}
        )
    for lesson in lessons:
        copied = {**copy.deepcopy(lesson), "id": lesson_ids[lesson["id"]]}
        if copied.get("group_id") == like["id"]:
            copied["group_id"] = new
        if copied.get("subgroup_id") in sub_ids:
            copied["subgroup_id"] = sub_ids[copied["subgroup_id"]]
        data["lessons"].append(copied)
    return None


def scenario_instance(base: Mapping[str, Any], changes: Sequence[Change]) -> Instance:
    """The scenario's Instance (raises ValidationError if it is not a valid one)."""
    data, _ = apply_changes(base, changes)
    return Instance.model_validate(data)


def _held(data: Mapping[str, Any], change: Change) -> bool:
    """The change is already true of ``data`` (the establishment's live data, possibly
    incomplete)."""
    grid = data.get("grid") or {}
    count = len(grid.get("periods", []))

    def slots(s: DaySlot) -> list[dict[str, Any]]:
        periods = range(count) if s.period is None else [s.period]
        return [_slot(s.day, p) for p in periods]

    match change:
        case AddRoom(room=room):
            return any(r.get("id") == room.id for r in data.get("rooms", []))
        case RemoveRoom(room_id=room_id):
            return not any(r.get("id") == room_id for r in data.get("rooms", []))
        case TeacherUnavailable(teacher_id=teacher_id, slots=wanted):
            teacher = next((t for t in data.get("teachers", []) if t.get("id") == teacher_id), None)
            off = (teacher or {}).get("unavailable", [])
            return teacher is not None and all(x in off for s in wanted for x in slots(s))
        case TeacherAvoid(teacher_id=teacher_id, slots=wanted):
            teacher = next((t for t in data.get("teachers", []) if t.get("id") == teacher_id), None)
            avoided = (teacher or {}).get("avoid", [])
            return teacher is not None and all(x in avoided for s in wanted for x in slots(s))
        case CloseSlot(slot=s):
            return all(x in grid.get("closed", []) for x in slots(s))
        case OpenSlot(slot=s):
            return s.day.value in grid.get("days", []) and not any(
                x in grid.get("closed", []) for x in slots(s)
            )
        case SetWeight(criterion=criterion, value=value):
            weights = data.get("weights") or Weights().model_dump(mode="json")
            return bool(weights.get(criterion) == value)
        case AddGroup(group_id=group_id):
            return any(g.get("id") == group_id for g in data.get("groups", []))
    return False


def pending_changes(data: Mapping[str, Any], changes: Sequence[Change]) -> list[int]:
    """Positions of the changes not (yet) true of ``data``: a version made from the scenario
    depends on them."""
    return [i for i, change in enumerate(changes) if not _held(data, change)]


def describe(change: Change) -> str:
    """The admin's label, or a short neutral description (an error message's subject)."""
    if change.label:
        return change.label

    def at(s: DaySlot) -> str:
        return s.day.value if s.period is None else f"{s.day.value} period {s.period}"

    match change:
        case AddRoom(room=room):
            return f"add room {room.id}"
        case RemoveRoom(room_id=room_id):
            return f"remove room {room_id}"
        case TeacherUnavailable(teacher_id=teacher_id, slots=slots):
            return f"teacher {teacher_id} unavailable: {', '.join(at(s) for s in slots)}"
        case TeacherAvoid(teacher_id=teacher_id, slots=slots):
            return f"teacher {teacher_id} avoids: {', '.join(at(s) for s in slots)}"
        case CloseSlot(slot=s):
            return f"close {at(s)}"
        case OpenSlot(slot=s):
            return f"open {at(s)}"
        case SetWeight(criterion=criterion, value=value):
            return f"weight {criterion} = {value}"
        case AddGroup(group_id=group_id, like_group_id=like):
            return f"add group {group_id} like {like}"
    raise AssertionError(change)
