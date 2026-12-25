"""Group names in the Excel import: proposals shown with the preview, choices applied.

The preview stays stateless. Without choices, the decisions remembered for the
establishment are applied (shown as such); with choices, exactly those. The rows read from
the workbook keep their source location through the changes (merged or removed rows).
"""

from collections.abc import Iterable, Mapping
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.naming.groups import (
    LECTURE,
    Confidence,
    Decisions,
    GroupRow,
    LectureRow,
    Memory,
    Proposals,
    Reason,
    SectionOption,
    SectionProposal,
    apply,
    propose,
    signature,
)
from app.naming.names import key

GroupId = Annotated[str, StringConstraints(min_length=1, max_length=64)]
SectionName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ROW = "__row__"  # source location carried by each row while the decisions apply


class AliasChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spelling: GroupId = Field(description="As written: a group id or a reference")
    group_id: GroupId = Field(description="The group it means")


class SectionChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SectionName
    groups: list[GroupId] = Field(min_length=2, max_length=500)
    reason: Reason


class NamingChoices(BaseModel):
    """The administration's decisions on the proposals. A proposal in neither list is not
    decided: nothing is applied or remembered for it."""

    model_config = ConfigDict(extra="forbid")

    aliases: list[AliasChoice] = Field(default_factory=list, max_length=2000)
    refused_aliases: list[AliasChoice] = Field(default_factory=list, max_length=2000)
    sections: list[SectionChoice] = Field(default_factory=list, max_length=500)
    refused_sections: list[list[GroupId]] = Field(default_factory=list, max_length=500)

    def decisions(self) -> Decisions:
        return Decisions(
            aliases={a.spelling: a.group_id for a in self.aliases},
            sections=tuple(SectionOption(s.name, tuple(s.groups), s.reason) for s in self.sections),
        )


class AliasRead(BaseModel):
    spelling: str
    confidence: Confidence
    in_groups_sheet: bool = Field(description="A second row of the Groups sheet")
    known: bool = Field(description="Accepted at an earlier import")


class SameGroupRead(BaseModel):
    group_id: str
    group_name: str
    aliases: list[AliasRead]


class SectionOptionRead(BaseModel):
    name: str
    groups: list[str]
    reason: Reason
    shared: int = Field(description="Shared lectures inside these groups")


class SectionProposalRead(BaseModel):
    by_lectures: SectionOptionRead | None = Field(description="From the shared lectures")
    by_names: list[SectionOptionRead] = Field(description="From the names (two groups or more)")
    conflict: bool = Field(description="Both sides, which disagree: the admin chooses")
    known: bool = Field(description="One option was accepted at an earlier import")


class NamingReport(BaseModel):
    same_group: list[SameGroupRead] = Field(default_factory=list)
    sections: list[SectionProposalRead] = Field(default_factory=list)
    applied: NamingChoices = Field(
        default_factory=NamingChoices, description="The decisions applied to this preview"
    )


def _option(o: SectionOption) -> SectionOptionRead:
    return SectionOptionRead(name=o.name, groups=list(o.groups), reason=o.reason, shared=o.shared)


def _options(p: SectionProposal) -> list[SectionOption]:
    return ([p.by_lectures] if p.by_lectures else []) + list(p.by_names)


def report(proposals: Proposals, applied: NamingChoices) -> NamingReport:
    return NamingReport(
        same_group=[
            SameGroupRead(
                group_id=s.group_id,
                group_name=s.group_name,
                aliases=[
                    AliasRead(
                        spelling=a.spelling,
                        confidence=a.confidence,
                        in_groups_sheet=a.in_groups_sheet,
                        known=a.known,
                    )
                    for a in s.aliases
                ],
            )
            for s in proposals.same_group
        ],
        sections=[
            SectionProposalRead(
                by_lectures=_option(p.by_lectures) if p.by_lectures else None,
                by_names=[_option(o) for o in p.by_names],
                conflict=p.conflict,
                known=p.known,
            )
            for p in proposals.sections
        ],
        applied=applied,
    )


def remembered(proposals: Proposals, memory: Memory) -> NamingChoices:
    """The choices an earlier import made, for the proposals of this one."""
    aliases = [
        AliasChoice(spelling=a.spelling, group_id=s.group_id)
        for s in proposals.same_group
        for a in s.aliases
        if a.known
    ]
    sections = []
    for p in proposals.sections:
        for o in _options(p):
            name = memory.sections.get(frozenset(key(g) for g in o.groups))
            if name is not None:
                sections.append(SectionChoice(name=name, groups=list(o.groups), reason=o.reason))
    return NamingChoices(aliases=aliases, sections=sections)


def _references(data: Mapping[str, list[dict[str, Any]]], ids: set[str]) -> set[str]:
    """Group references the reader cannot resolve (it fixes case alone)."""
    folded = {i.casefold() for i in ids}
    refs = {
        str(row["group_id"])
        for collection in ("subgroups", "lessons")
        for row in data.get(collection, [])
        if isinstance(row.get("group_id"), str)
    }
    return {r for r in refs if r not in ids and r.casefold() not in folded}


def _lectures(lessons: Iterable[Mapping[str, Any]]) -> list[LectureRow]:
    return [
        LectureRow(str(lesson.get("id")), lesson["group_id"], signature(lesson))
        for lesson in lessons
        if lesson.get("kind") == LECTURE
        and isinstance(lesson.get("group_id"), str)
        and not lesson.get("section_id")
        and not lesson.get("subgroup_id")
    ]


Index = tuple[str, int]  # (collection, row index) in the data read


def naming_pass(
    data: dict[str, Any],
    choices: NamingChoices | None,
    memory: Memory,
) -> tuple[dict[str, Any], dict[Index, Index], dict[Index, Index], NamingReport]:
    """Proposals on the rows read, and the rows with the choices applied (or, without
    choices, those remembered).

    Returns the new rows; where each remaining row was (new index -> old index); where each
    section made by a decision should be located (its first group, old index); the report.
    """
    groups = [
        GroupRow(str(g["id"]), str(g.get("name") or g["id"]), g.get("section_id") or None)
        for g in data.get("groups", [])
        if isinstance(g.get("id"), str)
    ]
    proposals = propose(
        groups,
        _references(data, {g.id for g in groups}),
        _lectures(data.get("lessons", [])),
        memory,
    )
    applied = choices if choices is not None else remembered(proposals, memory)

    tagged = {
        collection: [{**row, ROW: (collection, i)} for i, row in enumerate(items)]
        if isinstance(items, list)
        else items
        for collection, items in data.items()
    }
    out = apply(tagged, applied.decisions())
    origin: dict[Index, Index] = {}
    for collection, items in out.items():
        if not isinstance(items, list):
            continue
        for i, row in enumerate(items):
            source = row.pop(ROW, None) if isinstance(row, dict) else None
            if source is not None:
                origin[(collection, i)] = source
    made: dict[Index, Index] = {}
    for i, section in enumerate(out.get("sections", [])):
        if ("sections", i) not in origin:
            first = next(
                (j for j, g in enumerate(out["groups"]) if g.get("section_id") == section["id"]),
                None,
            )
            if first is not None:
                made[("sections", i)] = origin[("groups", first)]
    return out, origin, made, report(proposals, applied)
