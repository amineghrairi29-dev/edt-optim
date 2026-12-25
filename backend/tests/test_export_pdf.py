"""Real PDFs printed by WeasyPrint (needs Pango: Linux, the exporter image or CI).

Skipped where WeasyPrint cannot load Pango (Windows), unless REQUIRE_PDF is set (CI).
Locally on Windows: docker compose --profile test run --rm backend-test
"""

import io
import os
from collections.abc import Iterator
from typing import Any

import pytest
from pypdf import PdfReader

from app.export.model import build_document
from app.export.pdf import render_pdf
from tests.export_helpers import ARABIC_SUBJECTS, alternating_input, export_input, solved

pytestmark = pytest.mark.pdf


@pytest.fixture(scope="module", autouse=True)
def weasyprint() -> Iterator[None]:
    try:
        import weasyprint  # noqa: F401
    except OSError as exc:  # Pango missing
        if os.environ.get("REQUIRE_PDF"):
            raise
        pytest.skip(f"WeasyPrint cannot load Pango here ({exc.__class__.__name__})")
    yield


def _text(reader: PdfReader) -> list[str]:
    return [page.extract_text() for page in reader.pages]


def _fonts(reader: PdfReader) -> set[str]:
    names: set[str] = set()
    for page in reader.pages:
        resources: Any = page["/Resources"]
        for font in resources.get("/Font", {}).values():
            names.add(str(font.get_object()["/BaseFont"]).split("+")[-1])
    return names


def test_french_group_pdf() -> None:
    reader = PdfReader(io.BytesIO(render_pdf(build_document(export_input("group")))))
    instance, _ = solved()

    assert len(reader.pages) == len(instance.groups)
    box = reader.pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (842, 595)  # A4 landscape
    first, second = _text(reader)
    for word in ("Institut Ennour", "Emploi du temps", "Groupe 1"):
        assert word in first
    for word in ("LUNDI", "VENDREDI", "PAUSE"):  # labels in capitals (CSS)
        assert word in first
    for word in ("Mathématiques", "Français", "Informatique", "Score", "40", "Optimal"):
        assert word in first
    assert "12/12/2026 14:30" in first
    assert "Page 1 sur 2" in first and "Page 2 sur 2" in second
    assert "Groupe 2" in second
    assert {"Inter", "Reem-Kufi"} <= {f.split("-Bold")[0] for f in _fonts(reader)}


def test_arabic_teacher_pdf_has_correct_text() -> None:
    """Shaped Arabic must extract as the original letters (the reason for Kufam and Cairo)."""
    data = export_input("teacher", locale="ar", arabic=True)
    reader = PdfReader(io.BytesIO(render_pdf(build_document(data))))

    assert len(reader.pages) == 3
    text = " ".join(_text(reader))
    words = [
        "جدول الأوقات",
        "الأستاذ",
        "الإثنين",
        "الجمعة",
        "استراحة",
        "النتيجة",
        "أمثل",
        "المواد",
        *ARABIC_SUBJECTS.values(),
        # "أ. بن صالح": the extracted text is in visual order, the dot may move.
        "بن",
        "صالح",
    ]
    for word in words:
        assert word in text, word
    fonts = {f.split("-Bold")[0] for f in _fonts(reader)}
    assert {"Cairo", "Kufam"} <= fonts


def test_bulk_pdf_has_one_page_per_room() -> None:
    data = export_input("room", sample="m.json")
    reader = PdfReader(io.BytesIO(render_pdf(build_document(data))))
    instance, _ = solved("m.json")

    assert len(reader.pages) == len(instance.rooms)
    for page, room in zip(_text(reader), instance.rooms, strict=True):
        assert room.name in page


def test_alternating_sessions_pdf() -> None:
    reader = PdfReader(io.BytesIO(render_pdf(build_document(alternating_input()))))

    (text,) = _text(reader)
    for word in ("Informatique", "Mathématiques", "Q · sem. A", "Q · sem. B", "76,5 par semaine"):
        assert word in text


def test_qr_code_sheets() -> None:
    from datetime import UTC, datetime

    from app.export.jobs import render_payload
    from app.export.qr import QrInput, QrSheet

    data = QrInput(
        establishment="Centre",
        term="S1",
        sheets=[
            QrSheet(group="Groupe 1", url="https://edt.example/p/abc?g=G1"),
            QrSheet(group="Groupe 2", url="https://edt.example/p/abc?g=G2"),
        ],
        generated_at=datetime(2026, 9, 1, tzinfo=UTC),
    )
    reader = PdfReader(io.BytesIO(render_payload({"qr": data.model_dump(mode="json")})))
    assert len(reader.pages) == 2
    text = _text(reader)
    assert "Groupe 1" in text[0] and "Groupe 2" in text[1]
    assert "Cairo" in " ".join(_fonts(reader))  # the Arabic line


def _charter() -> Any:
    import base64

    from PIL import Image

    from app.branding.fonts import FontKey
    from app.branding.models import PrintBranding
    from app.branding.palette import Colors, palette

    out = io.BytesIO()
    Image.new("RGB", (90, 30), (0, 105, 180)).save(out, format="PNG")
    logo = f"data:image/png;base64,{base64.b64encode(out.getvalue()).decode()}"
    return PrintBranding.of(
        palette(Colors("#0069B4", "#33AACF", "#F09028")),
        FontKey.POPPINS_TAJAWAL,
        FontKey.MONTSERRAT_ALEXANDRIA,
        logo,
    )


def _images(reader: PdfReader) -> int:
    count = 0
    for page in reader.pages:
        resources: Any = page["/Resources"]
        for xobject in resources.get("/XObject", {}).values():
            count += xobject.get_object()["/Subtype"] == "/Image"
    return count


def test_arabic_pdf_with_a_charter_keeps_its_text() -> None:
    """The charter's fonts print and extract like the defaults; its logo replaces the mosaic."""
    data = export_input("teacher", locale="ar", arabic=True).model_copy(
        update={"branding": _charter()}
    )
    reader = PdfReader(io.BytesIO(render_pdf(build_document(data))))
    text = " ".join(_text(reader))
    for word in ["جدول الأوقات", "الأستاذ", "الإثنين", *ARABIC_SUBJECTS.values()]:
        assert word in text, word
    fonts = " ".join(_fonts(reader))
    for family in ("Poppins", "Tajawal", "Montserrat", "Alexandria"):
        assert family in fonts, fonts
    assert "Inter" not in fonts and "Cairo" not in fonts
    assert _images(reader) == len(reader.pages)  # the logo, once per page


def test_qr_sheets_with_a_charter() -> None:
    from datetime import UTC, datetime

    from app.export.qr import QrInput, QrSheet, render_qr_pdf

    data = QrInput(
        establishment="Centre",
        term="S1",
        sheets=[QrSheet(group="Groupe 1", url="https://edt.example/p/abc?g=G1")],
        generated_at=datetime(2026, 9, 1, tzinfo=UTC),
        branding=_charter(),
    )
    reader = PdfReader(io.BytesIO(render_qr_pdf(data)))
    assert "Groupe 1" in _text(reader)[0]
    fonts = " ".join(_fonts(reader))
    assert "Poppins" in fonts and "Alexandria" in fonts  # headings; the Arabic line (text font)
    assert _images(reader) == 1
