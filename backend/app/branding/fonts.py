"""The closed catalogue of fonts: four Latin / Arabic pairs, SIL Open Font License.

Each file covers one script (app/export/fonts/README.md): Latin letters fall on the Latin
font and Arabic letters on the Arabic one, whatever the order of the stack. The same fonts
are served by the web interface (frontend/src/fonts, woff2) and printed in the PDFs (TTF).

An Arabic font enters the catalogue only after the extraction test: a PDF printed with it
must give back the original Arabic text (tests/test_font_catalogue_pdf.py).
"""

from dataclasses import dataclass
from enum import StrEnum


class FontKey(StrEnum):
    INTER_CAIRO = "inter-cairo"
    REEM_KUFI_KUFAM = "reem-kufi-kufam"
    POPPINS_TAJAWAL = "poppins-tajawal"
    MONTSERRAT_ALEXANDRIA = "montserrat-alexandria"


@dataclass(frozen=True)
class Face:
    """One file of a family: a static weight, or ``None`` for a variable font."""

    family: str
    file: str
    weight: int | None = None


@dataclass(frozen=True)
class FontPair:
    key: FontKey
    label: str
    latin: str  # CSS family names
    arabic: str
    faces: tuple[Face, ...]

    @property
    def stack(self) -> str:
        return f'"{self.latin}", "{self.arabic}"'


CATALOGUE: dict[FontKey, FontPair] = {
    pair.key: pair
    for pair in (
        FontPair(
            FontKey.INTER_CAIRO,
            "Inter / Cairo",
            "Inter",
            "Cairo",
            (Face("Inter", "Inter-Latin.ttf"), Face("Cairo", "Cairo-Arabic.ttf")),
        ),
        FontPair(
            FontKey.REEM_KUFI_KUFAM,
            "Reem Kufi / Kufam",
            "Reem Kufi",
            "Kufam",
            (Face("Reem Kufi", "ReemKufi-Latin.ttf"), Face("Kufam", "Kufam-Arabic.ttf")),
        ),
        FontPair(
            FontKey.POPPINS_TAJAWAL,
            "Poppins / Tajawal",
            "Poppins",
            "Tajawal",
            (
                Face("Poppins", "Poppins-Latin-Regular.ttf", 400),
                Face("Poppins", "Poppins-Latin-SemiBold.ttf", 600),
                Face("Poppins", "Poppins-Latin-Bold.ttf", 700),
                Face("Tajawal", "Tajawal-Arabic-Regular.ttf", 400),
                Face("Tajawal", "Tajawal-Arabic-Medium.ttf", 500),
                Face("Tajawal", "Tajawal-Arabic-Bold.ttf", 700),
            ),
        ),
        FontPair(
            FontKey.MONTSERRAT_ALEXANDRIA,
            "Montserrat / Alexandria",
            "Montserrat",
            "Alexandria",
            (
                Face("Montserrat", "Montserrat-Latin.ttf"),
                Face("Alexandria", "Alexandria-Arabic.ttf"),
            ),
        ),
    )
}

DEFAULT_TEXT = FontKey.INTER_CAIRO
DEFAULT_HEADING = FontKey.REEM_KUFI_KUFAM


def faces(*keys: FontKey) -> tuple[Face, ...]:
    """The files to declare (@font-face) for these pairs, each once."""
    return tuple(dict.fromkeys(face for key in keys for face in CATALOGUE[key].faces))
