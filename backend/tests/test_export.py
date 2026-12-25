"""Exports: pages (pure model), tile colours and the timetable workbook (no Pango needed)."""

import io
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook
from openpyxl.cell.rich_text import CellRichText

from app.export.labels import LABELS
from app.export.model import Document, ExportInput, ExportRequest, build_document, file_name
from app.export.pdf import page_layout, render_html
from app.export.tiles import INK, INK_MUTED, PAPER, TILES, TileName, complete_colours, contrast
from app.export.xlsx import FIRST_GRID_ROW, render_xlsx
from solver.models import Day, Instance
from solver.verify import reach as verify_reach
from tests.export_helpers import (
    ARABIC_SUBJECTS,
    ARABIC_TEACHER,
    alternating_input,
    export_input,
    solved,
)
from tests.generators import nested_case

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
VECTORS = json.loads(
    (Path(__file__).resolve().parents[2] / "data" / "tile-vectors.json").read_text("utf-8")
)


# --- tile colours ------------------------------------------------------------------------


def test_palette_is_the_one_of_the_web_interface() -> None:
    css = (FRONTEND / "src/app/globals.css").read_text(encoding="utf-8")
    names = re.findall(r'^\s*"(\w+)",$', (FRONTEND / "src/lib/tiles.ts").read_text("utf-8"), re.M)

    assert [t.name for t in TILES] == names  # same order: same tile for a subject
    for tile in TILES:
        assert f"--color-tile-{tile.name}: {tile.fill.lower()};" in css
        assert f"--color-tile-{tile.name}-ink: {tile.ink.lower()};" in css


def test_colour_names_follow_the_palette() -> None:
    assert [t.name for t in TILES] == [c.value for c in TileName]


@pytest.mark.parametrize("case", VECTORS["complete"], ids=lambda c: c["name"])
def test_completion_matches_the_shared_vectors(case: dict[str, Any]) -> None:
    """Same vectors as frontend/src/lib/tiles.test.ts: screen, PDF and Excel agree."""
    colours = complete_colours(case["subjects"], case["stored"])
    assert list(colours) == case["subjects"]
    assert {sid: c.value for sid, c in colours.items()} == case["colours"]


@pytest.mark.parametrize("count", range(1, 11))
def test_up_to_ten_subjects_never_share_a_colour(count: int) -> None:
    ids = [f"X{i}" for i in range(count)]
    assert len(set(complete_colours(ids, {}).values())) == count


def test_adding_a_subject_never_changes_the_others() -> None:
    stored: dict[str, TileName] = {}
    ids: list[str] = []
    for i in range(25):  # ids in no particular order, beyond ten too
        ids.append(f"{(i * 7) % 25:02d}")
        colours = complete_colours(ids, stored)
        assert {sid: colours[sid] for sid in stored} == stored
        stored = colours


def test_beyond_ten_colours_are_spread_evenly() -> None:
    counts = Counter(complete_colours([f"S{i}" for i in range(25)], {}).values())
    assert sorted(counts.values()) == [2] * 5 + [3] * 5


@pytest.mark.parametrize("tile", TILES, ids=lambda t: t.name)
def test_tiles_stay_readable_on_paper(tile: object) -> None:
    from app.export.tiles import Tile

    assert isinstance(tile, Tile)
    assert contrast(tile.ink, tile.fill) >= 4.5  # text on the tile
    assert contrast(tile.edge, PAPER) >= 3.0  # the tile's outline on the page
    assert tile.edge == tile.fill or contrast(tile.fill, PAPER) < 3.0  # darkened only if needed


def test_day_theme_text_contrast() -> None:
    assert contrast(INK, PAPER) >= 4.5
    assert contrast(INK_MUTED, PAPER) >= 4.5
    assert contrast("#FFFFFF", "#BE3A00") >= 4.5  # optimal pill
    assert contrast(INK_MUTED, "#F3E7CF") >= 4.5  # break band


# --- pages -------------------------------------------------------------------------------


def test_one_page_per_group_with_every_session_once() -> None:
    doc = build_document(export_input("group"))
    instance, assignments = solved()

    assert [p.id for p in doc.pages] == ["G1", "G2"]
    assert [p.name for p in doc.pages] == [g.name for g in instance.groups]
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    for page in doc.pages:
        expected = [a for a in assignments if lessons[a.lesson_id].group_id == page.id]
        tiles = [c.tile for r in page.rows for c in r.cells if c.tile is not None]
        assert len(tiles) == len(expected)
        covered = sum(1 for r in page.rows for c in r.cells if c.kind == "covered")
        assert covered == sum(lessons[a.lesson_id].duration - 1 for a in expected)


def test_grid_rows_follow_the_blocks() -> None:
    page = build_document(export_input()).pages[0]

    assert [(r.kind, r.start, r.end) for r in page.rows] == [
        ("period", "08:30", "10:00"),
        ("period", "10:15", "11:45"),
        ("break", "", ""),
        ("period", "13:00", "14:30"),
        ("period", "14:45", "16:15"),
    ]
    assert all(len(r.cells) == 5 for r in page.rows if r.kind == "period")


def test_double_session_spans_its_periods() -> None:
    page = build_document(export_input("group", ids=["G1"])).pages[0]
    info = next(c.tile for r in page.rows for c in r.cells if c.tile and c.tile.span == 2)

    assert info.subject == "Informatique"
    assert info.right.startswith("Labo")  # the room
    row = next(i for i, r in enumerate(page.rows) for c in r.cells if c.tile is info)
    day = next(d for d, c in enumerate(page.rows[row].cells) if c.tile is info)
    assert page.rows[row + 1].cells[day].kind == "covered"
    assert (info.start, info.end) == (page.rows[row].start, page.rows[row + 1].end)


@pytest.mark.parametrize(
    ("view", "left", "right"),
    [("group", "teacher", "room"), ("teacher", "group", "room"), ("room", "teacher", "group")],
)
def test_tile_shows_what_the_view_does_not(view: str, left: str, right: str) -> None:
    instance, _ = solved()
    names = {
        "teacher": {t.name for t in instance.teachers},
        "group": {g.name for g in instance.groups},
        "room": {r.name for r in instance.rooms},
    }
    doc = build_document(export_input(view))  # type: ignore[arg-type]
    tiles = [c.tile for p in doc.pages for r in p.rows for c in r.cells if c.tile]

    assert tiles
    assert all(t.left in names[left] and t.right in names[right] for t in tiles)


def test_legend_lists_the_subjects_of_the_page_in_order() -> None:
    doc = build_document(export_input("teacher"))

    by_teacher = {p.id: [item.subject for item in p.legend] for p in doc.pages}
    assert by_teacher == {"T1": ["Mathématiques"], "T2": ["Français"], "T3": ["Informatique"]}
    colours = {item.subject: item.tile.name for p in doc.pages for item in p.legend}
    # No stored colour: the first free ones, in the order of mini.json, the same on every page.
    assert colours == {"Mathématiques": "cobalt", "Français": "terracotta", "Informatique": "sky"}


def test_stored_colours_are_printed() -> None:
    stored = {"FR": TileName.ROSE, "INFO": TileName.ROSE}  # chosen by hand, shared on purpose
    doc = build_document(export_input("teacher", colours=stored))

    colours = {item.subject: item.tile.name for p in doc.pages for item in p.legend}
    # MATH has none (not possible through the API): the first colour no subject holds.
    assert colours == {"Mathématiques": "cobalt", "Français": "rose", "Informatique": "rose"}


def test_selected_ids_keep_their_order_once() -> None:
    doc = build_document(export_input("room", ids=["LAB", "R1", "LAB"]))
    assert [p.id for p in doc.pages] == ["LAB", "R1"]


def test_unknown_id_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown group ids: G9"):
        build_document(export_input("group", ids=["G9"]))


def test_labels_and_date_in_both_languages() -> None:
    fr = build_document(export_input(locale="fr"))
    ar = build_document(export_input(locale="ar"))

    assert fr.generated == "Généré le ⁦12/12/2026 14:30⁩"  # Tunis time (UTC+1)
    assert ar.generated == "أُعدّ في ⁦12/12/2026 14:30⁩"
    assert fr.days == ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi")
    assert ar.days[0] == "الإثنين" and ar.labels.direction == "rtl"
    assert set(LABELS["fr"].days) == set(LABELS["ar"].days) == set(Day)


@pytest.mark.parametrize(
    ("request_", "expected"),
    [
        (ExportRequest(format="pdf", view="group", ids=["G1"]), "edt-groupe-G1.pdf"),
        (ExportRequest(format="xlsx", view="teacher"), "edt-enseignants.xlsx"),
        (
            ExportRequest(format="pdf", view="room", ids=["R1", "LAB"], locale="ar"),
            "edt-salles-ar.pdf",
        ),
    ],
)
def test_file_name(request_: ExportRequest, expected: str) -> None:
    assert file_name(request_) == expected


def test_rows_fit_an_a4_page_even_with_many_periods() -> None:
    doc = build_document(export_input("group", sample="m.json"))
    page = doc.pages[0]
    layout = page_layout(page)

    breaks = sum(1 for r in page.rows if r.kind == "break")
    grid = 6 + breaks * 4.5 + page.periods * layout.row_mm + (len(page.rows) + 2) * 1.2
    assert grid <= 210 - 22 - 17 - 3  # page height - margins - header - its margin
    assert layout.row_mm >= 10


# --- HTML (escaped) ----------------------------------------------------------------------


def test_html_escapes_names_and_sets_the_direction() -> None:
    data = export_input(locale="ar")
    data = data.model_copy(update={"establishment": "<script>alert(1)</script> & Co"})
    html = render_html(build_document(data))

    assert '<html lang="ar" dir="rtl">' in html
    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; Co" in html


# --- workbook ----------------------------------------------------------------------------


def test_workbook_has_one_printable_sheet_per_entity() -> None:
    content = render_xlsx(build_document(export_input("group", fmt="xlsx")))
    wb = load_workbook(io.BytesIO(content), rich_text=True)

    assert wb.sheetnames == ["Groupe 1", "Groupe 2"]
    ws = wb["Groupe 1"]
    assert ws["A2"].value == "Groupe 1"
    assert ws["A3"].value == "Généré le ⁦12/12/2026 14:30⁩ · Score 40 (Optimal)"
    days = [ws.cell(FIRST_GRID_ROW, c).value for c in range(2, 7)]
    assert days == ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi"]
    assert ws.cell(FIRST_GRID_ROW + 3, 1).value == "Pause"  # merged band after two periods
    assert ws.page_setup.orientation == "landscape"
    assert str(ws.page_setup.paperSize) == ws.PAPERSIZE_A4
    assert ws.page_setup.fitToWidth == 1 and ws.page_setup.fitToHeight == 1
    assert ws.sheet_properties.pageSetUpPr is not None
    assert ws.sheet_properties.pageSetUpPr.fitToPage
    assert ws.print_area is not None
    assert ws.sheet_view.rightToLeft is not True


def test_workbook_tiles_carry_the_subject_colour() -> None:
    stored = {"MATH": TileName.OLIVE, "FR": TileName.SAND, "INFO": TileName.SLATE}
    content = render_xlsx(
        build_document(export_input("group", fmt="xlsx", ids=["G1"], colours=stored))
    )
    ws = load_workbook(io.BytesIO(content), rich_text=True).active
    assert ws is not None
    instance, _ = solved()

    tiles = [
        cell
        for row in ws.iter_rows(min_row=FIRST_GRID_ROW + 1)
        for cell in row
        if isinstance(cell.value, CellRichText)
    ]
    subjects = Counter(str(t.value).split("\n")[0] for t in tiles)
    assert subjects == {"Mathématiques": 2, "Français": 2, "Informatique": 1}
    names = {s.name: s.id for s in instance.subjects}
    fills = {t.name: t.fill.lstrip("#") for t in TILES}
    for cell in tiles:
        colour = stored[names[str(cell.value).split("\n")[0]]]
        assert cell.fill.fgColor.rgb.endswith(fills[colour])
    merged = [str(m) for m in ws.merged_cells.ranges]
    assert len(merged) == 2  # the break band and the double session


def test_arabic_workbook_is_right_to_left() -> None:
    data = export_input("teacher", locale="ar", fmt="xlsx", arabic=True)
    wb = load_workbook(io.BytesIO(render_xlsx(build_document(data))), rich_text=True)

    assert wb.sheetnames[0] == ARABIC_TEACHER[1]
    ws = wb[ARABIC_TEACHER[1]]
    assert ws.sheet_view.rightToLeft is True
    assert ws.cell(FIRST_GRID_ROW, 2).value == "الإثنين"
    texts = {str(c.value) for row in ws.iter_rows() for c in row if c.value is not None}
    assert any(t.startswith(ARABIC_SUBJECTS["MATH"]) for t in texts)
    assert "استراحة" in texts


def test_sheet_titles_are_valid_and_unique() -> None:
    from app.export.model import Page
    from app.export.xlsx import _sheet_title

    used: set[str] = set()
    pages = [
        Page("group", f"G{i}", name, (), ())
        for i, name in enumerate(["1re année A/B", "1RE ANNÉE A/B", "x" * 40, "[ ]"])
    ]
    titles = [_sheet_title(p, used) for p in pages]

    assert titles == ["1re année A B", "1RE ANNÉE A B (2)", "x" * 31, "G3"]


def _nested_document() -> tuple[Instance, Document]:
    planted = nested_case(3)  # split groups; its planted solution is valid: no solve needed
    instance = planted.instance
    doc = build_document(
        ExportInput(
            request=ExportRequest(format="pdf", view="group", locale="fr"),
            establishment="Centre",
            instance=instance,
            assignments=list(planted.solution),
            generated_at=datetime(2026, 12, 23, 12, tzinfo=UTC),
        )
    )
    return instance, doc


def test_split_group_pages_put_subgroups_side_by_side() -> None:
    instance, doc = _nested_document()
    reach = verify_reach(instance)

    for page in doc.pages:
        subs = [u.id for u in instance.subgroups if u.group_id == page.id]
        assert page.lanes == (len(subs) if len(subs) > 1 else 1)
        atoms = {("subgroup", s) for s in subs} or {("group", page.id)}
        # Every session reaching the group (its section's, its own, its subgroups') once.
        expected = sum(
            ls.sessions_per_week for ls in instance.lessons if atoms & set(reach[ls.id].atoms)
        )
        tiles = [c.tile for r in page.rows for c in r.cells if c.tile is not None]
        assert len(tiles) == expected, page.id
        assert all(
            len(r.cells) == len(instance.grid.days) * page.lanes
            for r in page.rows
            if r.kind == "period"
        )
        assert {t.width for t in tiles} <= {1, page.lanes}
    assert any(p.lanes > 1 for p in doc.pages)


def test_split_group_renders_in_both_formats() -> None:
    _, doc = _nested_document()
    page = next(p for p in doc.pages if p.lanes > 1)

    html = render_html(doc)
    assert f'colspan="{page.lanes}"' in html
    assert '<span class="kind">TP</span>' in html
    wb = load_workbook(io.BytesIO(render_xlsx(doc)))
    assert any(len(ws.merged_cells.ranges) for ws in wb.worksheets)


# --- sessions every other week (step A2) -------------------------------------------------


def test_alternating_sessions_share_their_cell_week_a_on_top() -> None:
    page = build_document(alternating_input()).pages[0]
    wed = 2  # MON TUE WED

    cell = page.rows[0].cells[wed]
    assert cell.kind == "split" and cell.split is not None
    week_a, week_b = cell.split
    assert week_a is not None and week_b is not None
    assert (week_a.subject, week_a.week_label, week_a.span) == ("Informatique", "Q · sem. A", 2)
    assert (week_b.subject, week_b.week_label, week_b.span) == ("Mathématiques", "Q · sem. B", 1)
    assert (cell.span, cell.width) == (2, 1)
    assert page.rows[1].cells[wed].kind == "covered"
    monday = page.rows[0].cells[0]
    assert monday.kind == "tile" and monday.tile is not None and monday.tile.week_label == ""


def test_a_two_week_score_is_shown_per_week() -> None:
    assert build_document(alternating_input()).score == "76,5 par semaine"
    assert build_document(alternating_input("ar")).score == "76,5 في الأسبوع"
    assert build_document(export_input()).score == "40"  # one week: as before


def test_alternating_sessions_in_both_formats() -> None:
    doc = build_document(alternating_input())

    html = render_html(doc)
    assert '<span class="week">Q · sem. A</span>' in html
    assert '<span class="week">Q · sem. B</span>' in html
    assert 'class="split"' in html
    assert "76,5 par semaine" in html
    ws = load_workbook(io.BytesIO(render_xlsx(doc))).worksheets[0]
    text = str(ws.cell(FIRST_GRID_ROW + 1, 4).value)  # Wednesday, first period
    assert "Informatique" in text and "Mathématiques" in text
    assert text.index("Q · sem. A") < text.index("Q · sem. B")
    assert "76,5 par semaine" in str(ws.cell(3, 1).value)


def test_font_stacks_are_printed_as_css() -> None:
    """Autoescaping must not turn the font names' quotes into &#34; (CSS would drop them)."""
    from app.export.pdf import render_html

    html = render_html(build_document(export_input()))
    assert 'font-family: "Inter", "Cairo";' in html
    assert "&#34;" not in html
