import io
import json
import re
import zipfile
from datetime import time
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.excel import layout, writer
from app.excel.reader import ExcelPreview, SheetIssue, read_workbook
from app.excel.upload import MAX_BYTES, RejectedFileError, check_file
from solver.models import Instance
from tests.conftest import SAMPLES_DIR
from tests.generators import nested_case
from tests.xlsx import append, build, edit, exported, headers, remove_sheet

GRID, TEACHERS, ROOMS, GROUPS = (
    layout.GRID.name,
    layout.TEACHERS.name,
    layout.ROOMS.name,
    layout.GROUPS.name,
)
SUBJECTS, LESSONS, SLOTS, WEIGHTS = (
    layout.SUBJECTS.name,
    layout.LESSONS.name,
    layout.SLOTS.name,
    layout.WEIGHTS.name,
)
RHYTHMS = layout.RHYTHMS.name


def preview(content: bytes) -> ExcelPreview:
    check_file("donnees.xlsx", content)
    return read_workbook(content)


def located(issues: list[SheetIssue]) -> list[tuple[str, str, int | None, str | None]]:
    return [(i.code, i.sheet, i.row, i.column) for i in issues]


def only_error(content: bytes) -> SheetIssue:
    result = preview(content)
    assert not result.valid
    assert result.instance is None
    assert len(result.errors) == 1, located(result.errors)
    return result.errors[0]


@pytest.fixture
def mini() -> bytes:
    """mini.json exported. Rows: grid periods 3-6 (A-C), days E3-E7; teachers T1-T3 on
    rows 3-5; slots: T1 FRI 0-3 (rows 3-6), T3 MON 0-1 (7-8), T2 avoid (9-11), T3 avoid
    (12-13)."""
    data = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    return exported(data)


# --- round trip -------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["mini.json", "s.json", "m.json"])
def test_export_then_read_gives_the_same_instance(name: str) -> None:
    data = json.loads((SAMPLES_DIR / name).read_text(encoding="utf-8"))

    result = preview(exported(data))

    assert result.errors == [] and result.warnings == []
    assert result.valid
    assert result.instance == Instance.model_validate(data)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_nested_instance_round_trip(seed: int) -> None:
    instance = nested_case(seed).instance
    data = instance.model_dump(mode="json")

    result = preview(exported(data))

    assert result.errors == [] and result.warnings == []
    assert result.instance == Instance.model_validate(data)
    assert (result.counts.sections, result.counts.subgroups) == (
        len(instance.sections),
        len(instance.subgroups),
    )


def test_fortnightly_sessions_and_volumes_round_trip() -> None:
    data = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    data["lessons"][0] |= {"sessions_per_week": 1, "fortnightly_sessions": 1}
    data["lessons"][1] |= {"sessions_per_week": 0, "fortnightly_sessions": 1}
    del data["lessons"][2]["sessions_per_week"]
    data["lessons"][2]["volume_h"] = 42  # duration 2: the 21 h line, once a week

    content = exported(data)
    result = preview(content)

    assert result.errors == [] and result.warnings == []
    assert result.instance == Instance.model_validate(data)
    ws = load_workbook(io.BytesIO(content))[LESSONS]
    assert [ws[f"G{r}"].value for r in (3, 4, 5)] == ["1+Q", "Q", None]
    assert ws["H5"].value == 42


def test_rhythm_column_accepts_its_old_name(mini: bytes) -> None:
    result = preview(edit(mini, LESSONS, {"G1": "Séances par semaine", "G3": "1+Q"}))

    assert result.instance is not None
    assert (
        result.instance.lessons[0].sessions_per_week,
        result.instance.lessons[0].fortnightly_sessions,
    ) == (1, 1)


def test_rhythms_sheet(mini: bytes) -> None:
    # Rows 3-9: the built-in table, 7 h ... 63 h. 25 h becomes the 21 h line's rhythm.
    result = preview(edit(edit(mini, RHYTHMS, {"A6": 25}), LESSONS, {"G3": None, "H3": 25}))

    assert result.errors == []
    assert result.instance is not None
    assert result.instance.lessons[0].sessions_per_week == 1
    assert [r.volume_h for r in result.instance.semester.rhythms][3] == 25
    assert [r.to_confirm for r in result.instance.semester.rhythms][:3] == [False, True, False]

    twice = preview(edit(mini, RHYTHMS, {"A4": 7}))
    assert [(e.code, e.sheet) for e in twice.errors] == [("duplicate_volume", RHYTHMS)]

    without = preview(remove_sheet(mini, RHYTHMS))
    assert without.instance is not None and without.instance.semester.rhythms == (
        Instance.model_validate(
            json.loads((SAMPLES_DIR / "mini.json").read_text())
        ).semester.rhythms
    )


def test_session_kinds_sheet(mini: bytes) -> None:
    sheet = layout.SESSION_KINDS.name
    # Rows 2-5: C, TD, TP, CI (no example row; mini.json has no CI lesson).
    result = preview(edit(mini, sheet, {"B5": "Labo Info", "A4": "TX"}))

    assert located(result.errors) == [("excel_invalid_session_kind", sheet, 4, "A")]
    result = preview(edit(mini, sheet, {"B5": "Labo Info"}))
    assert result.instance is not None
    assert result.instance.session_room_kinds.CI == "labo_info"


def test_counts(mini: bytes) -> None:
    counts = preview(mini).counts
    assert counts.model_dump() == {
        "days": 5,
        "periods": 4,
        "teachers": 3,
        "rooms": 2,
        "sections": 2,
        "groups": 2,
        "subgroups": 0,
        "subjects": 3,
        "lessons": 6,
        "unavailable": 6,
        "avoid": 5,
    }


# --- template ---------------------------------------------------------------------------


def test_template_layout() -> None:
    wb = load_workbook(io.BytesIO(writer.template()))

    assert wb.sheetnames == [layout.README_TITLE, *(s.name for s in layout.SHEETS)]
    for spec in layout.SHEETS:
        ws = wb[spec.name]
        assert [ws.cell(1, i + 1).value for i in range(len(spec.columns))] == [
            c.header or None for c in spec.columns
        ]
        if spec.example:
            row = tuple(ws.cell(2, i + 1).value for i in range(len(spec.example)))
            assert row == spec.example_row
            assert all(v is None or str(v).startswith("ex. ") for v in row)
    weights = wb[WEIGHTS]
    assert [weights.cell(r, 1).value for r in range(2, 2 + len(layout.WEIGHT_LABELS))] == list(
        layout.WEIGHT_LABELS.values()
    )
    assert set(wb.defined_names) == {"Enseignant", "Salle", "Section", "Groupe", "Sous_groupe"}


def test_template_lists_never_refuse_a_value_typed_by_hand() -> None:
    wb = load_workbook(io.BytesIO(writer.template()))

    validations = [v for ws in wb.worksheets for v in ws.data_validations.dataValidation]

    assert len(validations) == 27
    assert all(v.type == "list" and v.showErrorMessage is False for v in validations)
    assert all(v.allow_blank for v in validations)
    slots = wb[SLOTS].data_validations.dataValidation
    assert any(v.formula1 == 'INDIRECT(SUBSTITUTE($A2,"-","_"))' for v in slots)


def test_empty_template_reports_missing_data_only() -> None:
    result = preview(writer.template())

    assert located(result.errors) == [
        ("too_short", GRID, None, None),
        ("too_short", GRID, None, None),
        ("too_short", ROOMS, None, None),
    ]
    assert {e.header for e in result.errors[:2]} == {"Jours travaillés", "Début"}
    assert result.warnings == []


def test_filled_template_keeps_the_example_row_out() -> None:
    content = writer.template()
    content = append(content, GRID, [("8h30", "10h", "", None, "Lundi")])
    content = append(content, TEACHERS, [("P1", "Mme Trabelsi")])
    content = append(content, ROOMS, [("R1", "Salle 1", 30)])
    content = append(content, layout.SECTIONS.name, [("L1", "1re année")])
    content = append(content, GROUPS, [("G1", "Groupe 1", "L1", 20)])
    content = append(content, SUBJECTS, [("MATH", "Maths")])
    content = append(content, LESSONS, [("C1", None, "G1", None, "MATH", "P1", 1)])

    result = preview(content)

    assert result.errors == []
    assert result.instance is not None
    assert [t.id for t in result.instance.teachers] == ["P1"]  # not T1, the example
    assert [s.id for s in result.instance.subjects] == ["MATH"]
    assert result.instance.teachers[0].unavailable == frozenset()  # example slot skipped


def test_example_row_typed_over_is_data() -> None:
    # Real values typed over the examples, even equal to them: data.
    content = edit(writer.template(), GRID, {"A2": "08:30", "B2": "10:00", "C2": "Oui"})
    content = edit(content, GRID, {"E2": "Lundi"})
    content = edit(content, TEACHERS, {"A2": "T1", "B2": "Mme Ben Salah"})
    content = edit(content, ROOMS, {"A2": "S1", "B2": "Salle 1", "C2": 30, "D2": "standard"})
    content = edit(content, layout.SECTIONS.name, {"A2": "L1-GEST", "B2": "1re année Gestion"})
    content = edit(content, GROUPS, {"A2": "G1", "B2": "1re année A", "C2": "L1-GEST", "D2": 24})
    content = edit(content, layout.SUBGROUPS.name, {f"{c}2": None for c in "ABCD"})
    content = edit(content, SUBJECTS, {"A2": "MATH", "B2": "Mathématiques", "C2": None})
    content = edit(content, LESSONS, {"A2": "C1", "B2": None, "C2": "G1", "D2": None})
    content = edit(
        content, LESSONS, {"E2": "MATH", "F2": "T1", "G2": 2, "H2": None, "I2": 1, "J2": "TD"}
    )
    content = edit(content, SLOTS, {"A2": None, "B2": None, "C2": None, "D2": None, "E2": None})

    result = preview(content)

    assert located(result.errors) == []
    assert result.counts.model_dump() == {
        "days": 1,
        "periods": 1,
        "teachers": 1,
        "rooms": 1,
        "sections": 1,
        "groups": 1,
        "subgroups": 0,
        "subjects": 1,
        "lessons": 1,
        "unavailable": 0,
        "avoid": 0,
    }


def test_half_overwritten_example_is_reported(mini: bytes) -> None:
    error = only_error(edit(mini, ROOMS, {"A2": "R9", "B2": "Salle 9"}))  # C2 "ex. 30"
    assert (error.code, error.row, error.column, error.value) == (
        "excel_invalid_number",
        2,
        "C",
        "ex. 30",
    )


# --- tolerance --------------------------------------------------------------------------


def _typed_by_hand() -> bytes:
    """A workbook typed without the template: reordered, lower-case or shortened headers,
    an extra column, blank rows, numbers as ids, Arabic and abbreviated days."""
    return build(
        {
            "grille ": [
                ("jours", None, "début", "FIN", "après une pause"),
                ("lun", None, "8h30", "10:00", "x"),
                ("الثلاثاء", None, "10h15", "11.45", None),
                (None, None, None, None, None),
                ("Mer.", None, "13:00", "14h30", "oui"),
                (None, None, None, None, None),
            ],
            "ENSEIGNANTS": [
                ("Nom", "Identifiant", "Remarque"),
                ("  Mme   Ben Ali ", "T1", "titulaire"),
                (None, None, None),
                ("M. Gharbi", 12, None),
            ],
            "Salles": [
                ("Id", "Nom", "Capacité", "Type"),
                ("R1", "Salle 1", "30", None),
                ("LAB", "Labo", 24.0, "Labo Info"),
            ],
            "Groupes": [("Identifiant", "Nom", "Effectif"), ("G1", "Groupe 1", 22)],
            "Matières": [
                ("Identifiant", "Nom", "Type de salle"),
                ("MATH", "Maths", ""),
                ("INFO", "Info", "Labo Info"),
            ],
            "Cours": [
                ("Identifiant", "Groupe", "Matière", "Enseignant", "Séances", "Durée"),
                ("C1", "g1", "MATH", "t1", 2, None),
                ("C2", "G1", "INFO", "12", 1, 2),
            ],
            "Indisponibilités": [
                ("Ressource", "Identifiant", "Jour", "Créneau", "Nature"),
                ("enseignant", "T1", "Mardi", None, None),
                ("Enseignant", "12", "lundi", "8h30 - 10h00", "à éviter"),
                ("salle", "lab", "الأربعاء", 1, "Indisponible"),
                ("Groupe", "G1", "LUN", time(10, 15), "indispo"),
            ],
        }
    )


def test_values_typed_by_hand_are_read() -> None:
    result = preview(_typed_by_hand())

    assert result.errors == []
    assert result.instance == Instance.model_validate(
        {
            "grid": {
                "days": ["MON", "TUE", "WED"],
                "periods": [
                    {"start": "08:30", "end": "10:00", "starts_block": True},
                    {"start": "10:15", "end": "11:45"},
                    {"start": "13:00", "end": "14:30", "starts_block": True},
                ],
            },
            "teachers": [
                {
                    "id": "T1",
                    "name": "Mme Ben Ali",
                    "unavailable": [{"day": "TUE", "period": p} for p in range(3)],
                },
                {"id": "12", "name": "M. Gharbi", "avoid": [{"day": "MON", "period": 0}]},
            ],
            "rooms": [
                {"id": "R1", "name": "Salle 1", "capacity": 30},
                {
                    "id": "LAB",
                    "name": "Labo",
                    "capacity": 24,
                    "kind": "labo_info",
                    "unavailable": [{"day": "WED", "period": 0}],
                },
            ],
            "sections": [{"id": "G1", "name": "Groupe 1"}],
            "groups": [
                {
                    "id": "G1",
                    "name": "Groupe 1",
                    "section_id": "G1",
                    "size": 22,
                    "unavailable": [{"day": "MON", "period": 1}],
                }
            ],
            "subjects": [
                {"id": "MATH", "name": "Maths"},
                {"id": "INFO", "name": "Info", "room_kind": "labo_info"},
            ],
            "lessons": [
                {
                    "id": "C1",
                    "group_id": "G1",
                    "subject_id": "MATH",
                    "teacher_id": "T1",
                    "sessions_per_week": 2,
                },
                {
                    "id": "C2",
                    "group_id": "G1",
                    "subject_id": "INFO",
                    "teacher_id": "12",
                    "sessions_per_week": 1,
                    "duration": 2,
                },
            ],
        }
    )


def test_corrections_are_never_silent() -> None:
    result = preview(_typed_by_hand())

    assert [(w.code, w.sheet, w.row, w.column, w.value, w.fixed) for w in result.warnings] == [
        ("excel_id_number", "ENSEIGNANTS", 4, "B", "12", "12"),
        ("excel_room_kind_normalized", "Salles", 3, "D", "Labo Info", "labo_info"),
        ("excel_room_kind_normalized", "Matières", 3, "C", "Labo Info", "labo_info"),
        ("excel_group_own_section", "Groupes", 2, None, "", "G1"),
        ("excel_reference_case", "Cours", 2, "B", "g1", "G1"),
        ("excel_reference_case", "Cours", 2, "D", "t1", "T1"),
        ("excel_reference_case", "Indisponibilités", 4, "B", "lab", "LAB"),  # the user's title
    ]
    assert result.valid  # warnings never block


def test_id_columns_are_text_formatted(mini: bytes) -> None:
    wb = load_workbook(io.BytesIO(mini))

    for spec in layout.SHEETS:
        ws = wb[spec.name]
        for c, column in enumerate(spec.columns, start=1):
            letter = get_column_letter(c)
            fmt = "@" if column.is_id else "General"
            # The column default (cells typed later) and the exported cells.
            assert ws.column_dimensions[letter].number_format == fmt, (spec.name, letter)
            if spec.name in (TEACHERS, LESSONS, SLOTS):
                assert ws.cell(spec.data_row, c).number_format == fmt, (spec.name, letter)
    assert {(s.name, c.key) for s in layout.SHEETS for c in s.columns if c.is_id} == {
        *((s.name, "id") for s in layout.ENTITY_SHEETS),
        (GROUPS, "section_id"),
        (layout.SUBGROUPS.name, "group_id"),
        (LESSONS, "section_id"),
        (LESSONS, "group_id"),
        (LESSONS, "subgroup_id"),
        (LESSONS, "subject_id"),
        (LESSONS, "teacher_id"),
        (SLOTS, "id"),
    }


def _with_teacher(content: bytes, ident: Any) -> bytes:
    """A new teacher ``ident`` (row 6), one lesson (row 9) and one slot (row 14) of theirs."""
    content = append(content, TEACHERS, [(ident, "M. Zéro")])
    content = append(content, LESSONS, [("L7", None, "G2", None, "FR", ident, 1)])
    return append(content, SLOTS, [("Enseignant", ident, "Lundi", None, "Indisponible")])


def test_text_id_keeps_its_leading_zeros(mini: bytes) -> None:
    result = preview(_with_teacher(mini, "007"))

    assert result.errors == [] and result.warnings == []
    assert result.instance is not None
    teacher = result.instance.teachers[-1]
    assert teacher.id == "007" and len(teacher.unavailable) == 4
    assert result.instance.lessons[-1].teacher_id == "007"


def test_id_read_as_a_number_is_a_warning(mini: bytes) -> None:
    """Excel turned 007 into 7 before the reader: say so on every id cell concerned."""
    result = preview(_with_teacher(mini, 7))

    assert result.errors == []
    assert [(w.code, w.sheet, w.row, w.column, w.value, w.fixed) for w in result.warnings] == [
        ("excel_id_number", TEACHERS, 6, "A", "7", "7"),
        ("excel_id_number", LESSONS, 9, "F", "7", "7"),
        ("excel_id_number", SLOTS, 14, "B", "7", "7"),
    ]
    assert {w.header for w in result.warnings} == {"Identifiant", "Enseignant"}


def test_ambiguous_case_is_not_corrected(mini: bytes) -> None:
    content = append(mini, TEACHERS, [("t1", "Homonyme")])
    content = edit(content, LESSONS, {"F3": "T1"})
    content = edit(content, LESSONS, {"F4": "t2 "})  # only T2: corrected
    result = preview(edit(content, SLOTS, {"B3": "T9"}))

    assert located(result.errors) == [("excel_unknown_resource", SLOTS, 3, "B")]
    assert [(w.value, w.fixed) for w in result.warnings] == [("t2", "T2")]


# --- errors located on their cell -------------------------------------------------------


def test_closed_slots_round_trip() -> None:
    data = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    data["grid"]["closed"] = [{"day": "WED", "period": 2}, {"day": "FRI", "period": 3}]

    content = exported(data)
    result = preview(content)

    assert result.errors == [] and result.warnings == []
    assert result.instance == Instance.model_validate(data)
    ws = load_workbook(io.BytesIO(content))[SLOTS]
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=3)]
    assert rows[-2:] == [
        ["Établissement", None, "Mercredi", "13:00", "Indisponible"],
        ["Établissement", None, "Vendredi", "14:45", "Indisponible"],
    ]


def test_closed_whole_day_is_read(mini: bytes) -> None:
    content = append(mini, SLOTS, [("Établissement", None, "Jeudi", None, None)])

    result = preview(content)

    assert result.errors == []
    assert result.instance is not None
    assert {(s.day.value, s.period) for s in result.instance.grid.closed} == {
        ("THU", p) for p in range(4)
    }


@pytest.mark.parametrize(
    ("sheet", "cells", "expected"),
    [
        (TEACHERS, {"B4": None}, ("excel_required", TEACHERS, 4, "B")),
        (TEACHERS, {"B4": "   "}, ("excel_required", TEACHERS, 4, "B")),
        (ROOMS, {"C3": "trente"}, ("excel_invalid_number", ROOMS, 3, "C")),
        (GRID, {"B4": "midi"}, ("excel_invalid_time", GRID, 4, "B")),
        (GRID, {"C5": "peut-être"}, ("excel_invalid_bool", GRID, 5, "C")),
        (GRID, {"E8": "Lundy"}, ("excel_invalid_day", GRID, 8, "E")),
        (SLOTS, {"C4": "Jeudo"}, ("excel_invalid_day", SLOTS, 4, "C")),
        (SLOTS, {"D5": "09:00"}, ("excel_unknown_period", SLOTS, 5, "D")),
        (SLOTS, {"D5": 0}, ("excel_unknown_period", SLOTS, 5, "D")),
        (SLOTS, {"A3": "Classe"}, ("excel_unknown_resource_type", SLOTS, 3, "A")),
        (SLOTS, {"B3": "T9"}, ("excel_unknown_resource", SLOTS, 3, "B")),
        (SLOTS, {"E3": "Peut-être"}, ("excel_invalid_nature", SLOTS, 3, "E")),
        (
            SLOTS,
            {"A3": "Établissement"},
            ("excel_establishment_without_id", SLOTS, 3, "B"),
        ),
        (
            SLOTS,
            {"A3": "Etablissement", "B3": None, "E3": "À éviter"},
            ("excel_avoid_only_teacher", SLOTS, 3, "E"),
        ),
        (
            SLOTS,
            {"A3": "Salle", "B3": "R1", "E3": "À éviter"},
            ("excel_avoid_only_teacher", SLOTS, 3, "E"),
        ),
        (LESSONS, {"G5": "2 fois"}, ("excel_invalid_rhythm", LESSONS, 5, "G")),
        (LESSONS, {"G5": None}, ("excel_rhythm_required", LESSONS, 5, "G")),
        (LESSONS, {"H5": 42}, ("excel_rhythm_and_volume", LESSONS, 5, "H")),
        (LESSONS, {"G5": None, "H5": "beaucoup"}, ("excel_invalid_hours", LESSONS, 5, "H")),
        (RHYTHMS, {"B3": "Q+1"}, ("excel_invalid_rhythm", RHYTHMS, 3, "B")),
        (RHYTHMS, {"C3": "peut-être"}, ("excel_invalid_bool", RHYTHMS, 3, "C")),
        (WEIGHTS, {"A3": "Trous des salles"}, ("excel_unknown_criterion", WEIGHTS, 3, "A")),
        (WEIGHTS, {"B4": "beaucoup"}, ("excel_invalid_number", WEIGHTS, 4, "B")),
    ],
)
def test_reader_errors(
    mini: bytes, sheet: str, cells: dict[str, Any], expected: tuple[str, str, int, str]
) -> None:
    error = only_error(edit(mini, sheet, cells))

    assert (error.code, error.sheet, error.row, error.column) == expected
    spec = next(spec for spec in layout.SHEETS if spec.name == sheet)
    assert error.header == headers(spec)[ord(expected[3]) - ord("A")]


@pytest.mark.parametrize(
    ("sheet", "cells", "expected"),
    [
        (ROOMS, {"C3": 0}, ("greater_than", ROOMS, 3, "C")),
        (GROUPS, {"D4": -5}, ("greater_than", GROUPS, 4, "D")),
        (ROOMS, {"A3": "R 1"}, ("string_pattern_mismatch", ROOMS, 3, "A")),
        (LESSONS, {"G5": 0}, ("greater_than", LESSONS, 5, "G")),
        (LESSONS, {"G5": None, "H5": 10.3}, ("multiple_of", LESSONS, 5, "H")),
        (RHYTHMS, {"B3": 0}, ("rhythm_no_session", RHYTHMS, 3, "B")),
        (WEIGHTS, {"B2": -1}, ("greater_than_equal", WEIGHTS, 2, "B")),
        (GRID, {"B3": "08:00"}, ("value_error", GRID, 3, "B")),  # ends before it starts
        (GRID, {"C3": "Non"}, ("value_error", GRID, 3, "C")),  # first period after a pause
        (GRID, {"B3": "10:30"}, ("value_error", GRID, 4, "A")),  # starts before 3 ends
        (GRID, {"E7": "Lundi"}, ("value_error", GRID, 7, "E")),  # day twice
        (  # closed slot after the last period
            SLOTS,
            {"A3": "Établissement", "B3": None, "D3": 9},
            ("value_error", SLOTS, 3, "D"),
        ),
    ],
)
def test_model_errors_are_located(
    mini: bytes, sheet: str, cells: dict[str, Any], expected: tuple[str, str, int, str]
) -> None:
    error = only_error(edit(mini, sheet, cells))

    assert (error.code, error.sheet, error.row, error.column) == expected


@pytest.mark.parametrize(
    ("sheet", "cells", "expected"),
    [
        (ROOMS, {"A4": "R1"}, [("duplicate_id", ROOMS, 4, "A")]),
        (LESSONS, {"F6": "T9"}, [("unknown_teacher", LESSONS, 6, "F")]),
        (LESSONS, {"C3": "G7"}, [("unknown_group", LESSONS, 3, "C")]),
        (LESSONS, {"E4": "SPORT"}, [("unknown_subject", LESSONS, 4, "E")]),
        (LESSONS, {"I3": 3}, [("duration_exceeds_block", LESSONS, 3, "I")]),
        (LESSONS, {"G3": None, "H3": 25}, [("volume_no_rhythm", LESSONS, 3, "H")]),
        (LESSONS, {"C3": None, "D3": "G1-A"}, [("unknown_subgroup", LESSONS, 3, "D")]),
        (GROUPS, {"C3": "L9"}, [("unknown_section", GROUPS, 3, "C")]),
        (GROUPS, {"D3": None}, [("group_size_missing", GROUPS, 3, "D")]),
        (
            ROOMS,
            {"C4": 10},
            [("no_compatible_room", LESSONS, 5, "E"), ("no_compatible_room", LESSONS, 8, "E")],
        ),
        (SLOTS, {"C5": "Samedi"}, [("slot_outside_grid", SLOTS, 5, "C")]),
        (SLOTS, {"D7": 9}, [("slot_outside_grid", SLOTS, 7, "D")]),
        (
            SLOTS,
            {"C12": "Lundi", "D12": "08:30"},
            [
                ("avoid_unavailable_overlap", SLOTS, 7, "E"),
                ("avoid_unavailable_overlap", SLOTS, 12, "E"),
            ],
        ),
    ],
)
def test_consistency_errors_are_located(
    mini: bytes, sheet: str, cells: dict[str, Any], expected: list[tuple[str, str, int, str]]
) -> None:
    result = preview(edit(mini, sheet, cells))

    assert located(result.errors) == expected
    assert all(e.entity and e.id for e in result.errors)


def test_overlap_only_with_avoid_on_the_same_slot(mini: bytes) -> None:
    # Row 12 (T3 avoids THU 2) becomes "unavailable" too: one teacher, same slot, twice.
    result = preview(append(mini, SLOTS, [("Enseignant", "T3", "Jeudi", "13:00", "À éviter")]))
    assert result.valid  # the same slot avoided twice is one slot


def test_missing_sheet_and_column(mini: bytes) -> None:
    result = preview(remove_sheet(mini, ROOMS))
    assert located(result.errors) == [("excel_missing_sheet", ROOMS, None, None)]

    error = only_error(edit(mini, ROOMS, {"C1": "Places"}))
    assert (error.code, error.row, error.column, error.header) == (
        "excel_missing_column",
        1,
        None,
        "Capacité",
    )


def test_optional_sheets_and_columns(mini: bytes) -> None:
    content = remove_sheet(remove_sheet(mini, WEIGHTS), SLOTS)
    content = edit(content, LESSONS, {"I1": None, "I5": None, "I8": None})

    instance = preview(content).instance

    assert instance is not None
    assert (
        instance.weights
        == Instance.model_validate(
            json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
        ).weights
    )
    assert all(t.unavailable == frozenset() for t in instance.teachers)
    assert {lesson.duration for lesson in instance.lessons} == {1}


def test_errors_are_all_reported_at_once(mini: bytes) -> None:
    content = edit(mini, ROOMS, {"C3": "trente"})
    content = edit(content, SLOTS, {"C4": "Jeudo", "D5": "07:00"})
    content = edit(content, TEACHERS, {"B5": None})

    assert located(preview(content).errors) == [
        ("excel_required", TEACHERS, 5, "B"),
        ("excel_invalid_number", ROOMS, 3, "C"),
        ("excel_invalid_day", SLOTS, 4, "C"),
        ("excel_unknown_period", SLOTS, 5, "D"),
    ]


def test_formulas_are_read_as_their_values(mini: bytes) -> None:
    # A formula cell as Excel saves it: the formula and its last computed value.
    archive = zipfile.ZipFile(io.BytesIO(mini))
    path = "xl/worksheets/sheet3.xml"  # Lisez-moi, Grille, Enseignants...
    xml = archive.read(path).decode()
    xml, count = re.subn(
        r'<c r="B3"[^>]*>.*?</c>',
        '<c r="B3" t="str"><f>UPPER("x")</f><v>Calculé</v></c>',
        xml,
    )
    assert count == 1
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as rebuilt:
        for item in archive.infolist():
            rebuilt.writestr(item, xml if item.filename == path else archive.read(item))

    instance = preview(out.getvalue()).instance

    assert instance is not None
    assert instance.teachers[0].name == "Calculé"


def test_a_formula_without_value_is_not_computed(mini: bytes) -> None:
    error = only_error(edit(mini, TEACHERS, {"B3": "=A3"}))  # openpyxl stores no value
    assert (error.code, error.row, error.column) == ("excel_required", 3, "B")


def test_export_writes_formula_like_text_as_text(mini: bytes) -> None:
    data = json.loads((SAMPLES_DIR / "mini.json").read_text(encoding="utf-8"))
    data["teachers"][0]["name"] = "=HYPERLINK(1)"

    content = exported(data)

    assert b"<f>" not in zipfile.ZipFile(io.BytesIO(content)).read("xl/worksheets/sheet3.xml")
    instance = preview(content).instance
    assert instance is not None
    assert instance.teachers[0].name == "=HYPERLINK(1)"


# --- refused files ----------------------------------------------------------------------


def _zip(members: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize(
    ("filename", "content", "code"),
    [
        ("donnees.xls", b"PK\x03\x04", "excel_not_xlsx"),
        ("donnees.csv", b"id;nom\n", "excel_not_xlsx"),
        (None, b"PK\x03\x04", "excel_not_xlsx"),
        ("donnees.xlsx", b"id;nom\n", "excel_not_xlsx"),
        ("donnees.xlsx", b"PK\x03\x04 broken", "excel_not_xlsx"),
        ("donnees.xlsx", _zip({"word/document.xml": b"<x/>"}), "excel_not_xlsx"),
        (
            "macros.xlsx",
            _zip({"xl/workbook.xml": b"", "xl/vbaProject.bin": b""}),
            "excel_not_xlsx",
        ),
        ("big.xlsx", b"PK\x03\x04" + b"\0" * MAX_BYTES, "excel_too_large"),
        (
            "bomb.xlsx",
            _zip({"xl/workbook.xml": b"", "xl/a.xml": b"\0" * (60 * 1024 * 1024)}),
            "excel_too_large",
        ),
        (
            "parts.xlsx",
            _zip({"xl/workbook.xml": b"", **{f"x/{i}": b"" for i in range(600)}}),
            "excel_unreadable",
        ),
    ],
)
def test_refused_files(filename: str | None, content: bytes, code: str) -> None:
    with pytest.raises(RejectedFileError) as exc:
        check_file(filename, content)
    assert exc.value.code == code


def test_damaged_workbook_is_refused() -> None:
    content = _zip({"[Content_Types].xml": b"<nope", "xl/workbook.xml": b"<nope"})
    check_file("abime.xlsx", content)
    with pytest.raises(RejectedFileError) as exc:
        read_workbook(content)
    assert exc.value.code == "excel_unreadable"


def test_too_many_rows_is_refused(mini: bytes) -> None:
    rows = [(f"X{i}", f"Enseignant {i}") for i in range(layout.MAX_DATA_ROWS)]
    content = append(mini, TEACHERS, rows)  # 3 + 2000 data rows
    with pytest.raises(RejectedFileError) as exc:
        preview(content)
    assert exc.value.code == "excel_too_many_rows"


def test_rows_at_the_limit_are_read() -> None:
    template = writer.template()
    rows = [(f"X{i}", f"Enseignant {i}") for i in range(layout.MAX_DATA_ROWS)]
    result = preview(append(template, TEACHERS, rows))
    assert result.counts.teachers == layout.MAX_DATA_ROWS


# --- other spreadsheets -----------------------------------------------------------------

LIBREOFFICE = Path(__file__).parent / "fixtures" / "filled-by-libreoffice.xlsx"


def test_template_filled_then_saved_by_libreoffice() -> None:
    """The template filled by frontend/e2e/helpers/fill-template.py, then opened and saved
    again by LibreOffice 7.4 (headless): another producer, same Instance."""
    result = preview(LIBREOFFICE.read_bytes())

    assert result.errors == []
    assert [(w.code, w.sheet, w.row, w.column) for w in result.warnings] == [
        ("excel_room_kind_normalized", ROOMS, 4, "D"),
        ("excel_group_own_section", GROUPS, 3, None),
        ("excel_reference_case", LESSONS, 3, "D"),
    ]
    instance = result.instance
    assert instance is not None
    assert [p.start for p in instance.grid.periods] == [time(8, 30), time(10, 15), time(13, 0)]
    assert [d.value for d in instance.grid.days] == ["MON", "TUE", "WED"]
    assert [t.id for t in instance.teachers] == ["T1", "T2"]
    assert len(instance.teachers[0].unavailable) == 3  # Wednesday, whole day
    assert len(instance.teachers[1].avoid) == 1
