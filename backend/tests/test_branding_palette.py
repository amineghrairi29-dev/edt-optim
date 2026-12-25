"""Charter colours: OKLCH, the lightness-only contrast fix, the palette of each theme."""

import random
import re
from pathlib import Path

import pytest

from app.branding.colors import fix_contrast, from_oklch, normalise, oklch, worst_contrast
from app.branding.palette import BACKGROUNDS, DEFAULT, TARGET, ColorRole, Colors, Theme, palette
from app.export.tiles import contrast

GLOBALS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "app" / "globals.css"
OCEAN = Colors(primary="#0069b4", secondary="#33AACF", accent="#F09028")


def _hue_gap(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def test_normalise() -> None:
    assert normalise(" #0069b4 ") == "#0069B4"
    for bad in ("0069B4", "#069", "#0069B4FF", "#GG0000", "blue"):
        with pytest.raises(ValueError):
            normalise(bad)


@pytest.mark.parametrize("color", ["#000000", "#FFFFFF", "#0069B4", "#F09028", "#33AACF"])
def test_oklch_round_trip(color: str) -> None:
    assert from_oklch(*oklch(color)) == color


def test_a_colour_that_passes_is_kept() -> None:
    fixed = fix_contrast("#F2B705", BACKGROUNDS[Theme.NIGHT])
    assert (fixed.color, fixed.changed) == ("#F2B705", False)


def test_ocean_is_lightened_at_night_and_darkened_on_paper() -> None:
    result = palette(OCEAN)
    changed = {(a.role, a.theme) for a in result.adjustments}
    # #0069B4: 5.7:1 on white, 3.0:1 on the night background.
    assert (ColorRole.PRIMARY, Theme.NIGHT) in changed
    assert (ColorRole.PRIMARY, Theme.DAY) not in changed
    # #33AACF and #F09028: below 3:1 on paper.
    for role in (ColorRole.SECONDARY, ColorRole.ACCENT):
        assert (role, Theme.DAY) in changed and (role, Theme.PRINT) in changed
        assert (role, Theme.NIGHT) not in changed
    night = result.themes[Theme.NIGHT].primary.color
    assert oklch(night)[0] > oklch("#0069B4")[0]
    paper = result.themes[Theme.PRINT].accent.color
    assert oklch(paper)[0] < oklch("#F09028")[0]


def test_ocean_values_are_pinned() -> None:
    """The served colours change only with this test (screenshots, PDFs, printed sheets)."""
    themes = palette(OCEAN).themes
    assert {t.value: [themes[t].of(r).color for r in ColorRole] for t in Theme} == {
        "night": ["#4A9FEE", "#33AACF", "#F09028"],
        "day": ["#0069B4", "#007492", "#9F5900"],
        "print": ["#0069B4", "#00728F", "#9C5700"],
    }


def test_every_colour_reaches_aa_with_its_hue_kept() -> None:
    rng = random.Random(7)
    for _ in range(300):
        requested = f"#{rng.randrange(0x1000000):06X}"
        _, chroma, hue = oklch(requested)
        result = palette(Colors(requested, requested, requested))
        for theme in Theme:
            swatch = result.themes[theme].primary
            assert worst_contrast(swatch.color, BACKGROUNDS[theme]) >= TARGET, (requested, theme)
            assert contrast(swatch.ink, swatch.color) >= TARGET, (requested, theme)
            if swatch.color == requested:
                continue
            assert worst_contrast(requested, BACKGROUNDS[theme]) < TARGET
            _, new_chroma, new_hue = oklch(swatch.color)
            if chroma > 0.03 and new_chroma > 0.03:
                assert _hue_gap(hue, new_hue) < 4, (requested, swatch.color)


def test_the_default_is_zellige_as_designed() -> None:
    """No charter: the values of globals.css and of the PDF, untouched (no correction)."""
    css = GLOBALS.read_text("utf-8")
    night, day = css.split('[data-theme="day"] {', 1)

    def token(block: str, name: str) -> str:
        found = re.search(rf"--{name}:\s*(#[0-9a-fA-F]{{6}})", block)
        assert found, name
        return found.group(1).upper()

    assert DEFAULT.themes[Theme.NIGHT].primary.color == token(night, "z-primary")
    assert DEFAULT.themes[Theme.NIGHT].primary.ink == token(night, "z-primary-ink")
    assert DEFAULT.themes[Theme.DAY].primary.color == token(day, "z-primary")
    assert DEFAULT.themes[Theme.DAY].primary.ink == token(day, "z-primary-ink")
    assert DEFAULT.adjustments == ()


def _tokens(block: str) -> dict[str, str]:
    return {k: v.upper() for k, v in re.findall(r"--(z-[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", block)}


# Text-like tokens of globals.css, read on every background of their theme.
_TEXT_TOKENS = (
    "z-text",
    "z-text-muted",
    "z-success",
    "z-danger",
    "z-primary",
    "z-secondary",
    "z-highlight",
)
_SURFACES = ("z-bg", "z-surface", "z-surface-2")


def test_every_default_token_is_aa_on_its_backgrounds() -> None:
    """Our own theme meets the rule a charter must meet: 4.5:1 on each background."""
    failures: list[str] = []
    # The palette served without a charter (admin, public pages, PDF and QR prints).
    for theme, tokens in DEFAULT.themes.items():
        for role in ColorRole:
            swatch = tokens.of(role)
            if (ratio := worst_contrast(swatch.color, BACKGROUNDS[theme])) < TARGET:
                failures.append(f"{theme.value} {role.value} {swatch.color}: {ratio:.2f}")
            if (ratio := contrast(swatch.color, swatch.ink)) < TARGET:
                failures.append(f"{theme.value} {role.value} ink {swatch.ink}: {ratio:.2f}")
    # The interface tokens of globals.css: night (default), then day (it inherits the rest).
    css = GLOBALS.read_text("utf-8")
    night_block, day_block = css.split('[data-theme="day"] {', 1)
    night = _tokens(night_block.split("}", 1)[0])
    day = {**night, **_tokens(day_block.split("}", 1)[0])}
    for name, values in (("night", night), ("day", day)):
        backgrounds = [values[s] for s in _SURFACES]
        for token in _TEXT_TOKENS:
            if (ratio := worst_contrast(values[token], backgrounds)) < TARGET:
                failures.append(f"globals {name} {token} {values[token]}: {ratio:.2f}")
        for token in ("z-primary", "z-secondary", "z-highlight"):
            if (ratio := contrast(values[token], values[f"{token}-ink"])) < TARGET:
                failures.append(f"globals {name} {token}-ink: {ratio:.2f}")
    assert not failures, failures
