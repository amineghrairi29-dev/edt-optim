"""Proposals on the groups of an import, and the decisions that apply them.

Two kinds of proposals, both decided by the administration before anything is written:

- **Same group**: two spellings of one group (``1Fin24`` and ``1fin-24``), in the Groups
  sheet or in a reference from another sheet. *Sure* when their keys are equal, *probable*
  when one track abbreviates the other (same level and number).
- **Section**: groups taught together. The strongest evidence is a shared lecture: the same
  C lesson (subject, teacher, rhythm, duration, room kind) written once per group. Groups
  linked by shared lectures form one proposal (connected components, as in pdf_extract).
  Only groups without a shared lecture fall back on their names: same level, track and
  cohort. When the two rules disagree, the proposal carries both and the admin chooses.

``apply`` works on the rows read from the workbook (dicts, before validation).
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from solver.legacy import section_id_for

from .names import Parts, abbreviates, key, parts, spelling

LECTURE = "C"
# What makes two C lessons one lecture written for each group.
SIGNATURE = (
    "subject_id",
    "teacher_id",
    "sessions_per_week",
    "fortnightly_sessions",
    "volume_h",
    "duration",
    "room_kind",
)


class Confidence(StrEnum):
    SURE = "sure"
    PROBABLE = "probable"


class Reason(StrEnum):
    SHARED_LECTURES = "shared_lectures"
    SAME_TRACK = "same_track"


@dataclass(frozen=True)
class GroupRow:
    id: str
    name: str
    section_id: str | None = None


@dataclass(frozen=True)
class LectureRow:
    """A C lesson of one group; ``signature`` tells which lessons are one lecture."""

    lesson_id: str
    group_id: str
    signature: tuple[object, ...]


@dataclass(frozen=True)
class Memory:
    """Decisions of earlier imports, by key: aliases accepted or refused, sections."""

    aliases: Mapping[str, str] = field(default_factory=dict)  # alias key -> group key
    refused_aliases: frozenset[tuple[str, str]] = frozenset()  # (alias key, group key)
    sections: Mapping[frozenset[str], str] = field(default_factory=dict)  # group keys -> name
    refused_sections: frozenset[frozenset[str]] = frozenset()


NO_MEMORY = Memory()


@dataclass(frozen=True)
class Alias:
    spelling: str  # as written: a group id of the Groups sheet, or a reference
    confidence: Confidence
    in_groups_sheet: bool  # a second row of the Groups sheet, else a reference elsewhere
    known: bool = False  # accepted at an earlier import


@dataclass(frozen=True)
class SameGroup:
    group_id: str
    group_name: str
    aliases: tuple[Alias, ...]


@dataclass(frozen=True)
class SectionOption:
    name: str
    groups: tuple[str, ...]
    reason: Reason
    shared: int = 0  # shared lectures inside these groups


@dataclass(frozen=True)
class SectionProposal:
    """The section the shared lectures give, the sections the names give (two groups or
    more), or both when they disagree: the admin then chooses one side or neither."""

    by_lectures: SectionOption | None = None
    by_names: tuple[SectionOption, ...] = ()
    known: bool = False

    @property
    def conflict(self) -> bool:
        return self.by_lectures is not None and bool(self.by_names)

    @property
    def groups(self) -> tuple[str, ...]:
        if self.by_lectures is not None:
            return self.by_lectures.groups
        return tuple(g for option in self.by_names for g in option.groups)


@dataclass(frozen=True)
class Proposals:
    same_group: tuple[SameGroup, ...] = ()
    sections: tuple[SectionProposal, ...] = ()


@dataclass(frozen=True)
class Decisions:
    """What the admin accepted. A proposal left out is refused, or not decided."""

    aliases: Mapping[str, str] = field(default_factory=dict)  # spelling -> group id
    sections: tuple[SectionOption, ...] = ()


class _Union:
    def __init__(self, items: Iterable[str]) -> None:
        self.parent = {i: i for i in items}

    def find(self, item: str) -> str:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def classes(self) -> list[list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for item in self.parent:
            out[self.find(item)].append(item)
        return list(out.values())


def _same(a: str, b: str) -> Confidence | None:
    """How likely two names or ids are one group."""
    if key(a) == key(b):
        return Confidence.SURE
    pa, pb = parts(a), parts(b)
    if pa is None or pb is None or (pa.level, pa.number) != (pb.level, pb.number):
        return None
    if abbreviates(pa.track, pb.track) or abbreviates(pb.track, pa.track):
        return Confidence.PROBABLE
    return None


def _same_rows(a: GroupRow, b: GroupRow) -> Confidence | None:
    found = [c for x in (a.id, a.name) for y in (b.id, b.name) if (c := _same(x, y))]
    if not found:
        return None
    return Confidence.SURE if Confidence.SURE in found else Confidence.PROBABLE


def propose(
    groups: Sequence[GroupRow],
    references: Iterable[str] = (),
    lectures: Iterable[LectureRow] = (),
    memory: Memory = NO_MEMORY,
) -> Proposals:
    """Proposals on ``groups`` (Groups sheet order), the group ``references`` of other sheets
    and the C ``lectures`` of single groups. Deterministic: the same input, the same output."""
    by_id = {g.id: g for g in groups}
    aliases: dict[str, list[Alias]] = defaultdict(list)

    # Two rows of the Groups sheet: the first one stays.
    canonical_of: dict[str, str] = {}
    for i, a in enumerate(groups):
        if a.id in canonical_of:
            continue
        for b in groups[i + 1 :]:
            if b.id in canonical_of or (confidence := _same_rows(a, b)) is None:
                continue
            pair = (key(b.id), key(a.id))
            if pair in memory.refused_aliases:
                continue
            known = memory.aliases.get(key(b.id)) == key(a.id)
            canonical_of[b.id] = a.id
            aliases[a.id].append(Alias(b.id, confidence, True, known))

    # References to no group: the one group they most likely mean.
    for ref in sorted(set(references)):
        if ref in by_id or ref in canonical_of:
            continue
        known_key = memory.aliases.get(key(ref))
        candidates: list[tuple[GroupRow, Confidence, bool]] = []
        for g in groups:
            if g.id in canonical_of or (key(ref), key(g.id)) in memory.refused_aliases:
                continue
            if known_key is not None and known_key == key(g.id):
                candidates.append((g, Confidence.SURE, True))
            elif confidence := _same_rows(GroupRow(ref, ref), g):
                candidates.append((g, confidence, False))
        best = [c for c in candidates if c[1] is Confidence.SURE] or candidates
        if len(best) == 1:  # ambiguous: left to the reference error
            g, confidence, known = best[0]
            canonical_of[ref] = g.id
            aliases[g.id].append(Alias(ref, confidence, False, known))

    same_group = tuple(
        SameGroup(g.id, g.name, tuple(aliases[g.id])) for g in groups if aliases.get(g.id)
    )
    return Proposals(same_group, _sections(groups, canonical_of, lectures, memory))


def _cohort_name(name: str, p: Parts) -> str:
    """``1 Fin 24`` -> ``1 Fin 2x``; ``3 Logi 1`` -> ``3 Logi``: the track as written."""
    words = spelling(name).split(" ")
    track = " ".join(words[1:-1] if p.number else words[1:])
    return f"{p.level} {track} {p.cohort}x" if p.cohort else f"{p.level} {track}"


def _sections(
    groups: Sequence[GroupRow],
    canonical_of: Mapping[str, str],
    lectures: Iterable[LectureRow],
    memory: Memory,
) -> tuple[SectionProposal, ...]:
    order = {g.id: i for i, g in enumerate(groups)}
    free = [g for g in groups if g.section_id is None and g.id not in canonical_of]
    names = {g.id: g.name for g in free}
    ids = set(names)

    def sort(members: Iterable[str]) -> tuple[str, ...]:
        return tuple(sorted(members, key=order.__getitem__))

    # Shared lectures: one signature, several free groups.
    audiences: dict[tuple[object, ...], set[str]] = defaultdict(set)
    for lecture in lectures:
        group = canonical_of.get(lecture.group_id, lecture.group_id)
        if group in ids:
            audiences[lecture.signature].add(group)
    union = _Union(ids)
    shared = [members for members in audiences.values() if len(members) > 1]
    for members in shared:
        first, *rest = sorted(members)
        for other in rest:
            union.join(first, other)
    linked = [set(c) for c in union.classes() if len(c) > 1]

    # Names: same level, track and cohort.
    by_name: dict[tuple[int, str, str | None], set[str]] = defaultdict(set)
    cohort: dict[str, str] = {}
    for gid, name in names.items():
        if (p := parts(name)) is not None:
            by_name[(p.level, p.track, p.cohort)].add(gid)
            cohort[gid] = _cohort_name(name, p)
    named = list(by_name.values())

    def option(members: set[str], reason: Reason) -> SectionOption:
        ordered = sort(members)
        count = sum(1 for s in shared if s <= members)
        label = next((cohort[g] for g in ordered if g in cohort), names[ordered[0]])
        return SectionOption(label, ordered, reason, count)

    proposals: list[tuple[int, SectionProposal]] = []

    def keys(o: SectionOption) -> frozenset[str]:
        return frozenset(key(g) for g in o.groups)

    def add(proposal: SectionProposal) -> None:
        # A refusal drops one option: in a conflict, the other side is still proposed.
        lectures = proposal.by_lectures
        if lectures is not None and keys(lectures) in memory.refused_sections:
            lectures = None
        by_names = tuple(o for o in proposal.by_names if keys(o) not in memory.refused_sections)
        kept = SectionProposal(lectures, by_names)
        if not kept.groups:
            return
        options = ([lectures] if lectures else []) + list(by_names)
        known = any(keys(o) in memory.sections for o in options)
        first = min(order[g] for g in kept.groups)
        proposals.append((first, SectionProposal(lectures, by_names, known)))

    def first_of(s: set[str]) -> int:
        return min(order[g] for g in s)

    touched: set[str] = set()
    for component in linked:
        touched |= component
        # The names disagree when they group these groups otherwise: they split the
        # component, join only part of it, or reach outside it.
        meeting = sorted((s for s in named if s & component and len(s) > 1), key=first_of)
        agree = len(meeting) == 1 and meeting[0] == component
        for s in meeting:
            touched |= s
        alternatives = () if agree else tuple(option(s, Reason.SAME_TRACK) for s in meeting)
        add(SectionProposal(option(component, Reason.SHARED_LECTURES), alternatives))
    for s in sorted(named, key=first_of):
        if len(s) > 1 and not s & touched:
            add(SectionProposal(by_names=(option(s, Reason.SAME_TRACK),)))
    return tuple(p for _, p in sorted(proposals, key=lambda p: p[0]))


_NOT_ID = re.compile(r"[^A-Za-z0-9]+")


def _section_id(name: str, taken: set[str]) -> str:
    base = _NOT_ID.sub("-", unicodedata.normalize("NFKC", name)).strip("-")[:56] or "SECTION"
    return section_id_for(base, taken)


def apply(data: Mapping[str, Any], decisions: Decisions) -> dict[str, Any]:
    """The rows with the accepted decisions applied: aliases replaced by their group (a second
    row of the Groups sheet removed, its unavailability kept), sections created, and each
    shared lecture of a whole section merged into one lesson of that section."""
    # Lists of rows are copied; anything else (the grid) is kept as it is.
    out: dict[str, Any] = {
        k: [dict(row) for row in rows] if isinstance(rows, list) else rows
        for k, rows in data.items()
    }
    groups: list[dict[str, Any]] = out.setdefault("groups", [])
    ids = {g.get("id") for g in groups}
    alias = {a: g for a, g in decisions.aliases.items() if g in ids and a != g}

    kept: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for g in groups:
        target = alias.get(g.get("id", ""))
        if target is None:
            kept.append(g)
            by_id[g["id"]] = g
    for g in groups:
        target = alias.get(g.get("id", ""))
        if target is not None and target in by_id:
            extra = g.get("unavailable") or []
            if extra:
                own = by_id[target].setdefault("unavailable", [])
                own.extend(slot for slot in extra if slot not in own)
    out["groups"] = kept
    for collection in ("subgroups", "lessons"):
        for row in out.get(collection, []):
            if row.get("group_id") in alias:
                row["group_id"] = alias[row["group_id"]]

    sections: list[dict[str, Any]] = out.setdefault("sections", [])
    taken = {str(s.get("id")) for s in sections}
    lessons: list[dict[str, Any]] = out.setdefault("lessons", [])
    for choice in decisions.sections:
        members = [by_id[g] for g in choice.groups if g in by_id]
        free = [g for g in members if not g.get("section_id")]
        if len(free) < 2:
            continue
        section_id = _section_id(choice.name, taken)
        taken.add(section_id)
        sections.append({"id": section_id, "name": choice.name})
        audience = set()
        for g in free:
            g["section_id"] = section_id
            audience.add(g["id"])
        _merge_lectures(lessons, audience, section_id)
    return out


def signature(lesson: Mapping[str, Any]) -> tuple[object, ...]:
    return tuple(lesson.get(k) for k in SIGNATURE)


def _merge_lectures(lessons: list[dict[str, Any]], audience: set[str], section_id: str) -> None:
    rows: dict[tuple[object, ...], list[dict[str, Any]]] = defaultdict(list)
    for lesson in lessons:
        if lesson.get("kind") == LECTURE and lesson.get("group_id") in audience:
            rows[signature(lesson)].append(lesson)
    dropped: set[int] = set()
    for same in rows.values():
        if len(same) != len(audience) or {row["group_id"] for row in same} != audience:
            continue  # part of the section, or twice for a group: kept as written
        first, *rest = same
        first.pop("group_id")
        first["section_id"] = section_id
        dropped |= {id(row) for row in rest}
    lessons[:] = [row for row in lessons if id(row) not in dropped]
