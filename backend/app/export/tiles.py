"""Tile colours: the palette of docs/design.md ("Carreaux") and the rule that gives a colour
to a subject without a stored one. The same palette and rule as the web interface
(``frontend/src/lib/tiles.ts``), checked by tests on shared vectors
(``data/tile-vectors.json``).

A subject's colour is stored by the UI side (table ``subject_colour``, never in the solver
``Instance``): chosen when the subject is created, then changed only by the user.
"""

import enum
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

PAPER = "#FFF8EC"  # day theme background (docs/design.md)
INK = "#0A2A66"
INK_MUTED = "#5B4A2E"
LINE = "#E2CFA6"
BAND = "#F3E7CF"  # break band
ACCENT = "#BE3A00"  # terracotta, AA on paper and band; white text on it


class TileName(enum.StrEnum):
    """The ten colours, in palette order (the order of the first free colour)."""

    COBALT = "cobalt"
    TERRACOTTA = "terracotta"
    SKY = "sky"
    SAFFRON = "saffron"
    TURQUOISE = "turquoise"
    MAUVE = "mauve"
    ROSE = "rose"
    OLIVE = "olive"
    SAND = "sand"
    SLATE = "slate"


@dataclass(frozen=True)
class Tile:
    name: str
    fill: str
    ink: str

    @property
    def edge(self) -> str:
        """Outline that keeps the tile visible on paper (≥ 3:1), even for light colours."""
        return edge_of(self.fill)


TILES: tuple[Tile, ...] = (
    Tile("cobalt", "#2F6AFF", "#FFFFFF"),
    Tile("terracotta", "#F06A3B", "#1A0A04"),
    Tile("sky", "#8EC5FF", "#061A33"),
    Tile("saffron", "#F2B705", "#1A1406"),
    Tile("turquoise", "#14B8A6", "#032620"),
    Tile("mauve", "#C084FC", "#1F0733"),
    Tile("rose", "#FF7AA8", "#2A0614"),
    Tile("olive", "#9BD15A", "#102006"),
    Tile("sand", "#E9D3A6", "#2B1E05"),
    Tile("slate", "#B8C4D9", "#0B1730"),
)
TILE_BY_NAME: dict[str, Tile] = {t.name: t for t in TILES}
PALETTE: tuple[TileName, ...] = tuple(TileName)


def next_colour(used: Counter[TileName]) -> TileName:
    """The first colour of the palette no subject uses; when all ten are taken, the least
    used one (the first in palette order among equals)."""
    return min(PALETTE, key=lambda c: (used[c], PALETTE.index(c)))


def complete_colours(
    subject_ids: Iterable[str], stored: Mapping[str, TileName | str]
) -> dict[str, TileName]:
    """A colour for each subject: its stored colour, else the next colour (``next_colour``)
    given the colours already held, subjects taken in the given order.

    Only the given subjects count as users of a colour: a stored colour of a subject not in
    the list (a deleted one) frees its colour.
    """
    ids = list(dict.fromkeys(subject_ids))
    colours = {sid: TileName(stored[sid]) for sid in ids if sid in stored}
    used = Counter(colours.values())
    for sid in ids:
        if sid not in colours:
            colour = next_colour(used)
            colours[sid] = colour
            used[colour] += 1
    return {sid: colours[sid] for sid in ids}


def tiles_of(subject_ids: Iterable[str], stored: Mapping[str, TileName | str]) -> dict[str, Tile]:
    return {sid: TILE_BY_NAME[c] for sid, c in complete_colours(subject_ids, stored).items()}


# --- contrast (WCAG 2) ------------------------------------------------------------------


def _rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def luminance(color: str) -> float:
    def channel(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def edge_of(fill: str, background: str = PAPER, target: float = 3.0) -> str:
    """``fill`` itself if it stands out from the paper, else ``fill`` darkened until it does."""
    r, g, b = _rgb(fill)
    factor = 1.0
    color = fill
    while contrast(color, background) < target and factor > 0:
        factor = round(factor - 0.05, 2)
        color = "#{:02X}{:02X}{:02X}".format(*(int(v * factor) for v in (r, g, b)))
    return color
