"""Colours: OKLCH and a contrast fix that only moves the lightness.

A colour that does not reach the contrast target on every background of a theme is made
lighter (dark backgrounds) or darker (light backgrounds) in OKLCH, hue kept. Chroma goes down
only where the colour would leave the sRGB gamut at that lightness.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.export.tiles import contrast, luminance

HEX = re.compile(r"^#[0-9A-F]{6}$")
WHITE = "#FFFFFF"
DARK = "#111111"  # ink on light colours


def normalise(color: str) -> str:
    """``#RRGGBB`` in upper case; ValueError otherwise."""
    value = color.strip().upper()
    if not HEX.match(value):
        raise ValueError(f"not a #RRGGBB colour: {color!r}")
    return value


# --- sRGB <-> OKLab (Björn Ottosson, 2020) -----------------------------------------------


def _to_linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _to_gamma(v: float) -> float:
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def _rgb(color: str) -> tuple[float, float, float]:
    c = color.lstrip("#")
    return int(c[0:2], 16) / 255, int(c[2:4], 16) / 255, int(c[4:6], 16) / 255


def oklch(color: str) -> tuple[float, float, float]:
    """(L 0..1, C, h in degrees) of a ``#RRGGBB`` colour."""
    r, g, b = (_to_linear(v) for v in _rgb(color))
    l_ = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return lightness, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def _linear_rgb(lightness: float, chroma: float, hue: float) -> tuple[float, float, float]:
    a = chroma * math.cos(math.radians(hue))
    b = chroma * math.sin(math.radians(hue))
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def _in_gamut(rgb: tuple[float, float, float]) -> bool:
    return all(-1e-6 <= v <= 1 + 1e-6 for v in rgb)


def from_oklch(lightness: float, chroma: float, hue: float) -> str:
    """``#RRGGBB`` of an OKLCH colour, chroma lowered until it fits in sRGB."""
    lightness = min(max(lightness, 0.0), 1.0)
    rgb = _linear_rgb(lightness, chroma, hue)
    if not _in_gamut(rgb):
        low, high = 0.0, chroma
        for _ in range(30):
            mid = (low + high) / 2
            if _in_gamut(_linear_rgb(lightness, mid, hue)):
                low = mid
            else:
                high = mid
        rgb = _linear_rgb(lightness, low, hue)
    channels = (round(min(max(_to_gamma(min(max(v, 0.0), 1.0)), 0.0), 1.0) * 255) for v in rgb)
    return "#{:02X}{:02X}{:02X}".format(*channels)


# --- contrast fix ------------------------------------------------------------------------


def worst_contrast(color: str, backgrounds: Sequence[str]) -> float:
    return min(contrast(color, bg) for bg in backgrounds)


@dataclass(frozen=True)
class Fixed:
    color: str  # the colour served
    ratio: float  # its worst contrast on the backgrounds
    changed: bool


def fix_contrast(color: str, backgrounds: Sequence[str], target: float = 4.5) -> Fixed:
    """``color`` if it reaches ``target`` on every background, else the nearest lightness
    that does (lighter on dark backgrounds, darker on light ones), hue kept."""
    color = normalise(color)
    ratio = worst_contrast(color, backgrounds)
    if ratio >= target:
        return Fixed(color, ratio, changed=False)
    dark = max(luminance(bg) for bg in backgrounds) < 0.5
    lightness, chroma, hue = oklch(color)
    end = 1.0 if dark else 0.0

    def passes(value: float) -> bool:
        return worst_contrast(from_oklch(value, chroma, hue), backgrounds) >= target

    # The lightness end (white or black) always passes on backgrounds of one kind.
    near, far = lightness, end
    for _ in range(40):
        mid = (near + far) / 2
        if passes(mid):
            far = mid
        else:
            near = mid
    fixed = from_oklch(far, chroma, hue)
    step = 0.002 if dark else -0.002
    while worst_contrast(fixed, backgrounds) < target:  # rounding to 8 bits
        far = min(max(far + step, 0.0), 1.0)
        fixed = from_oklch(far, chroma, hue)
    return Fixed(fixed, worst_contrast(fixed, backgrounds), changed=True)


def ink_on(fill: str) -> str:
    """White or near black, whichever reads better on ``fill``."""
    return WHITE if contrast(WHITE, fill) >= contrast(DARK, fill) else DARK
