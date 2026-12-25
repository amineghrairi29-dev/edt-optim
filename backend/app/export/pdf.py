"""PDF of a timetable: HTML + CSS (Jinja2, autoescaped) printed by WeasyPrint.

WeasyPrint needs Pango, a system library: it runs in the ``exporter`` container (Linux),
also in development on Windows. It is imported only when a PDF is printed, so the API and
the HTML (``render_html``) work without it.
"""

import logging
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.export.model import Document, Page
from app.export.tiles import ACCENT, BAND, INK, INK_MUTED, LINE, PAPER

EXPORT_DIR = Path(__file__).resolve().parent
PDF_MEDIA_TYPE = "application/pdf"

# Day theme (docs/design.md). White text only on #C2410C.
COLORS = {
    "paper": PAPER,
    "ink": INK,
    "muted": INK_MUTED,
    "line": LINE,
    "band": BAND,
    "accent": ACCENT,
    "logo": ("#2F6AFF", "#F2B705", "#F06A3B", "#14B8A6"),  # cobalt, saffron, terracotta, turquoise
}


@dataclass(frozen=True)
class Layout:
    """Fixed sizes of an A4 landscape page, in millimetres."""

    margin_top: float = 10
    margin_side: float = 10
    margin_bottom: float = 12
    header_mm: float = 17
    gap_mm: float = 1.2  # between tiles
    time_col_mm: float = 15
    day_row_mm: float = 6
    band_mm: float = 4.5
    page_h: float = 210

    @property
    def content_h(self) -> float:
        return self.page_h - self.margin_top - self.margin_bottom


@dataclass(frozen=True)
class PageLayout:
    row_mm: float
    gap_mm: float
    subject_pt: float
    details_pt: float

    def tile_mm(self, span: int) -> float:
        return round(span * self.row_mm + (span - 1) * self.gap_mm, 2)


LAYOUT = Layout()


def page_layout(page: Page, layout: Layout = LAYOUT) -> PageLayout:
    """Row height so that the grid, the header and the legend fit on one page."""
    breaks = sum(1 for r in page.rows if r.kind == "break")
    rows = len(page.rows) + 1  # + the day row
    legend = _legend_mm(page)
    grid_h = layout.content_h - layout.header_mm - 3 - legend - 2  # header margin, slack
    free = grid_h - layout.day_row_mm - breaks * layout.band_mm - (rows + 1) * layout.gap_mm
    row = max(free / max(page.periods, 1), 6.0)
    if row >= 15:
        sizes = (9.5, 7.5)
    elif row >= 11:
        sizes = (8.5, 7.0)
    else:
        sizes = (7.5, 6.0)
    return PageLayout(math.floor(row * 10) / 10, layout.gap_mm, *sizes)


def _legend_mm(page: Page) -> float:
    if not page.legend:
        return 0
    width = 277 - 20  # usable width minus the label
    used = sum(len(item.subject) * 1.6 + 9 for item in page.legend)
    return 3 + math.ceil(used / width) * 5


@lru_cache
def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(EXPORT_DIR / "templates"),
        autoescape=select_autoescape(["html", "j2"], default=True),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_html(doc: Document) -> str:
    template = _environment().get_template("timetable.html.j2")
    return template.render(
        doc=doc,
        layout=LAYOUT,
        layouts=[page_layout(p) for p in doc.pages],
        colors=COLORS,
        brand=doc.branding,
    )


def render_pdf(doc: Document) -> bytes:
    from weasyprint import HTML  # Pango: only in the exporter (see the module docstring)

    # fontTools logs every step of font subsetting at INFO: keep the worker log readable.
    logging.getLogger("fontTools").setLevel(logging.WARNING)

    # base_url must end with "/": fonts/... resolves inside the export package.
    pdf: bytes = HTML(string=render_html(doc), base_url=EXPORT_DIR.as_uri() + "/").write_pdf()
    return pdf
