"""QR code sheets of the public pages: the HTML (everywhere) and the job's payload."""

from datetime import UTC, datetime

from app.export.qr import QrInput, QrSheet, qr_file_name, render_qr_html

DATA = QrInput(
    establishment="Centre <Nord>",
    term="2026-2027 S1",
    sheets=[
        QrSheet(group="Groupe 1", url="https://edt.example/p/abc?g=G1"),
        QrSheet(group="مجموعة 2", url="https://edt.example/p/abc?g=G2"),
    ],
    generated_at=datetime(2026, 9, 1, 8, 0, tzinfo=UTC),
)


def test_one_sheet_per_group_with_its_code() -> None:
    html = render_qr_html(DATA)
    assert html.count('<section class="sheet">') == 2
    assert html.count("<svg") == 2
    assert "Groupe 1" in html and "مجموعة 2" in html
    assert "https://edt.example/p/abc?g=G2" in html
    assert "Centre &lt;Nord&gt;" in html  # escaped
    assert "Scannez" in html and "امسح" in html  # French and Arabic


def test_file_name() -> None:
    assert qr_file_name(DATA.generated_at) == "qr-codes-2026-09-01.pdf"
