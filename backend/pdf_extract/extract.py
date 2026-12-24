"""Raw sessions of a timetable PDF: one page per group, one table per page.

The table has a header row (``J/Q``, then half-hour columns such as ``8h:30-`` / ``9h``), then a
row per day (``Lun`` ... ``Sam``). A session is a merged cell spanning its columns; a cell can
hold several sessions one above the other (the practicals of subgroups A and B in parallel).
Each session reads, top to bottom:

    subject (one or more lines)
    teacher
    room  badges            e.g. "Salle 09 Q TD": room, then Q (fortnightly) and the kind
    group letter            only for a subgroup, e.g. "1 IAG 11 A"

Cells are found from the drawn borders (pdfplumber, "lines" strategy), so a session's extent
comes from its cell, not from where its text happens to sit. Seen in the published PDF:

- badges wrapped to the next line (``TP 03 Q`` / ``TP``), group labels wrapped (``2 IAG`` /
  ``12 A``): read as one;
- a cell holding only a subgroup label, right under a fortnightly session of another subgroup
  of the same group: the same session for that subgroup (A and B alternate, one every other
  week).

Anything else that does not read this way is kept as ``Unread``, never guessed.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import time
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

from solver.models import Day, SessionKind

DAYS = {"Lun": Day.MON, "Mar": Day.TUE, "Mer": Day.WED, "Jeu": Day.THU, "Ven": Day.FRI}
DAYS["Sam"] = Day.SAT
KINDS = {k.value: k for k in SessionKind}
FORTNIGHTLY = "Q"

_GROUP = re.compile(r"Groupe\s*:\s*(.+?)\s*(?:Ann[ée]e|\n|$)")
_GROUP_PARTS = re.compile(r"^(\d)\s*([A-Za-z][A-Za-z ]*?)\s*(\d+)$")
_TIME = re.compile(r"(\d{1,2})\s*h?\s*:?\s*(\d{2})?")
_ROOM_LINE = re.compile(
    r"^(?P<room>(?:Amphi|Salle|TP|Labo|Bib)\b.*?)\s*(?P<badges>(?:\b(?:Q|C|TD|TP|CI)\b\s*)+)$"
)
_SUBGROUP_LABEL = re.compile(r"^\d\s*[A-Za-z][A-Za-z ]*?\s*\d+ [A-Z]$")
_BADGES = {"Q", *KINDS}
_TOLERANCE = 2.0  # points, between a cell border and a column border


@dataclass(frozen=True)
class RawSession:
    page: int  # 1-based
    group: str  # normalised, e.g. "1 Gest 23"
    day: Day
    start: time
    end: time
    subject: str
    teacher: str  # as printed (visual order for Arabic), spacing collapsed
    room: str
    kind: SessionKind | None  # None: no kind badge
    fortnightly: bool
    subgroup: str | None  # "A", "B": the session is for that subgroup of the page's group


@dataclass(frozen=True)
class Unread:
    page: int
    group: str
    reason: str
    text: str


@dataclass
class Extraction:
    pages: int = 0
    sessions: list[RawSession] = field(default_factory=list)
    unread: list[Unread] = field(default_factory=list)


def normalise_group(name: str) -> str:
    """``1Gest 24``, ``3Cpta1``, ``3 Fin1`` -> ``1 Gest 24``, ``3 Cpta 1``, ``3 Fin 1``."""
    name = " ".join(name.split())
    m = _GROUP_PARTS.match(name)
    return f"{m[1]} {' '.join(m[2].split())} {m[3]}" if m else name


def parse_time(text: str) -> time | None:
    """``8h:30``, ``11:40h``, ``13h10``, ``17h`` -> a time."""
    m = _TIME.search(text)
    if m is None:
        return None
    hour, minute = int(m[1]), int(m[2] or 0)
    return time(hour, minute) if hour < 24 and minute < 60 else None


def extract(path: Path) -> Extraction:
    result = Extraction()
    with pdfplumber.open(path) as pdf:
        result.pages = len(pdf.pages)
        for number, page in enumerate(pdf.pages, start=1):
            _read_page(page, number, result)
    return result


def _read_page(page: Page, number: int, out: Extraction) -> None:
    found = _GROUP.search(page.extract_text() or "")
    group = normalise_group(found[1]) if found else "?"
    tables = page.find_tables({"vertical_strategy": "lines", "horizontal_strategy": "lines"})
    if not found or not tables:
        out.unread.append(Unread(number, group, "page without a group or a table", ""))
        return
    cells = [(c, _text(page, c)) for c in max(tables, key=lambda t: len(t.cells)).cells]

    header = next((c for c, t in cells if t.strip() == "J/Q"), None)
    if header is None:
        out.unread.append(Unread(number, group, "no J/Q header", ""))
        return
    columns: list[tuple[float, float, time, time]] = []
    for c, text in cells:
        if abs(c[1] - header[1]) < _TOLERANCE and c[0] > header[0] and "-" in text:
            start, end = (parse_time(part) for part in text.split("-", 1))
            if start and end:
                columns.append((c[0], c[2], start, end))
    days = [(c[1], c[3], DAYS[t.strip()]) for c, t in cells if t.strip() in DAYS]

    read: dict[tuple[float, float, float], list[RawSession]] = {}  # (x0, x1, bottom) -> sessions
    for c, text in sorted(cells, key=lambda ct: (ct[0][0], ct[0][1])):
        if c[1] < header[3] - _TOLERANCE or c[0] < header[2] - _TOLERANCE or not text.strip():
            continue
        middle = (c[1] + c[3]) / 2
        day = next((d for top, bottom, d in days if top <= middle <= bottom), None)
        start = next((s for x0, _, s, _ in columns if abs(x0 - c[0]) < _TOLERANCE), None)
        end = next((e for _, x1, _, e in columns if abs(x1 - c[2]) < _TOLERANCE), None)
        if day is None or start is None or end is None:
            out.unread.append(Unread(number, group, "cell outside the day and time grid", text))
            continue
        if letter := _subgroup(" ".join(text.split()), group):
            above = next(
                (
                    v
                    for (x0, x1, y), v in read.items()
                    if _near(x0, c[0]) and _near(x1, c[2]) and _near(y, c[1])
                ),
                [],
            )
            last = above[-1] if above else None
            if last and last.fortnightly and last.subgroup not in (None, letter):
                session = replace(last, subgroup=letter)
                out.sessions.append(session)
                read[(c[0], c[2], c[3])] = [session]
            else:
                out.unread.append(Unread(number, group, "subgroup label alone", text))
            continue
        before = len(out.sessions)
        _read_cell(text, number, group, day, start, end, out)
        read[(c[0], c[2], c[3])] = out.sessions[before:]


def _near(a: float, b: float) -> bool:
    return abs(a - b) < _TOLERANCE


def _text(page: Page, bbox: tuple[float, float, float, float]) -> str:
    return page.crop(bbox).extract_text() or ""


def _read_cell(
    text: str, page: int, group: str, day: Day, start: time, end: time, out: Extraction
) -> None:
    lines = [" ".join(line.split()) for line in text.split("\n") if line.strip()]
    pending: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        room_line = _ROOM_LINE.match(line)
        if room_line is None:
            pending.append(line)
            continue
        badges = room_line["badges"].split()
        while i < len(lines) and all(b in _BADGES for b in lines[i].split()):
            badges += lines[i].split()  # wrapped badges
            i += 1
        kinds = [KINDS[b] for b in badges if b in KINDS]
        subgroup, foreign = None, ""
        for width in (1, 2):  # the label, or the label wrapped on two lines
            label = " ".join(lines[i : i + width])
            if i + width > len(lines):
                break
            if normalise_group(label) == group:  # the whole group, named (masters)
                i += width
                break
            if letter := _subgroup(label, group):
                subgroup = letter
                i += width
                break
            if _SUBGROUP_LABEL.match(label):  # a subgroup of another group: one audience only
                foreign = label
                i += width
                break
        if len(pending) < 2 or len(kinds) > 1 or foreign:
            reason = (
                "no teacher line"
                if len(pending) < 2
                else "several kinds"
                if len(kinds) > 1
                else "subgroup of another group"
            )
            text = " / ".join([*pending, line, foreign] if foreign else [*pending, line])
            out.unread.append(Unread(page, group, reason, text))
        else:
            out.sessions.append(
                RawSession(
                    page=page,
                    group=group,
                    day=day,
                    start=start,
                    end=end,
                    subject=" ".join(pending[:-1]),
                    teacher=pending[-1],
                    room=room_line["room"],
                    kind=kinds[0] if kinds else None,
                    fortnightly=FORTNIGHTLY in badges,
                    subgroup=subgroup,
                )
            )
        pending = []
    if pending:
        out.unread.append(Unread(page, group, "text without a room line", " / ".join(pending)))


def _subgroup(line: str, group: str) -> str | None:
    """The letter of a subgroup line of this page's group (``1 IAG 11 A`` -> ``A``)."""
    head, _, letter = line.rpartition(" ")
    return (
        letter if len(letter) == 1 and letter.isalpha() and normalise_group(head) == group else None
    )
