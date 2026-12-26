"""Parts of the day, hours and "the n-th period", as periods of the grid.

- Morning and afternoon: split at the longest break of the day (the lunch break, 12:40 at
  some schools); on a tie, the break nearest noon. Without any break, a period starting
  before noon is in the morning.
- An hour reads the periods it touches: "après 14h" every period still running at 14:00
  (one ending after it), "avant 10h" every period started before 10:00, "de 8h à 10h" those
  overlapping that span, "à 14h" the one running at 14:00 (or starting then). The card shows
  the exact periods: the admin corrects there.
- "2h", "ba3d 3h": an hour from 1 to 6 is in the afternoon (14:00, 15:00), as said aloud.
"""

import re
from datetime import time
from itertools import pairwise

from solver.models import TimeGrid

_HOUR = re.compile(r"^(\d{1,2})(?:h(\d{2})?|:(\d{2}))?$")


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def day_parts(grid: TimeGrid) -> tuple[frozenset[int], frozenset[int]]:
    """(morning, afternoon) period indices."""
    periods = grid.periods
    breaks = [
        (_minutes(nxt.start) - _minutes(prev.end), i + 1)
        for i, (prev, nxt) in enumerate(pairwise(periods))
        if nxt.start > prev.end
    ]
    if breaks:
        noon = 12 * 60

        def distance(split: int) -> int:
            return abs(
                (_minutes(periods[split - 1].end) + _minutes(periods[split].start)) // 2 - noon
            )

        _, split = max(breaks, key=lambda b: (b[0], -distance(b[1])))
    else:
        split = next(
            (i for i, p in enumerate(periods) if _minutes(p.start) >= 12 * 60), len(periods)
        )
    return frozenset(range(split)), frozenset(range(split, len(periods)))


def parse_hour(word: str, *, bare: bool) -> time | None:
    """ "14h", "14h30", "9:30" (and "14" alone when ``bare``) as a time of day."""
    m = _HOUR.match(word)
    if m is None or (not bare and m.group(2) is None and m.group(3) is None and "h" not in word):
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or m.group(3) or 0)
    if 1 <= hour <= 6:
        hour += 12
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def after(grid: TimeGrid, t: time) -> frozenset[int]:
    return frozenset(i for i, p in enumerate(grid.periods) if p.end > t)


def before(grid: TimeGrid, t: time) -> frozenset[int]:
    return frozenset(i for i, p in enumerate(grid.periods) if p.start < t)


def between(grid: TimeGrid, start: time, end: time) -> frozenset[int]:
    return frozenset(i for i, p in enumerate(grid.periods) if p.start < end and p.end > start)


def at(grid: TimeGrid, t: time) -> frozenset[int]:
    return frozenset(i for i, p in enumerate(grid.periods) if p.start <= t < p.end)
