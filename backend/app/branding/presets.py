"""Ready-made charters. Neutral names only: no real establishment's name or logo here."""

from dataclasses import dataclass
from enum import StrEnum

from app.branding.fonts import FontKey


class PresetKey(StrEnum):
    OCEAN = "ocean"


@dataclass(frozen=True)
class Preset:
    key: PresetKey
    label: str
    primary: str
    secondary: str
    accent: str
    font_heading: FontKey
    font_text: FontKey


PRESETS: dict[PresetKey, Preset] = {
    PresetKey.OCEAN: Preset(
        PresetKey.OCEAN,
        "Océan",
        "#0069B4",
        "#33AACF",
        "#F09028",
        FontKey.POPPINS_TAJAWAL,
        FontKey.MONTSERRAT_ALEXANDRIA,
    ),
}
