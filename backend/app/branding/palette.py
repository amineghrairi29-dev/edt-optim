"""The colours of a charter on each theme: three roles, each with its ink.

primary: actions (buttons, focus ring); secondary: selection (tabs, segments, active item,
links); accent: highlights (score, status badges, "what changed"). The Zellige backgrounds do
not change: each role is fixed against the backgrounds of its theme (colors.fix_contrast).
"""

from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache

from app.branding.colors import fix_contrast, ink_on, normalise
from app.export.tiles import ACCENT, BAND, PAPER


class ColorRole(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    ACCENT = "accent"


class Theme(StrEnum):
    NIGHT = "night"
    DAY = "day"
    PRINT = "print"


# The backgrounds a role colour sits on, in each theme (frontend/src/app/globals.css, PDF).
BACKGROUNDS: dict[Theme, tuple[str, ...]] = {
    Theme.NIGHT: ("#071A3D", "#0E2550", "#16325F"),  # bg, surface, surface-2
    Theme.DAY: ("#FFF8EC", "#F6EAD3"),  # bg and surface, surface-2
    Theme.PRINT: (PAPER, BAND, "#FFFFFF"),  # paper, break band, white
}
TARGET = 4.5  # AA text: the same colour is text and button fill


@dataclass(frozen=True)
class Swatch:
    color: str
    ink: str


@dataclass(frozen=True)
class Tokens:
    primary: Swatch
    secondary: Swatch
    accent: Swatch

    def of(self, role: ColorRole) -> Swatch:
        swatch: Swatch = getattr(self, role.value)
        return swatch


@dataclass(frozen=True)
class Adjustment:
    role: ColorRole
    theme: Theme
    requested: str
    applied: str
    ratio: float  # worst contrast of the applied colour on the theme's backgrounds


@dataclass(frozen=True)
class Colors:
    """What the administration typed (normalised)."""

    primary: str
    secondary: str
    accent: str

    def __post_init__(self) -> None:
        for role in ColorRole:
            object.__setattr__(self, role.value, normalise(getattr(self, role.value)))

    def of(self, role: ColorRole) -> str:
        value: str = getattr(self, role.value)
        return value


@dataclass(frozen=True)
class Palette:
    themes: dict[Theme, Tokens]
    adjustments: tuple[Adjustment, ...] = field(default=())


@lru_cache(maxsize=512)  # served on every public page: computed once per charter
def palette(colors: Colors) -> Palette:
    """The colours served for each theme, and every correction made."""
    themes: dict[Theme, Tokens] = {}
    adjustments: list[Adjustment] = []
    for theme in Theme:
        swatches: dict[ColorRole, Swatch] = {}
        for role in ColorRole:
            fixed = fix_contrast(colors.of(role), BACKGROUNDS[theme], TARGET)
            swatches[role] = Swatch(fixed.color, ink_on(fixed.color))
            if fixed.changed:
                adjustments.append(
                    Adjustment(role, theme, colors.of(role), fixed.color, round(fixed.ratio, 2))
                )
        themes[theme] = Tokens(**{r.value: s for r, s in swatches.items()})
    return Palette(themes, tuple(adjustments))


def _same(color: str, ink: str) -> Tokens:
    swatch = Swatch(color, ink)
    return Tokens(swatch, swatch, swatch)


# Without a charter: the Zellige values (globals.css, export/tiles.py), AA on every background
# of their theme like a corrected charter (tests/test_branding_palette.py).
DEFAULT = Palette(
    {
        Theme.NIGHT: _same("#F2B705", "#1A1406"),
        Theme.DAY: _same("#BE3A00", "#FFFFFF"),
        Theme.PRINT: _same(ACCENT, "#FFFFFF"),
    }
)
