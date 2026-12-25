"""Every font of the charter catalogue, printed by WeasyPrint, extracts as the original text.

The entry test of the catalogue (docs/decisions.md): an Arabic font whose shaped glyphs do not
map back to their letters (Noto Kufi Arabic, phase B) would print fine and extract as noise.
Needs Pango: the exporter image or CI (docker compose --profile test run --rm backend-test).
"""

import io
import os
from collections.abc import Iterator
from typing import Any

import pytest
from markupsafe import escape
from pypdf import PdfReader

from app.branding.fonts import CATALOGUE, FontKey, FontPair, faces
from app.export.labels import LABELS
from app.export.pdf import EXPORT_DIR
from tests.export_helpers import ARABIC_SUBJECTS

pytestmark = pytest.mark.pdf

ARABIC = LABELS["ar"]
WORDS = [ARABIC.title, *ARABIC.days.values(), ARABIC.break_, *ARABIC_SUBJECTS.values()]
LATIN = ["Emploi du temps", "Mathématiques", "Salle 12", "08:30"]


@pytest.fixture(scope="module", autouse=True)
def weasyprint() -> Iterator[None]:
    try:
        import weasyprint  # noqa: F401
    except OSError as exc:  # Pango missing
        if os.environ.get("REQUIRE_PDF"):
            raise
        pytest.skip(f"WeasyPrint cannot load Pango here ({exc.__class__.__name__})")
    yield


def _html(pair: FontPair, weight: int) -> str:
    declared = "\n".join(
        f'@font-face {{ font-family: "{f.family}"; src: url("fonts/{f.file}");'
        + (f" font-weight: {f.weight};" if f.weight else "")
        + " }"
        for f in faces(pair.key)
    )
    arabic = "".join(f"<p>{escape(w)}</p>" for w in WORDS)
    latin = "".join(f"<p>{escape(w)}</p>" for w in LATIN)
    return (
        f"<html><head><style>{declared}\n"
        f"body {{ font-family: {pair.stack}; font-weight: {weight}; }}</style></head>"
        f'<body><div dir="rtl" lang="ar">{arabic}</div><div lang="fr">{latin}</div></body></html>'
    )


def _fonts(reader: PdfReader) -> set[str]:
    names: set[str] = set()
    for page in reader.pages:
        resources: Any = page["/Resources"]
        for font in resources.get("/Font", {}).values():
            names.add(str(font.get_object()["/BaseFont"]).split("+")[-1])
    return names


@pytest.mark.parametrize("weight", [400, 700])
@pytest.mark.parametrize("key", list(FontKey))
def test_font_pair_extracts_as_the_original_text(key: FontKey, weight: int) -> None:
    from weasyprint import HTML

    pair = CATALOGUE[key]
    pdf = HTML(string=_html(pair, weight), base_url=EXPORT_DIR.as_uri() + "/").write_pdf()
    reader = PdfReader(io.BytesIO(pdf))
    text = " ".join(page.extract_text() for page in reader.pages)

    for word in [*WORDS, *LATIN]:
        assert word in text, (key, weight, word)
    used = " ".join(_fonts(reader)).replace("-", "")
    assert pair.latin.replace(" ", "") in used and pair.arabic.replace(" ", "") in used, used
