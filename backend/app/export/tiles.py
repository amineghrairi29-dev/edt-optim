"""Tile colours of the exports: the same palette and the same assignment as the web
interface (``frontend/src/lib/tiles.ts``, docs/design.md "Carreaux"), checked by tests on
shared vectors (``data/tile-vectors.json``)."""

from collections.abc import Iterable
from dataclasses import dataclass

PAPER = "#FFF8EC"  # day theme background (docs/design.md)
INK = "#0A2A66"
INK_MUTED = "#5B4A2E"
LINE = "#E2CFA6"
BAND = "#F3E7CF"  # break band
ACCENT = "#C2410C"  # white text only on this accent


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


def hash_id(value: str) -> int:
    """FNV-1a 32-bit over UTF-16 code units, like ``hashId`` in tiles.ts."""
    h = 0x811C9DC5
    data = value.encode("utf-16-le")
    for i in range(0, len(data), 2):
        h ^= data[i] | (data[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def _utf16(value: str) -> bytes:
    """Sort key in UTF-16 code units: the order of JavaScript's default sort."""
    return value.encode("utf-16-be")


def assign_tiles(subject_ids: Iterable[str]) -> dict[str, Tile]:
    """A tile for each subject of an establishment, without collision for the first ten.

    Subjects are sorted by id (UTF-16 code units, as in TypeScript): the n-th of the first
    ten gets the n-th colour of the palette, so ten subjects never share a colour. Beyond
    ten, colours repeat: a subject takes the colour of its id's hash.
    """
    ordered = sorted(set(subject_ids), key=_utf16)
    return {
        sid: TILES[i] if i < len(TILES) else TILES[hash_id(sid) % len(TILES)]
        for i, sid in enumerate(ordered)
    }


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
