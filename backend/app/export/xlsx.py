"""Workbook of a timetable: one sheet per group, teacher or room, the same grid as the PDF
(subject colours, break bands), ready to print (A4 landscape, one page per sheet)."""

import re
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Color, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from app.export.model import Document, Page, TileCell
from app.export.tiles import BAND, INK, INK_MUTED, LINE

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

FIRST_GRID_ROW = 5  # day names; periods start on the next row
_PERIOD_HEIGHT = 54  # points: three lines of text
_BREAK_HEIGHT = 16
_TIME_WIDTH = 9
_DAY_WIDTH = 24
_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")


def _hex(color: str) -> str:
    return color.lstrip("#").upper()


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=_hex(color))


_DASHED = Side(style="dashed", color=_hex(LINE))
_FREE_BORDER = Border(left=_DASHED, right=_DASHED, top=_DASHED, bottom=_DASHED)
_MUTED = Font(color=_hex(INK_MUTED), size=9)


def render_xlsx(doc: Document) -> bytes:
    wb = Workbook()
    default = wb.active
    assert default is not None
    wb.remove(default)
    titles: set[str] = set()
    for page in doc.pages:
        ws = wb.create_sheet(_sheet_title(page, titles))
        _sheet(ws, doc, page)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _sheet_title(page: Page, used: set[str]) -> str:
    """Sheet names: at most 31 characters, none of []:*?/\\, unique (case ignored)."""
    base = _FORBIDDEN.sub(" ", page.name).strip().strip("'")[:31] or page.id
    title, n = base, 2
    while title.casefold() in used:
        suffix = f" ({n})"
        title, n = base[: 31 - len(suffix)] + suffix, n + 1
    used.add(title.casefold())
    return title


def _tile_cell(
    ws: Worksheet,
    row: int,
    c: int,
    span: int,
    width: int,
    rtl: bool,
    tiles: list[TileCell],
    style: TileCell | None,
) -> None:
    """Tiles in one merged cell, filled with ``style``'s colours (white when None)."""
    end_c = c + width - 1
    if span > 1 or width > 1:
        ws.merge_cells(start_row=row, start_column=c, end_row=row + span - 1, end_column=end_c)
    target = ws.cell(row, c)
    blocks: list[TextBlock] = []
    for i, t in enumerate(tiles):
        # On white, each week's text takes its subject's edge colour (readable, still told
        # apart); in a filled cell, the ink of that fill.
        ink_color = Color(rgb=_hex(t.tile.ink if style is not None else t.tile.edge))
        week = f"{t.week_label} · " if t.week_label else ""
        times = f" ({t.start}-{t.end})" if t.week_label else ""
        blocks += [
            TextBlock(InlineFont(b=True, color=ink_color, sz=10), ("\n" if i else "") + t.subject),
            TextBlock(InlineFont(color=ink_color, sz=9), f"\n{week}{t.kind}{times} · {t.left}\n"),
            TextBlock(InlineFont(b=True, color=ink_color, sz=9), t.right),
        ]
    target.value = CellRichText(*blocks)
    if style is not None:
        target.fill = _fill(style.tile.fill)
    target.font = Font(color=_hex(style.tile.ink if style else INK), size=9)
    target.alignment = Alignment(
        horizontal="right" if rtl else "left", vertical="top", wrap_text=True
    )
    edge = Side(style="thin", color=_hex((style or tiles[0]).tile.edge))
    for r in range(row, row + span):
        for k in range(c, end_c + 1):
            ws.cell(r, k).border = Border(
                left=edge if k == c else None,
                right=edge if k == end_c else None,
                top=edge if r == row else None,
                bottom=edge if r == row + span - 1 else None,
            )


def _sheet(ws: Worksheet, doc: Document, page: Page) -> None:
    labels = doc.labels
    rtl = labels.direction == "rtl"
    ws.sheet_view.rightToLeft = rtl
    ws.sheet_view.showGridLines = False
    lanes = page.lanes
    last_col = 1 + len(doc.days) * lanes
    align = Alignment(horizontal="right" if rtl else "left", vertical="center")

    ws.cell(1, 1, f"{doc.establishment} · {labels.title} · {doc.subtitle}").font = _MUTED
    title = ws.cell(2, 1, page.name)
    title.font = Font(bold=True, size=16, color=_hex(INK))
    meta = doc.generated
    if doc.score is not None:
        meta += f" · {labels.score} {doc.score}"
        if doc.optimal:
            meta += f" ({labels.optimal})"
    ws.cell(3, 1, meta).font = _MUTED
    for r in (1, 2, 3):
        ws.cell(r, 1).alignment = align

    ws.column_dimensions["A"].width = _TIME_WIDTH
    for d, day in enumerate(doc.days):
        c = 2 + d * lanes
        for lane in range(lanes):  # subgroups side by side share the day's width
            ws.column_dimensions[get_column_letter(c + lane)].width = max(
                _DAY_WIDTH / lanes, _DAY_WIDTH * 0.6
            )
        if lanes > 1:
            ws.merge_cells(
                start_row=FIRST_GRID_ROW,
                start_column=c,
                end_row=FIRST_GRID_ROW,
                end_column=c + lanes - 1,
            )
        cell = ws.cell(FIRST_GRID_ROW, c, day)
        cell.font = Font(bold=True, size=9, color=_hex(INK_MUTED))
        cell.alignment = Alignment(horizontal="center", vertical="bottom")

    row = FIRST_GRID_ROW + 1
    for grid_row in page.rows:
        if grid_row.kind == "break":
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
            band = ws.cell(row, 1, labels.break_)
            band.fill = _fill(BAND)
            band.font = Font(bold=True, size=8, color=_hex(INK_MUTED))
            band.alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[row].height = _BREAK_HEIGHT
            row += 1
            continue
        ws.row_dimensions[row].height = _PERIOD_HEIGHT
        time = ws.cell(row, 1, f"{grid_row.start}\n{grid_row.end}")
        time.font = _MUTED
        time.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for c, slot in enumerate(grid_row.cells, start=2):
            if slot.kind == "free":
                ws.cell(row, c).border = _FREE_BORDER
            elif slot.kind == "tile" and slot.tile is not None:
                t = slot.tile
                _tile_cell(ws, row, c, t.span, t.width, rtl, [t], t)
            elif slot.kind == "split" and slot.split is not None:
                # One cell holds both weeks, A first: a cell has one fill, the subject's when
                # a single week is used, white when both are.
                shown = [t for t in slot.split if t is not None]
                style = shown[0] if len(shown) == 1 else None
                _tile_cell(ws, row, c, slot.span, slot.width, rtl, shown, style)
        row += 1

    last_row = row - 1
    if page.legend:
        row += 1
        head = ws.cell(row, 1, labels.subjects)
        head.font = Font(bold=True, size=8, color=_hex(INK_MUTED))
        head.alignment = Alignment(vertical="center")
        for i, item in enumerate(page.legend):
            per_row = len(doc.days) * lanes
            r, c = row + i // per_row, 2 + i % per_row
            swatch = ws.cell(r, c, item.subject)
            swatch.fill = _fill(item.tile.fill)
            swatch.font = Font(size=9, color=_hex(item.tile.ink))
            swatch.alignment = Alignment(horizontal="center", vertical="center", shrink_to_fit=True)
            last_row = r

    ws.print_area = f"A1:{get_column_letter(last_col)}{last_row}"
    setup = ws.page_setup
    setup.orientation = "landscape"
    setup.paperSize = ws.PAPERSIZE_A4
    setup.fitToWidth = 1
    setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    footer = ws.oddFooter
    assert footer is not None
    footer.center.text = "EDT-Optim · &P / &N"
    footer.center.size = 8
