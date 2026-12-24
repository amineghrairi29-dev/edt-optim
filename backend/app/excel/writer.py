"""Write the workbook: the empty template (with example rows) or an establishment's data.

Drop-down lists only help: every validation accepts a value typed by hand
(``showErrorMessage=False``), because some spreadsheets (Google Sheets, older LibreOffice)
do not evaluate every list formula. The reader checks everything anyway.
"""

from collections.abc import Iterable, Sequence
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter, quote_sheetname
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from app.excel import layout
from app.excel.values import DAY_NAMES_FR, format_clock, format_rhythm
from solver.models import Day, Period, Semester, SessionKind, SessionRoomKinds, Weights

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Day theme of docs/design.md (exports and print).
_HEADER_FILL = PatternFill("solid", fgColor="0A2A66")
_HEADER_FONT = Font(bold=True, color="FFF8EC")
_EXAMPLE_FONT = Font(italic=True, color="5B4A2E")
_TITLE_FONT = Font(bold=True, size=14, color="0A2A66")
_TEXT_FORMAT = "@"
_LAST_ROW = layout.FIRST_ROW + layout.MAX_DATA_ROWS  # example row + data rows

# Characters that make a spreadsheet read a typed value as a formula.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def template() -> bytes:
    """The empty workbook: headers, the example rows, default weights."""
    return _workbook(None)


def export(data: dict[str, Any]) -> bytes:
    """An establishment's data (raw Instance dict, possibly incomplete) as a workbook, laid
    out like the template (example rows included)."""
    return _workbook(data)


def _workbook(data: dict[str, Any] | None) -> bytes:
    wb = Workbook()
    readme = wb.active
    assert readme is not None
    readme.title = layout.README_TITLE
    for i, line in enumerate(layout.README, start=1):
        readme.cell(i, 1, line).font = _TITLE_FONT if i == 1 else Font()
    readme.column_dimensions["A"].width = 110

    sheets = {spec.name: _sheet(wb, spec) for spec in layout.SHEETS}
    rows = _rows(data) if data is not None else {s.name: [] for s in layout.SHEETS}
    if data is None:
        rows[layout.WEIGHTS.name] = _weight_rows(Weights().model_dump())
        rows[layout.SESSION_KINDS.name] = _session_kind_rows(SessionRoomKinds().model_dump())
        rows[layout.RHYTHMS.name] = _rhythm_rows({})
    for spec in layout.SHEETS:
        ws = sheets[spec.name]
        for c, value in enumerate(spec.example_row, start=1):
            _put(ws, layout.FIRST_ROW, c, value).font = _EXAMPLE_FONT
        for r, values in enumerate(rows[spec.name], start=spec.data_row):
            for c, value in enumerate(values, start=1):
                cell = _put(ws, r, c, value)
                if spec.columns[c - 1].is_id:
                    cell.number_format = _TEXT_FORMAT
    _validations(wb, sheets)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _sheet(wb: Workbook, spec: layout.Sheet) -> Worksheet:
    ws: Worksheet = wb.create_sheet(spec.name)
    for c, column in enumerate(spec.columns, start=1):
        dimension = ws.column_dimensions[get_column_letter(c)]
        dimension.width = column.width
        if column.is_id:
            # Column default: a value typed later is text too (007 is not turned into 7).
            dimension.number_format = _TEXT_FORMAT
        if not column.header:
            continue
        cell = ws.cell(1, c, column.header)
        cell.fill, cell.font = _HEADER_FILL, _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        if column.note:
            cell.comment = Comment(column.note, "EDT-Optim", width=260, height=110)
    ws.freeze_panes = "A2"
    return ws


def _put(ws: Worksheet, row: int, column: int, value: Any) -> Cell:
    cell = ws.cell(row, column)
    assert isinstance(cell, Cell)  # never a merged cell here
    cell.value = value
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        # openpyxl would store "=..." as a formula: keep every exported value as text.
        cell.data_type = "s"
    return cell


def _letter(spec: layout.Sheet, key: str) -> str:
    return get_column_letter(1 + [c.key for c in spec.columns].index(key))


def _range(spec: layout.Sheet, key: str) -> str:
    col = _letter(spec, key)
    return f"{quote_sheetname(spec.name)}!${col}${layout.FIRST_ROW}:${col}${_LAST_ROW}"


def _validations(wb: Workbook, sheets: dict[str, Worksheet]) -> None:
    days = ",".join(DAY_NAMES_FR.values())
    resources = ",".join(
        (
            layout.RESOURCE_TEACHER,
            layout.RESOURCE_ROOM,
            layout.RESOURCE_SECTION,
            layout.RESOURCE_GROUP,
            layout.RESOURCE_SUBGROUP,
            layout.RESOURCE_ESTABLISHMENT,
        )
    )
    session_kinds = ",".join(k.value for k in SessionKind)
    natures = ",".join((layout.NATURE_UNAVAILABLE, layout.NATURE_AVOID))

    # Named ranges for the slots sheet: INDIRECT(<Ressource>) lists the ids of that sheet
    # (a name cannot hold "-": Sous-groupe is named Sous_groupe).
    for resource, spec in (
        (layout.RESOURCE_TEACHER, layout.TEACHERS),
        (layout.RESOURCE_ROOM, layout.ROOMS),
        (layout.RESOURCE_SECTION, layout.SECTIONS),
        (layout.RESOURCE_GROUP, layout.GROUPS),
        (layout.RESOURCE_SUBGROUP, layout.SUBGROUPS),
    ):
        name = resource.replace("-", "_")
        wb.defined_names[name] = DefinedName(name, attr_text=_range(spec, "id"))

    def add(spec: layout.Sheet, key: str, formula: str) -> None:
        col = _letter(spec, key)
        validation = DataValidation(
            type="list",
            formula1=formula,
            allow_blank=True,
            showErrorMessage=False,  # a value typed by hand is always accepted
        )
        validation.add(f"{col}{layout.FIRST_ROW}:{col}{_LAST_ROW}")
        sheets[spec.name].add_data_validation(validation)

    add(layout.GRID, "starts_block", '"Oui,Non"')
    add(layout.GRID, "day", f'"{days}"')
    rooms_kinds = _range(layout.ROOMS, "kind")
    add(layout.GROUPS, "section_id", _range(layout.SECTIONS, "id"))
    add(layout.SUBGROUPS, "group_id", _range(layout.GROUPS, "id"))
    add(layout.SUBJECTS, "room_kind", rooms_kinds)
    for kind in SessionKind:
        add(layout.SUBJECTS, f"room_kinds.{kind.value}", rooms_kinds)
    add(layout.LESSONS, "section_id", _range(layout.SECTIONS, "id"))
    add(layout.LESSONS, "group_id", _range(layout.GROUPS, "id"))
    add(layout.LESSONS, "subgroup_id", _range(layout.SUBGROUPS, "id"))
    add(layout.LESSONS, "kind", f'"{session_kinds}"')
    add(layout.LESSONS, "room_kind", rooms_kinds)
    add(layout.SESSION_KINDS, "kind", f'"{session_kinds}"')
    add(layout.SESSION_KINDS, "room_kind", rooms_kinds)
    add(layout.LESSONS, "subject_id", _range(layout.SUBJECTS, "id"))
    add(layout.LESSONS, "teacher_id", _range(layout.TEACHERS, "id"))
    add(layout.SLOTS, "resource", f'"{resources}"')
    resource_cell = f"${_letter(layout.SLOTS, 'resource')}{layout.FIRST_ROW}"
    add(layout.SLOTS, "id", f'INDIRECT(SUBSTITUTE({resource_cell},"-","_"))')
    add(layout.SLOTS, "day", f'"{days}"')
    add(layout.SLOTS, "period", _range(layout.GRID, "start"))
    add(layout.SLOTS, "nature", f'"{natures}"')
    add(layout.LESSONS, "rhythm", '"1,2,3,Q,1+Q"')
    add(layout.RHYTHMS, "rhythm", '"1,2,3,Q,1+Q"')
    add(layout.RHYTHMS, "to_confirm", '"Oui,Non"')
    add(layout.WEIGHTS, "criterion", f'"{",".join(layout.WEIGHT_LABELS.values())}"')


# --- data -> rows -----------------------------------------------------------------------


def _rows(data: dict[str, Any]) -> dict[str, list[Sequence[Any]]]:
    grid = data.get("grid") or {}
    periods = [Period.model_validate(p) for p in grid.get("periods", [])]
    days = [DAY_NAMES_FR[Day(d)] for d in grid.get("days", [])]
    grid_rows: list[Sequence[Any]] = []
    for i in range(max(len(periods), len(days))):
        p = periods[i] if i < len(periods) else None
        grid_rows.append(
            (
                format_clock(p.start) if p else None,
                format_clock(p.end) if p else None,
                ("Oui" if p.starts_block else "Non") if p else None,
                None,
                days[i] if i < len(days) else None,
            )
        )

    def slot_rows(
        resource: str, items: Iterable[dict[str, Any]], key: str, nature: str
    ) -> list[Sequence[Any]]:
        rows: list[Sequence[Any]] = []
        for item in items:
            for slot in _week_order(item.get(key, [])):
                period = slot["period"]
                label = format_clock(periods[period].start) if period < len(periods) else period + 1
                rows.append((resource, item["id"], DAY_NAMES_FR[Day(slot["day"])], label, nature))
        return rows

    teachers = data.get("teachers", [])
    rooms = data.get("rooms", [])
    sections = data.get("sections", [])
    groups = data.get("groups", [])
    subgroups = data.get("subgroups", [])
    return {
        layout.GRID.name: grid_rows,
        layout.TEACHERS.name: [(t["id"], t["name"]) for t in teachers],
        layout.ROOMS.name: [(r["id"], r["name"], r["capacity"], r.get("kind")) for r in rooms],
        layout.SECTIONS.name: [(c["id"], c["name"]) for c in sections],
        layout.GROUPS.name: [
            (g["id"], g["name"], g.get("section_id"), g.get("size")) for g in groups
        ],
        layout.SUBGROUPS.name: [(u["id"], u["name"], u["group_id"], u["size"]) for u in subgroups],
        layout.SUBJECTS.name: [
            (
                s["id"],
                s["name"],
                s.get("room_kind"),
                *((s.get("room_kinds") or {}).get(k.value) for k in SessionKind),
            )
            for s in data.get("subjects", [])
        ],
        layout.LESSONS.name: [
            (
                x["id"],
                x.get("section_id"),
                x.get("group_id"),
                x.get("subgroup_id"),
                x["subject_id"],
                x["teacher_id"],
                None
                if x.get("volume_h") is not None
                else format_rhythm(x.get("sessions_per_week", 0), x.get("fortnightly_sessions", 0)),
                x.get("volume_h"),
                x.get("duration", 1),
                x.get("kind", SessionKind.TD.value),
                x.get("room_kind"),
            )
            for x in data.get("lessons", [])
        ],
        layout.SLOTS.name: [
            *slot_rows(layout.RESOURCE_TEACHER, teachers, "unavailable", layout.NATURE_UNAVAILABLE),
            *slot_rows(layout.RESOURCE_TEACHER, teachers, "avoid", layout.NATURE_AVOID),
            *slot_rows(layout.RESOURCE_ROOM, rooms, "unavailable", layout.NATURE_UNAVAILABLE),
            *slot_rows(layout.RESOURCE_SECTION, sections, "unavailable", layout.NATURE_UNAVAILABLE),
            *slot_rows(layout.RESOURCE_GROUP, groups, "unavailable", layout.NATURE_UNAVAILABLE),
            *slot_rows(
                layout.RESOURCE_SUBGROUP, subgroups, "unavailable", layout.NATURE_UNAVAILABLE
            ),
            *slot_rows(  # closed slots: no identifier
                layout.RESOURCE_ESTABLISHMENT,
                [{"id": None, "closed": grid.get("closed", [])}],
                "closed",
                layout.NATURE_UNAVAILABLE,
            ),
        ],
        layout.SESSION_KINDS.name: _session_kind_rows(
            SessionRoomKinds.model_validate(data.get("session_room_kinds") or {}).model_dump()
        ),
        layout.RHYTHMS.name: _rhythm_rows(data.get("semester") or {}),
        layout.WEIGHTS.name: _weight_rows(data.get("weights") or Weights().model_dump()),
    }


def _rhythm_rows(semester: dict[str, Any]) -> list[Sequence[Any]]:
    return [
        (
            r.volume_h,
            format_rhythm(r.sessions_per_week, r.fortnightly_sessions),
            "Oui" if r.to_confirm else "Non",
        )
        for r in Semester.model_validate(semester).rhythms
    ]


def _session_kind_rows(kinds: dict[str, str]) -> list[Sequence[Any]]:
    return [(kind.value, kinds.get(kind.value)) for kind in SessionKind]


def _weight_rows(weights: dict[str, int]) -> list[Sequence[Any]]:
    return [(label, weights.get(key)) for key, label in layout.WEIGHT_LABELS.items()]


def _week_order(slots: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    week = list(Day)
    return sorted(slots, key=lambda s: (week.index(Day(s["day"])), s["period"]))
