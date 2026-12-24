"""Reading a timetable PDF back (pdf_extract.extract), on the synthetic sample."""

import os
from datetime import time
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from pdf_extract.extract import Extraction, extract, normalise_group, parse_time
from solver.models import Day, SessionKind

SAMPLE = Path(__file__).parent / "data" / "pdf_sample.pdf"
C, TD, TP, CI = SessionKind.C, SessionKind.TD, SessionKind.TP, SessionKind.CI


@pytest.fixture(scope="module")
def sample() -> Extraction:
    return extract(SAMPLE)


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ("1 Gest 23", "1 Gest 23"),
        ("1Gest 24", "1 Gest 24"),
        ("3Cpta1", "3 Cpta 1"),
        ("3 Fin1", "3 Fin 1"),
        ("3  Log Pro 2", "3 Log Pro 2"),
        ("1MP IDM", "1MP IDM"),
    ],
)
def test_group_names_are_normalised(printed: str, expected: str) -> None:
    assert normalise_group(printed) == expected


@pytest.mark.parametrize(
    ("printed", "expected"),
    [("8h", time(8)), ("8h:30", time(8, 30)), ("11:40h", time(11, 40)), ("13h10", time(13, 10))],
)
def test_header_times_are_read(printed: str, expected: time) -> None:
    assert parse_time(printed) == expected


def test_every_session_is_read(sample: Extraction) -> None:
    read = {
        (s.group, s.day, s.start, s.end, s.subject, s.room, s.kind, s.fortnightly, s.subgroup)
        for s in sample.sessions
    }
    t = time
    assert sample.pages == 3
    assert len(sample.sessions) == len(read) == 13
    assert read == {
        ("1 Tst 11", Day.MON, t(8), t(9, 30), "Matière commune", "Amphi 01", C, False, None),
        ("1 Tst 11", Day.MON, t(9, 40), t(11, 10), "Informatique", "TP 01", TP, False, "A"),
        ("1 Tst 11", Day.MON, t(9, 40), t(11, 10), "Informatique", "TP 02", TP, False, "B"),
        # wrapped badges; the label alone below gives the same session to B
        ("1 Tst 11", Day.TUE, t(8), t(9, 30), "Réseaux", "TP 01", TP, True, "A"),
        ("1 Tst 11", Day.TUE, t(8), t(9, 30), "Réseaux", "TP 01", TP, True, "B"),
        ("1 Tst 11", Day.TUE, t(13, 25), t(14, 55), "Gestion", "Salle 01", TD, True, None),
        ("1 Tst 11", Day.WED, t(11, 40), t(12, 40), "Atelier", "Salle 02", TD, False, None),
        ("1 Tst 11", Day.FRI, t(16, 30), t(18), "Statistique", "Salle 01", CI, False, None),
        ("1 Tst 11", Day.SAT, t(8), t(9, 30), "Anglais", "Labo", TD, False, None),
        ("1 Tst 12", Day.MON, t(8), t(9, 30), "Matière commune", "Amphi 01", C, False, None),
        ("1 Tst 12", Day.TUE, t(13, 25), t(14, 55), "Gestion", "Salle 01", TD, True, None),
        # a 3-hour block; the label naming the whole group is not a subgroup
        ("1 Tst 12", Day.THU, t(9, 40), t(12, 40), "Projet", "Bib 01", CI, False, None),
        ("1 Tst 13", Day.MON, t(8), t(9, 30), "Matière commune", "Amphi 01", C, False, None),
    }


def test_a_teacher_reads_the_same_on_every_page(sample: Extraction) -> None:
    shared = {s.teacher for s in sample.sessions if s.subject == "Matière commune"}
    assert len(shared) == 1
    assert len({s.teacher for s in sample.sessions}) == 6
    assert all("\u0623" in s.teacher for s in sample.sessions)  # Arabic, as printed


def test_what_cannot_be_read_is_kept(sample: Extraction) -> None:
    assert [(u.group, u.reason, u.text) for u in sample.unread] == [
        ("1 Tst 13", "no teacher line", "Sans enseignant / Salle 03 TD")
    ]


@pytest.mark.pdf
def test_the_sample_is_up_to_date(tmp_path: Path, sample: Extraction) -> None:
    """The committed PDF is what ``pdf_extract.sample`` writes today."""
    try:
        import weasyprint  # noqa: F401
    except OSError as exc:  # Pango missing
        if os.environ.get("REQUIRE_PDF"):
            raise
        pytest.skip(f"WeasyPrint cannot load Pango here ({exc.__class__.__name__})")
    from pdf_extract.sample import write

    write(tmp_path / "sample.pdf")
    again = extract(tmp_path / "sample.pdf")
    assert (again.sessions, again.unread) == (sample.sessions, sample.unread)
