"""A small synthetic timetable PDF laid out like the published one, for the tests.

    python -m pdf_extract.sample tests/data/pdf_sample.pdf     (WeasyPrint: in the container)

Three groups of one cohort, invented subjects, teachers (Arabic, written with escapes) and
rooms. It holds every case the extraction handles: a lecture shared by the three groups,
practicals of subgroups A and B in one cell, a fortnightly practical alternating between A
and B (wrapped badges, then a label alone in the row below), a fortnightly tutorial printed
alike on two of the three pages (one session of part of the section), a session off the
grid, a 3-hour block, Saturday, the last period, a whole-group label, a cell without a
teacher line and the header written without spaces (``1Tst 12``).
"""

import sys
from dataclasses import dataclass
from pathlib import Path

# Header labels as printed, irregular spellings included.
COLUMNS = [
    ("8h-", "8h:30"), ("8h:30-", "9h"), ("9h-", "9h:30"), ("9h:40-", "10h:10"),
    ("10h:10-", "10h:40"), ("10h:40-", "11h:10"), ("11h:10-", "11:40h"), ("11h:40-", "12h:10"),
    ("12h:10-", "12h:40"), ("12h:40-", "13h10"), ("13h10-", "13h:25"), ("13h:25-", "13h:55"),
    ("13h:55-", "14h:25"), ("14h:25-", "14h:55"), ("14h:55-", "15h:25"), ("15h:25-", "15h:55"),
    ("15h:55-", "16:25h"), ("16h:30-", "17h"), ("17h-", "17:30h"), ("17h:30-", "18h"),
]  # fmt: skip
DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"]

TEACHERS = {
    "T1": "\u0623\u0633\u062a\u0627\u0630 \u0623\u0644\u0641",
    "T2": "\u0623\u0633\u062a\u0627\u0630 \u0628\u0627\u0621",
    "T3": "\u0623\u0633\u062a\u0627\u0630\u0629 \u062a\u0627\u0621",
    "T4": "\u0623\u0633\u062a\u0627\u0630 \u062b\u0627\u0621",
    "T5": "\u0623\u0633\u062a\u0627\u0630\u0629 \u062c\u064a\u0645",
    "T6": "\u0623\u0633\u062a\u0627\u0630 \u062d\u0627\u0621",
}


@dataclass(frozen=True)
class Item:
    subject: str
    teacher: str | None  # key of TEACHERS; None: no teacher line
    room: str
    badges: str  # "Q TD"; a newline wraps them
    label: str | None = None  # "1 Tst 11 A", or the group's name


@dataclass(frozen=True)
class Cell:
    first: int  # first column (0-based)
    span: int  # number of half-hour columns
    items: tuple[Item, ...] = ()
    label_below: str | None = None  # a label alone, in the day's second row


SHARED = Item("Mati\u00e8re commune", "T1", "Amphi 01", "C")
PAGES: dict[str, dict[str, list[Cell]]] = {
    "1 Tst 11": {
        "Lun": [
            Cell(0, 3, (SHARED,)),
            Cell(3, 3, (
                Item("Informatique", "T2", "TP 01", "TP", "1 Tst 11 A"),
                Item("Informatique", "T3", "TP 02", "TP", "1 Tst 11 B"),
            )),
        ],
        "Mar": [
            Cell(0, 3, (Item("R\u00e9seaux", "T2", "TP 01", "Q\nTP", "1 Tst 11 A"),), "1 Tst 11 B"),
            Cell(11, 3, (Item("Gestion", "T4", "Salle 01", "Q TD"),)),
        ],
        "Mer": [Cell(7, 2, (Item("Atelier", "T4", "Salle 02", "TD"),))],
        "Ven": [Cell(17, 3, (Item("Statistique", "T6", "Salle 01", "CI"),))],
        "Sam": [Cell(0, 3, (Item("Anglais", "T5", "Labo", "TD"),))],
    },
    "1Tst 12": {
        "Lun": [Cell(0, 3, (SHARED,))],
        "Mar": [Cell(11, 3, (Item("Gestion", "T4", "Salle 01", "Q TD"),))],
        "Jeu": [Cell(3, 6, (Item("Projet", "T6", "Bib 01", "CI", "1 Tst 12"),))],
    },
    "1 Tst 13": {
        "Lun": [Cell(0, 3, (SHARED,))],
        "Mer": [Cell(3, 3, (Item("Sans enseignant", None, "Salle 03", "TD"),))],
    },
}  # fmt: skip

STYLE = """
@font-face { font-family: "Inter"; src: url("fonts/Inter-Latin.ttf"); }
@font-face { font-family: "Cairo"; src: url("fonts/Cairo-Arabic.ttf"); }
@page { size: A4 landscape; margin: 10pt; }
body { font-family: "Inter", "Cairo"; font-size: 6.5pt; }
table { border-collapse: collapse; width: 100%; table-layout: fixed; }
td { border: 0.6pt solid black; text-align: center; vertical-align: middle; padding: 1pt; }
.head td { height: 30pt; }
.day { height: 40pt; }
"""


def _item(item: Item) -> str:
    teacher = f"<div>{TEACHERS[item.teacher]}</div>" if item.teacher else ""
    badges = item.badges.replace("\n", "<br>")
    label = f"<div>{item.label}</div>" if item.label else ""
    return f"<div>{item.subject}</div>{teacher}<div>{item.room} {badges}</div>{label}"


def _row(cells: list[Cell], row: int, rows: int, day: str) -> str:
    """Row 0 of a day holds the cells; row 1, if any, the labels alone under their cell.

    With two rows, a cell without a label below and every empty column span both rows.
    """
    tall = ' rowspan="2"' if rows == 2 else ""
    html = f"<td{tall}>{day}</td>" if row == 0 else ""
    column = 0
    for cell in sorted(cells, key=lambda c: c.first):
        if row == 0:
            html += f"<td{tall}></td>" * (cell.first - column)
            span = "" if cell.label_below else tall
            html += f'<td colspan="{cell.span}"{span}>{"".join(map(_item, cell.items))}</td>'
        elif cell.label_below:
            html += f'<td colspan="{cell.span}">{cell.label_below}</td>'
        column = cell.first + cell.span
    if row == 0:
        html += f"<td{tall}></td>" * (len(COLUMNS) - column)
    return f'<tr class="day">{html}</tr>'


def html() -> str:
    pages = []
    for group, days in PAGES.items():
        head = "".join(f"<td>{a}<br>{b}</td>" for a, b in COLUMNS)
        body = ""
        for day in DAYS:
            cells = days.get(day, [])
            rows = 2 if any(c.label_below for c in cells) else 1
            body += "".join(_row(cells, r, rows, day) for r in range(rows))
        pages.append(
            f'<table style="page-break-after: always">'
            f'<tr><td colspan="21">Groupe : {group} Ann\u00e9e Universitaire: 2026/2025</td></tr>'
            f'<tr class="head"><td>J/Q</td>{head}</tr>{body}</table>'
        )
    return f"<html><head><style>{STYLE}</style></head><body>{''.join(pages)}</body></html>"


def write(path: Path) -> None:
    from weasyprint import HTML  # Pango: in the container

    from app.export.pdf import EXPORT_DIR

    HTML(string=html(), base_url=EXPORT_DIR.as_uri() + "/").write_pdf(path)


if __name__ == "__main__":
    write(Path(sys.argv[1]))
