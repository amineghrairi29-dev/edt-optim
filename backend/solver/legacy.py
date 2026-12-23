"""Explicit conversion of instance documents written before sections existed.

Until step A1b a group had no section. Every group now belongs to one: an old document
is converted by giving each group without a section its own one-group section, with the
group's id and name. The group keeps its size, its unavailable slots and its lessons, so
the converted instance has exactly the same atoms, conflicts and timetable.

The conversion is never applied silently by the models: ``Group.section_id`` is
required. The JSON and Excel imports, the database migration, the sample files and the
stored snapshots of past runs call ``upgrade`` and say so.
"""

from collections.abc import Mapping
from copy import deepcopy
from typing import Any


def legacy_groups(data: Mapping[str, Any]) -> list[str]:
    """Ids of the groups of a raw Instance dict that have no section."""
    return [
        g["id"]
        for g in data.get("groups", ())
        if isinstance(g, Mapping) and g.get("section_id") is None and "id" in g
    ]


def section_id_for(group_id: str, taken: set[str]) -> str:
    """The group's own id, unless a section already uses it (then a suffixed id)."""
    candidate, n = group_id, 1
    while candidate in taken:
        n += 1
        candidate = f"{group_id}-S{n}"
    return candidate


def upgrade(data: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """A copy of ``data`` where each group without a section gets its own section.

    Returns the converted document and the ids of the groups that were converted (empty
    when the document was already current). Invalid parts are left for validation.
    """
    result = deepcopy(dict(data))
    converted = legacy_groups(result)
    if not converted:
        return result, []
    sections = list(result.get("sections") or [])
    taken = {str(s.get("id")) for s in sections if isinstance(s, Mapping)}
    groups = []
    for group in result.get("groups", ()):
        if isinstance(group, Mapping) and group.get("section_id") is None and "id" in group:
            section_id = section_id_for(group["id"], taken)
            taken.add(section_id)
            sections.append({"id": section_id, "name": group.get("name", group["id"])})
            group = {**group, "section_id": section_id}
        groups.append(group)
    result["sections"] = sections
    result["groups"] = groups
    return result, converted
