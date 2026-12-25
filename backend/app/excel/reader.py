"""Read a workbook into an ``Instance``, with every problem located on its cell.

The reader only parses cells (tolerant to real typing: see ``values``) and builds the raw
Instance dict, remembering where each value came from. The rules stay on the solver
models: their errors are mapped back to sheet, row and column.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import time
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._read_only import ReadOnlyWorksheet
from pydantic import BaseModel, Field, ValidationError

from app.excel import layout
from app.excel import values as vals
from app.excel.naming import NamingChoices, NamingReport, naming_pass
from app.excel.upload import RejectedFileError
from app.naming.groups import NO_MEMORY, Memory
from app.naming.names import key as name_key
from solver.legacy import section_id_for
from solver.models import (
    CONSISTENCY_ERROR,
    GRID_CLOSED_OUTSIDE,
    GRID_DUPLICATE_DAY,
    GRID_FIRST_NOT_BLOCK,
    GRID_OVERLAP,
    Day,
    Instance,
    Issue,
    IssueCode,
    SessionKind,
    TimeGrid,
    TimeSlot,
    consistency_issues,
)

# Rows read past the data limit before giving up (cells that only carry formatting).
_TRAILING_ROWS = 5000


class SheetIssue(BaseModel):
    """An error or a warning of a workbook, located on its cell when possible."""

    code: str = Field(examples=["excel_invalid_day"])
    message: str = Field(examples=["unknown day 'Lnudi'"])
    sheet: str = Field(examples=["Indisponibilités et vœux"])
    row: int | None = Field(default=None, examples=[5])
    column: str | None = Field(default=None, examples=["C"])
    header: str | None = Field(default=None, examples=["Jour"])
    value: str | None = Field(default=None, description="The value read", examples=["Lnudi"])
    fixed: str | None = Field(default=None, description="The value used instead (warnings)")
    entity: str | None = Field(default=None, examples=["teacher"])
    id: str | None = Field(default=None, examples=["T1"])


class ExcelCounts(BaseModel):
    days: int = 0
    periods: int = 0
    teachers: int = 0
    rooms: int = 0
    sections: int = 0
    groups: int = 0
    subgroups: int = 0
    subjects: int = 0
    lessons: int = 0
    unavailable: int = 0  # slots, all resources
    avoid: int = 0


class ExcelPreview(BaseModel):
    """What an import would write. Nothing is stored: confirm with ``POST .../import``."""

    valid: bool
    counts: ExcelCounts
    errors: list[SheetIssue] = Field(default_factory=list)
    warnings: list[SheetIssue] = Field(default_factory=list, description="Never block")
    instance: Instance | None = Field(default=None, description="Set when valid")
    naming: NamingReport = Field(
        default_factory=NamingReport,
        description="Proposals on the group names, and the decisions applied to this preview",
    )


def read_workbook(
    content: bytes, choices: NamingChoices | None = None, memory: Memory = NO_MEMORY
) -> ExcelPreview:
    """Preview of a workbook already accepted by ``upload.check_file``. Without ``choices``,
    the group-name decisions remembered in ``memory`` are applied."""
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_links=False)
    except Exception as exc:  # openpyxl raises many types on a damaged file
        raise RejectedFileError(422, "excel_unreadable", "the workbook cannot be read") from exc
    try:
        return _Reader(workbook, choices, memory).run()
    finally:
        workbook.close()


@dataclass(frozen=True)
class _Row:
    sheet: layout.Sheet
    title: str  # the sheet's title in the workbook, as the user named it
    row: int
    cols: dict[str, int]  # column key -> 0-based index in the sheet


@dataclass(frozen=True)
class _SlotRow:
    entity: str
    id: str
    kind: str  # unavailable | avoid
    slot: TimeSlot
    at: _Row


_RESOURCES = {
    "enseignant": "teacher",
    "enseignants": "teacher",
    "prof": "teacher",
    "professeur": "teacher",
    "salle": "room",
    "salles": "room",
    "groupe": "group",
    "groupes": "group",
    "section": "section",
    "sections": "section",
    "sous groupe": "subgroup",
    "sous groupes": "subgroup",
    "sousgroupe": "subgroup",
    "etablissement": "establishment",
}
_NATURES = {
    "indisponible": "unavailable",
    "indispo": "unavailable",
    "indisponibilite": "unavailable",
    "non disponible": "unavailable",
    "interdit": "unavailable",
    "a eviter": "avoid",
    "eviter": "avoid",
    "evite": "avoid",
    "voeu": "avoid",
}
_COLLECTION_OF_ENTITY = {
    "teacher": "teachers",
    "room": "rooms",
    "section": "sections",
    "group": "groups",
    "subgroup": "subgroups",
}
# Column of the cell an issue points at (in the row of its entity).
_LESSON_COLUMN = {
    IssueCode.UNKNOWN_SECTION: "section_id",
    IssueCode.UNKNOWN_GROUP: "group_id",
    IssueCode.UNKNOWN_SUBGROUP: "subgroup_id",
    IssueCode.GROUP_SIZE_MISSING: "size",
    IssueCode.GROUP_SIZE_WITH_SUBGROUPS: "size",
    IssueCode.UNKNOWN_SUBJECT: "subject_id",
    IssueCode.UNKNOWN_TEACHER: "teacher_id",
    IssueCode.DURATION_EXCEEDS_BLOCK: "duration",
    IssueCode.NO_COMPATIBLE_ROOM: "subject_id",
    IssueCode.VOLUME_NO_RHYTHM: "volume_h",
}
# Model fields read from one cell: the column of their errors.
_FIELD_COLUMN = {"sessions_per_week": "rhythm", "fortnightly_sessions": "rhythm"}
_PARSERS: dict[str, Callable[[Any], Any]] = {
    "capacity": vals.integer,
    "size": vals.integer,
    "volume_h": vals.hours,
    "duration": vals.integer,
    "kind": lambda value: _session_kind(value),  # lessons (a room's kind is read apart)
}


class _Reader:
    def __init__(
        self, workbook: Any, choices: NamingChoices | None = None, memory: Memory = NO_MEMORY
    ) -> None:
        self.workbook = workbook
        self.choices = choices
        self.memory = memory
        self.naming = NamingReport()
        self.errors: list[SheetIssue] = []
        self.warnings: list[SheetIssue] = []
        self.data: dict[str, Any] = {}
        self.rows: dict[tuple[str | int, ...], _Row] = {}  # Instance loc -> source row
        self.failed: list[tuple[str | int, ...]] = []  # locs already reported by the reader
        self.slots: list[_SlotRow] = []
        self.closed_rows: list[tuple[TimeSlot, _Row]] = []  # the establishment's closed slots
        self.period_starts: list[time | None] = []
        self.day_rows: list[tuple[Day, _Row]] = []
        self.titles: dict[str, str] = {}  # layout sheet name -> title in the workbook
        self.located: set[tuple[str, str, str]] = set()  # slot issues already placed

    # --- issues ---------------------------------------------------------------------------

    def _issue(
        self,
        code: str,
        message: str,
        at: _Row | layout.Sheet,
        key: str | None = None,
        **extra: Any,
    ) -> SheetIssue:
        sheet = at if isinstance(at, layout.Sheet) else at.sheet
        row = None if isinstance(at, layout.Sheet) else at.row
        index = at.cols.get(key) if isinstance(at, _Row) and key else None
        title = (
            self.titles.get(sheet.name, sheet.name) if isinstance(at, layout.Sheet) else at.title
        )
        return SheetIssue(
            code=code,
            message=message,
            sheet=title,
            row=row,
            column=get_column_letter(index + 1) if index is not None else None,
            header=sheet.column(key).header if key else None,
            **extra,
        )

    def error(
        self, code: str, message: str, at: _Row | layout.Sheet, key: str | None = None, **extra: Any
    ) -> None:
        self.errors.append(self._issue(code, message, at, key, **extra))

    def warn(
        self, code: str, message: str, at: _Row, key: str, value: str, fixed: str | None = None
    ) -> None:
        self.warnings.append(self._issue(code, message, at, key, value=value, fixed=fixed))

    def cell(
        self,
        at: _Row,
        raw: dict[str, Any],
        key: str,
        parse: Callable[[Any], Any],
        loc: tuple[str | int, ...],
    ) -> Any:
        """Parsed value of a required cell, or None after reporting why."""
        value = raw.get(key)
        if vals.is_blank(value):
            self.error("excel_required", f"{at.sheet.column(key).header}: value required", at, key)
            self.failed.append(loc)
            return None
        try:
            return parse(value)
        except vals.CellError as exc:
            self.error(exc.code, exc.message, at, key, value=vals.text(value))
            self.failed.append(loc)
            return None

    def optional(
        self,
        at: _Row,
        raw: dict[str, Any],
        key: str,
        parse: Callable[[Any], Any],
        loc: tuple[str | int, ...],
    ) -> Any:
        if vals.is_blank(raw.get(key)):
            return None
        return self.cell(at, raw, key, parse, loc)

    # --- sheets ---------------------------------------------------------------------------

    def run(self) -> ExcelPreview:
        sheets = {spec.name: self._find(spec) for spec in layout.SHEETS}  # None if absent
        self._grid(sheets[layout.GRID.name])
        for spec in layout.ENTITY_SHEETS:
            self._entities(spec, sheets[spec.name])
        self._naming()
        self._own_sections()
        self._references()
        self._slot_sheet(sheets[layout.SLOTS.name])
        self._session_kinds(sheets[layout.SESSION_KINDS.name])
        self._rhythms(sheets[layout.RHYTHMS.name])
        self._weights(sheets[layout.WEIGHTS.name])
        instance = self._validate()
        order = [self.titles.get(s.name, s.name) for s in layout.SHEETS]
        self.errors.sort(key=lambda i: (order.index(i.sheet), i.row or 0, i.column or ""))
        return ExcelPreview(
            valid=instance is not None,
            counts=self._counts(),
            errors=self.errors,
            warnings=self.warnings,
            instance=instance,
            naming=self.naming,
        )

    def _naming(self) -> None:
        """Group names: proposals, and the decisions applied (app.excel.naming). Rows merged or
        removed: the source locations and the failures follow the rows that remain."""
        data, origin, made, self.naming = naming_pass(self.data, self.choices, self.memory)
        lists = {c for c, items in data.items() if isinstance(items, list)}
        new_of = {old: new for new, old in origin.items()}

        def moved(loc: tuple[str | int, ...]) -> tuple[str | int, ...] | None:
            if len(loc) >= 2 and loc[0] in lists and isinstance(loc[1], int):
                new = new_of.get((str(loc[0]), loc[1]))
                return None if new is None else (*new, *loc[2:])
            return loc

        rows = {n: at for loc, at in self.rows.items() if (n := moved(loc)) is not None}
        rows.update({new: self.rows[old] for new, old in made.items() if old in self.rows})
        self.rows = rows
        self.failed = [n for loc in self.failed if (n := moved(loc)) is not None]
        self.data = data

    def _find(self, spec: layout.Sheet) -> ReadOnlyWorksheet | None:
        for title in self.workbook.sheetnames:
            ws = self.workbook[title]
            if spec.matches(title) and isinstance(ws, ReadOnlyWorksheet):
                self.titles[spec.name] = title
                return ws
        if not spec.optional:
            self.error("excel_missing_sheet", f"sheet '{spec.name}' is missing", spec)
        return None

    def _read(
        self, spec: layout.Sheet, ws: ReadOnlyWorksheet
    ) -> Iterator[tuple[_Row, dict[str, Any]]]:
        """Non-blank data rows of a sheet, as {column key: raw value}."""
        sheet: Any = ws  # the stubs type iter_rows for Worksheet only
        rows = sheet.iter_rows(min_row=1, max_col=layout.MAX_COLUMNS, values_only=True)
        header = next(rows, ())
        cols: dict[str, int] = {}
        missing = False
        for column in spec.columns:
            if not column.header:
                continue
            index = next((i for i, h in enumerate(header) if column.matches(h)), None)
            if index is not None:
                cols[column.key] = index
            elif column.required:
                missing = True
                self.error(
                    "excel_missing_column",
                    f"column '{column.header}' is missing",
                    _Row(spec, ws.title, 1, {}),
                    column.key,
                )
        if missing:
            self.failed.append((spec.collection or spec.entity or spec.name,))
            return
        limit = spec.data_row + layout.MAX_DATA_ROWS - 1
        for number, values in enumerate(rows, start=layout.FIRST_ROW):
            raw = {key: values[i] if i < len(values) else None for key, i in cols.items()}
            if all(vals.is_blank(v) for v in raw.values()):
                if number > limit + _TRAILING_ROWS:
                    raise _too_many_rows(spec)
                continue
            if number > limit:
                raise _too_many_rows(spec)
            if _is_example(raw):
                continue
            yield _Row(spec, ws.title, number, cols), raw

    def _grid(self, ws: ReadOnlyWorksheet | None) -> None:
        if ws is None:
            self.failed.append(("grid",))
            return
        periods: list[dict[str, Any]] = []
        days: list[str] = []
        for at, raw in self._read(layout.GRID, ws):
            if any(not vals.is_blank(raw.get(k)) for k in ("start", "end", "starts_block")):
                i = len(periods)
                loc: tuple[str | int, ...] = ("grid", "periods", i)
                self.rows[loc] = at
                period: dict[str, Any] = {}
                start = self.cell(at, raw, "start", vals.clock, (*loc, "start"))
                end = self.cell(at, raw, "end", vals.clock, (*loc, "end"))
                block = self.optional(at, raw, "starts_block", vals.yes_no, (*loc, "starts_block"))
                if start is not None:
                    period["start"] = vals.format_clock(start)
                if end is not None:
                    period["end"] = vals.format_clock(end)
                period["starts_block"] = (i == 0) if block is None else block
                self.period_starts.append(start)
                periods.append(period)
            if not vals.is_blank(raw.get("day")):
                loc = ("grid", "days", len(days))
                parsed = self.cell(at, raw, "day", vals.day, ("grid", "days"))
                if parsed is not None:
                    self.rows[loc] = at
                    self.day_rows.append((parsed, at))
                    days.append(parsed.value)
        self.data["grid"] = {"days": days, "periods": periods}

    def _entities(self, spec: layout.Sheet, ws: ReadOnlyWorksheet | None) -> None:
        assert spec.collection is not None
        items: list[dict[str, Any]] = []
        self.data[spec.collection] = items
        if ws is None:
            if not spec.optional:
                self.failed.append((spec.collection,))
            return
        for at, raw in self._read(spec, ws):
            loc: tuple[str | int, ...] = (spec.collection, len(items))
            self.rows[loc] = at
            item: dict[str, Any] = {}
            for column in spec.columns:
                key = column.key
                if (
                    key == "room_kind"
                    or key.startswith("room_kinds.")
                    or (key == "kind" and spec is layout.ROOMS)
                ):
                    if not vals.is_blank(raw.get(key)):
                        kind = self._room_kind(at, key, raw[key])
                        if key.startswith("room_kinds."):
                            item.setdefault("room_kinds", {})[key.split(".", 1)[1]] = kind
                        else:
                            item[key] = kind
                    continue
                if key == "rhythm":
                    self._lesson_rhythm(at, raw, loc, item)
                    continue
                parse = _PARSERS.get(key, vals.identifier)
                value = (
                    self.cell(at, raw, key, parse, (*loc, key))
                    if column.required
                    else self.optional(at, raw, key, parse, (*loc, key))
                )
                if value is not None:
                    item[key] = value
                    if column.is_id:
                        self._number_id(at, key, raw[key])
            if spec is layout.LESSONS:
                self._rhythm_or_volume(at, raw, loc)
            items.append(item)

    def _lesson_rhythm(
        self, at: _Row, raw: dict[str, Any], loc: tuple[str | int, ...], item: dict[str, Any]
    ) -> None:
        rhythm = self.optional(at, raw, "rhythm", vals.rhythm, (*loc, "sessions_per_week"))
        if rhythm is not None:
            item["sessions_per_week"], item["fortnightly_sessions"] = rhythm
        elif not vals.is_blank(raw.get("rhythm")):
            self.failed.append((*loc, "fortnightly_sessions"))

    def _rhythm_or_volume(self, at: _Row, raw: dict[str, Any], loc: tuple[str | int, ...]) -> None:
        """A lesson gives its rhythm or its volume: one of the two cells, not both."""
        rhythm, volume = (vals.is_blank(raw.get(k)) for k in ("rhythm", "volume_h"))
        if rhythm and volume:
            self.error(
                "excel_rhythm_required",
                "Rythme or Volume (h): one value required",
                at,
                "rhythm" if "rhythm" in at.cols or "volume_h" not in at.cols else "volume_h",
            )
        elif not rhythm and not volume:
            self.error(
                "excel_rhythm_and_volume",
                "fill Rythme or Volume (h), not both",
                at,
                "volume_h",
                value=vals.text(raw["volume_h"]),
            )
        elif (*loc, "volume_h") not in self.failed:
            return
        self.failed += [(*loc, k) for k in ("sessions_per_week", "fortnightly_sessions")]

    def _number_id(self, at: _Row, key: str, raw: Any) -> None:
        """An id read from a number cell: Excel already dropped any leading zero (007 -> 7)."""
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            ident = vals.text(raw)
            self.warn(
                "excel_id_number",
                f"identifier '{ident}' read from a number cell: leading zeros are lost",
                at,
                key,
                ident,
                ident,
            )

    def _room_kind(self, at: _Row, key: str, raw: Any) -> str:
        kind = vals.room_kind(raw)
        if kind != vals.text(raw):
            self.warn(
                "excel_room_kind_normalized",
                f"room kind '{vals.text(raw)}' read as '{kind}'",
                at,
                key,
                vals.text(raw),
                kind,
            )
        return kind

    def _resolve(self, collection: str, value: str, at: _Row, key: str) -> str | None:
        """The id ``value`` refers to: itself, or the only id equal to it ignoring case."""
        ids = [item.get("id") for item in self.data.get(collection, [])]
        if value in ids:
            return value
        matches = {i for i in ids if isinstance(i, str) and i.casefold() == value.casefold()}
        if len(matches) != 1:
            return self._group_alias(value, ids, at, key) if collection == "groups" else None
        fixed = matches.pop()
        self.warn(
            "excel_reference_case",
            f"'{value}' corrected to '{fixed}'",
            at,
            key,
            value,
            fixed,
        )
        return fixed

    def _group_alias(self, value: str, ids: list[Any], at: _Row, key: str) -> str | None:
        """A group written another way, as a confirmed decision says: the same spelling, or
        another spelling of the same name. Read on sheets without proposals too."""
        applied = self.naming.applied.aliases
        target = next((a.group_id for a in applied if a.spelling == value), None)
        if target is None:
            target = next(
                (a.group_id for a in applied if name_key(a.spelling) == name_key(value)), None
            )
        if target is None or target not in ids:
            return None
        self.warn(
            "excel_group_alias",
            f"'{value}' read as group '{target}' (confirmed spelling)",
            at,
            key,
            value,
            target,
        )
        return target

    def _own_sections(self) -> None:
        """A group without a section forms its own (same id and name), said by a warning."""
        sections = self.data.setdefault("sections", [])
        taken = {str(s.get("id")) for s in sections}
        for i, group in enumerate(self.data.get("groups", [])):
            if (
                "section_id" in group
                or "id" not in group
                or ("groups", i, "section_id") in (self.failed)
            ):
                continue
            section_id = section_id_for(group["id"], taken)
            taken.add(section_id)
            sections.append({"id": section_id, "name": group.get("name", group["id"])})
            group["section_id"] = section_id
            self.warn(
                "excel_group_own_section",
                f"group '{group['id']}' has no section: it forms its own, '{section_id}'",
                self.rows[("groups", i)],
                "section_id",
                "",
                section_id,
            )

    def _references(self) -> None:
        for collection, refs in (
            ("groups", (("section_id", "sections"),)),
            ("subgroups", (("group_id", "groups"),)),
            (
                "lessons",
                (
                    ("section_id", "sections"),
                    ("group_id", "groups"),
                    ("subgroup_id", "subgroups"),
                    ("subject_id", "subjects"),
                    ("teacher_id", "teachers"),
                ),
            ),
        ):
            for i, item in enumerate(self.data.get(collection, [])):
                at = self.rows[(collection, i)]
                for key, target in refs:
                    if key in item:
                        item[key] = self._resolve(target, item[key], at, key) or item[key]

    def _slot_sheet(self, ws: ReadOnlyWorksheet | None) -> None:
        if ws is None:
            return
        for at, raw in self._read(layout.SLOTS, ws):
            loc: tuple[str | int, ...] = ("slots", at.row)
            resource = self.cell(at, raw, "resource", _resource, loc)
            if resource == "establishment":
                self._closed_slot(at, raw, loc)
                continue
            ident = self.cell(at, raw, "id", vals.identifier, loc)
            if ident is not None:
                self._number_id(at, "id", raw["id"])
            day = self.cell(at, raw, "day", vals.day, loc)
            nature = self.optional(at, raw, "nature", _nature, loc) or "unavailable"
            periods = self._slot_periods(at, raw)
            if resource is None or ident is None or day is None or periods is None:
                continue
            if nature == "avoid" and resource != "teacher":
                self.error(
                    "excel_avoid_only_teacher",
                    "only a teacher can avoid a slot",
                    at,
                    "nature",
                    value=vals.text(raw.get("nature")),
                )
                continue
            collection = _COLLECTION_OF_ENTITY[resource]
            found = self._resolve(collection, ident, at, "id")
            target = next(
                (r for r in self.data.get(collection, []) if found and r.get("id") == found), None
            )
            if target is None:
                self.error(
                    "excel_unknown_resource",
                    f"unknown {resource} '{ident}'",
                    at,
                    "id",
                    value=ident,
                    entity=resource,
                    id=ident,
                )
                continue
            for period in periods:
                slot = TimeSlot(day=day, period=period)
                target.setdefault(nature, []).append({"day": day.value, "period": period})
                self.slots.append(_SlotRow(resource, target["id"], nature, slot, at))

    def _closed_slot(self, at: _Row, raw: dict[str, Any], loc: tuple[str | int, ...]) -> None:
        """A row of the establishment: slots closed to everyone (the grid's ``closed``)."""
        if not vals.is_blank(raw.get("id")):
            self.error(
                "excel_establishment_without_id",
                "a closed slot of the establishment takes no identifier",
                at,
                "id",
                value=vals.text(raw.get("id")),
            )
            return
        day = self.cell(at, raw, "day", vals.day, loc)
        nature = self.optional(at, raw, "nature", _nature, loc) or "unavailable"
        periods = self._slot_periods(at, raw)
        if nature == "avoid":
            self.error(
                "excel_avoid_only_teacher",
                "only a teacher can avoid a slot",
                at,
                "nature",
                value=vals.text(raw.get("nature")),
            )
            return
        if day is None or periods is None or "grid" not in self.data:
            return
        closed = self.data["grid"].setdefault("closed", [])
        for period in periods:
            closed.append({"day": day.value, "period": period})
            self.closed_rows.append((TimeSlot(day=day, period=period), at))

    def _slot_periods(self, at: _Row, raw: dict[str, Any]) -> list[int] | None:
        value = raw.get("period")
        if vals.is_blank(value):
            return list(range(len(self.period_starts)))  # the whole day
        if not isinstance(value, bool) and isinstance(value, (int, float, str)):
            try:
                number = vals.integer(value)
            except vals.CellError:
                pass
            else:
                if number >= 1:
                    return [number - 1]
                self._unknown_period(at, value)
                return None
        try:
            # "08:30 - 10:00" names the period by its start.
            start = vals.clock(
                value.replace("\u2013", "-").split("-")[0] if isinstance(value, str) else value
            )
        except vals.CellError:
            start = None
        if start is not None and start in self.period_starts:
            return [self.period_starts.index(start)]
        self._unknown_period(at, value)
        return None

    def _unknown_period(self, at: _Row, value: Any) -> None:
        self.error(
            "excel_unknown_period",
            f"no period of the grid starts at '{vals.text(value)}'",
            at,
            "period",
            value=vals.text(value),
        )

    def _session_kinds(self, ws: ReadOnlyWorksheet | None) -> None:
        if ws is None:
            return
        kinds: dict[str, str] = {}
        for at, raw in self._read(layout.SESSION_KINDS, ws):
            loc = ("session_room_kinds", at.row)
            kind = self.cell(at, raw, "kind", _session_kind, loc)
            if kind is None:
                continue
            self.rows[("session_room_kinds", kind)] = at
            if not vals.is_blank(raw.get("room_kind")):
                kinds[kind] = self._room_kind(at, "room_kind", raw["room_kind"])
        self.data["session_room_kinds"] = kinds

    def _rhythms(self, ws: ReadOnlyWorksheet | None) -> None:
        if ws is None:
            return
        rhythms: list[dict[str, Any]] = []
        for at, raw in self._read(layout.RHYTHMS, ws):
            loc: tuple[str | int, ...] = ("semester", "rhythms", len(rhythms))
            self.rows[loc] = at
            line: dict[str, Any] = {}
            volume = self.cell(at, raw, "volume_h", vals.hours, (*loc, "volume_h"))
            rhythm = self.cell(at, raw, "rhythm", vals.rhythm, (*loc, "sessions_per_week"))
            if rhythm is None:
                self.failed.append((*loc, "fortnightly_sessions"))
            confirm = self.optional(at, raw, "to_confirm", vals.yes_no, (*loc, "to_confirm"))
            if volume is not None:
                line["volume_h"] = volume
            if rhythm is not None:
                line["sessions_per_week"], line["fortnightly_sessions"] = rhythm
            line["to_confirm"] = bool(confirm)
            rhythms.append(line)
        if rhythms:  # an empty sheet keeps the built-in table
            self.data["semester"] = {"rhythms": rhythms}

    def _weights(self, ws: ReadOnlyWorksheet | None) -> None:
        if ws is None:
            return
        by_label = {vals.fold(label): key for key, label in layout.WEIGHT_LABELS.items()}
        by_label.update({vals.fold(key): key for key in layout.WEIGHT_LABELS})
        weights: dict[str, int] = {}
        for at, raw in self._read(layout.WEIGHTS, ws):
            label = raw.get("criterion")
            key = by_label.get(vals.fold(vals.text(label))) if not vals.is_blank(label) else None
            if key is None:
                self.error(
                    "excel_unknown_criterion",
                    f"unknown criterion '{vals.text(label)}'",
                    at,
                    "criterion",
                    value=vals.text(label),
                )
                continue
            self.rows[("weights", key)] = at
            weight = self.optional(at, raw, "weight", vals.integer, ("weights", key))
            if weight is not None:
                weights[key] = weight
        self.data["weights"] = weights

    # --- validation by the models ---------------------------------------------------------

    def _validate(self) -> Instance | None:
        try:
            instance = Instance.model_validate(self.data)
        except ValidationError as exc:
            for issue in consistency_issues(exc):
                self._consistency(issue)
            for detail in exc.errors():
                if detail["type"] != CONSISTENCY_ERROR:
                    self._field_error(detail)
            return None
        return None if self.errors else instance

    def _field_error(self, detail: Any) -> None:
        loc = tuple(detail["loc"])
        if any(loc[: len(f)] == f for f in self.failed):
            return  # already reported on its cell
        code, msg = detail["type"], detail["msg"]
        message = f"{'.'.join(str(p) for p in loc)}: {msg}" if loc else msg
        raw = detail.get("input")
        value = vals.text(raw) if isinstance(raw, (str, int, float)) else None
        if loc[:1] == ("grid",):
            self._grid_error(loc, code, message, detail.get("ctx") or {}, value)
            return
        at = self.rows.get(loc[:2])
        sheet = layout.SHEET_OF_COLLECTION.get(str(loc[0])) if loc else None
        key: str | None = None
        if loc[:1] == ("weights",):
            sheet, key = layout.WEIGHTS, "weight"
        elif loc[:1] == ("session_room_kinds",):
            sheet, key = layout.SESSION_KINDS, "room_kind"
        elif loc[:1] == ("semester",):
            at, sheet = self.rows.get(loc[:3]), layout.RHYTHMS
            key = str(loc[3]) if len(loc) > 3 else "rhythm"
        elif len(loc) > 3 and loc[2] == "room_kinds":
            key = f"room_kinds.{loc[3]}"
        elif len(loc) > 2 and isinstance(loc[2], str):
            key = loc[2]
        key = _FIELD_COLUMN.get(key, key) if key else None
        if at is not None:
            known = key if key in at.cols else None
            self.error(code, message, at, known, value=value)
        else:
            self.error(code, message, sheet or layout.GRID, value=value)

    def _grid_error(
        self,
        loc: tuple[str | int, ...],
        code: str,
        message: str,
        ctx: dict[str, Any],
        value: str | None,
    ) -> None:
        problems = ctx.get("grid_problems")
        if len(loc) == 1 and problems:
            for problem in problems:
                if problem["kind"] == GRID_CLOSED_OUTSIDE:
                    slot = TimeSlot(day=Day(problem["day"]), period=problem["period"])
                    for closed, row in self.closed_rows:
                        if closed == slot:
                            self.error(code, message, row, "period")
                elif problem["kind"] == GRID_DUPLICATE_DAY:
                    rows = [r for d, r in self.day_rows if d.value == problem["day"]]
                    for again in rows[1:]:
                        self.error(code, message, again, "day", value=problem["day"])
                else:
                    key = "starts_block" if problem["kind"] == GRID_FIRST_NOT_BLOCK else "start"
                    assert problem["kind"] in (GRID_FIRST_NOT_BLOCK, GRID_OVERLAP), problem
                    period = self.rows.get(("grid", "periods", problem["period"]))
                    self.error(code, message, period or layout.GRID, key if period else None)
            return
        at = self.rows.get(loc[:3])
        if at is None:
            list_key = "day" if loc[1:2] == ("days",) else "start" if len(loc) > 1 else None
            self.error(code, message, layout.GRID, value=value)
            if list_key:  # an empty list: point at its column, without a row
                self.errors[-1].header = layout.GRID.column(list_key).header
            return
        field = loc[3] if len(loc) > 3 else "day" if loc[1] == "days" else "end"
        self.error(code, message, at, str(field), value=value)

    def _consistency(self, issue: Issue) -> None:
        extra = {"entity": issue.entity, "id": issue.id}
        spec = layout.SHEET_OF_ENTITY[issue.entity]
        assert spec.collection is not None
        rows = [
            self.rows[(spec.collection, i)]
            for i, item in enumerate(self.data[spec.collection])
            if item.get("id") == issue.id
        ]
        if issue.code is IssueCode.DUPLICATE_ID:
            for at in rows[1:]:
                self.error(issue.code.value, issue.message, at, "id", value=issue.id, **extra)
            return
        if issue.code in (IssueCode.SLOT_OUTSIDE_GRID, IssueCode.AVOID_UNAVAILABLE_OVERLAP):
            # One issue per faulty slot, but every faulty row is placed on the first one.
            done = (issue.code.value, issue.entity, issue.id)
            if done in self.located:
                return
            self.located.add(done)
            slots = self._faulty_slots(issue)
            for slot_row in slots:
                if issue.code is IssueCode.AVOID_UNAVAILABLE_OVERLAP:
                    key = "nature"
                else:
                    days = self.data["grid"]["days"]
                    key = "day" if slot_row.slot.day.value not in days else "period"
                self.error(issue.code.value, issue.message, slot_row.at, key, **extra)
            if slots:
                return
        column = _LESSON_COLUMN.get(issue.code, "id")
        if not rows:
            self.error(issue.code.value, issue.message, spec, **extra)
        else:
            known = column if column in rows[0].cols else None
            self.error(issue.code.value, issue.message, rows[0], known, **extra)

    def _faulty_slots(self, issue: Issue) -> list[_SlotRow]:
        mine = [s for s in self.slots if s.entity == issue.entity and s.id == issue.id]
        if issue.code is IssueCode.SLOT_OUTSIDE_GRID:
            grid = TimeGrid.model_validate(self.data["grid"])
            return [s for s in mine if not grid.contains(s.slot)]
        both = {s.slot for s in mine if s.kind == "avoid"} & {
            s.slot for s in mine if s.kind == "unavailable"
        }
        return [s for s in mine if s.slot in both]

    def _counts(self) -> ExcelCounts:
        grid = self.data.get("grid", {})
        return ExcelCounts(
            days=len(grid.get("days", [])),
            periods=len(grid.get("periods", [])),
            teachers=len(self.data.get("teachers", [])),
            rooms=len(self.data.get("rooms", [])),
            sections=len(self.data.get("sections", [])),
            groups=len(self.data.get("groups", [])),
            subgroups=len(self.data.get("subgroups", [])),
            subjects=len(self.data.get("subjects", [])),
            lessons=len(self.data.get("lessons", [])),
            unavailable=len({(s.entity, s.id, s.slot) for s in self.slots if s.kind != "avoid"}),
            avoid=len({(s.entity, s.id, s.slot) for s in self.slots if s.kind == "avoid"}),
        )


def _is_example(raw: dict[str, Any]) -> bool:
    """A row of examples: every filled cell starts with "ex." (never a real value)."""
    prefix = layout.EXAMPLE_PREFIX.casefold()
    return all(
        vals.text(v).casefold().startswith(prefix) for v in raw.values() if not vals.is_blank(v)
    )


def _too_many_rows(spec: layout.Sheet) -> RejectedFileError:
    return RejectedFileError(
        422,
        "excel_too_many_rows",
        f"sheet '{spec.name}' has more than {layout.MAX_DATA_ROWS} data rows",
    )


def _resource(value: Any) -> str:
    found = _RESOURCES.get(vals.fold(vals.text(value)))
    if found is None:
        raise vals.CellError(
            "excel_unknown_resource_type",
            "Enseignant, Salle, Section, Groupe, Sous-groupe or Établissement expected, "
            f"got '{vals.text(value)}'",
        )
    return found


def _session_kind(value: Any) -> str:
    folded = vals.fold(vals.text(value)).replace(" ", "").upper()
    if folded not in SessionKind.__members__:
        raise vals.CellError(
            "excel_invalid_session_kind",
            f"C, TD, TP or CI expected, got '{vals.text(value)}'",
        )
    return SessionKind[folded].value


def _nature(value: Any) -> str:
    found = _NATURES.get(vals.fold(vals.text(value)))
    if found is None:
        raise vals.CellError(
            "excel_invalid_nature",
            f"Indisponible or À éviter expected, got '{vals.text(value)}'",
        )
    return found
