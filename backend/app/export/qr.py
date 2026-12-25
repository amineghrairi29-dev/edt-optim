"""Printable QR codes of the public pages: one A4 page per group, French and Arabic.

Printed by the export worker (WeasyPrint), like the timetables. The QR codes are SVG
(segno), drawn inline: sharp at any size.
"""

import io
from datetime import datetime

import segno
from markupsafe import Markup
from pydantic import AwareDatetime, BaseModel, Field

from app.branding.models import PrintBranding
from app.export.pdf import COLORS, EXPORT_DIR, _environment


class QrSheet(BaseModel):
    group: str
    url: str


class QrInput(BaseModel):
    """Everything the sheets need: the task never reads the database."""

    establishment: str
    term: str
    sheets: list[QrSheet] = Field(min_length=1, max_length=500)
    generated_at: AwareDatetime
    branding: PrintBranding = Field(default_factory=PrintBranding)


def _svg(url: str) -> Markup:
    out = io.BytesIO()
    segno.make(url, error="m").save(
        out, kind="svg", scale=10, border=0, xmldecl=False, svgclass="qr", lineclass=None
    )
    # segno's own SVG (paths only: the URL is not in it as text), safe to inline.
    return Markup(out.getvalue().decode())


def render_qr_html(data: QrInput) -> str:
    template = _environment().get_template("qr_codes.html.j2")
    return template.render(
        data=data,
        codes=[_svg(s.url) for s in data.sheets],
        colors=COLORS,
        brand=data.branding,
        date=data.generated_at.strftime("%d/%m/%Y"),
    )


def render_qr_pdf(data: QrInput) -> bytes:
    from weasyprint import HTML  # Pango: only in the exporter

    pdf: bytes = HTML(string=render_qr_html(data), base_url=EXPORT_DIR.as_uri() + "/").write_pdf()
    return pdf


def qr_file_name(generated_at: datetime) -> str:
    return f"qr-codes-{generated_at:%Y-%m-%d}.pdf"
