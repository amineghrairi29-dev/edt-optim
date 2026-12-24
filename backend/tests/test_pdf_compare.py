"""Diagnosis, scenarios and comparison report (pdf_extract.compare, .cli), on the sample."""

import dataclasses
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from pdf_extract.anonymize import Pseudonyms
from pdf_extract.build import Built, build
from pdf_extract.cli import main
from pdf_extract.compare import metrics, prudent, worse_on_late_or_saturday, worst_atom
from pdf_extract.extract import extract
from solver.models import Day

SAMPLE = Path(__file__).parent / "data" / "pdf_sample.pdf"


@pytest.fixture(scope="module")
def built() -> Built:
    return build(extract(SAMPLE), Pseudonyms())


def test_prudent_closes_the_days_a_teacher_does_not_teach_today(built: Built) -> None:
    careful = prudent(built.instance, built.current)
    teacher_of = {x.id: x.teacher_id for x in built.instance.lessons}
    for teacher in careful.teachers:
        today = {a.day for a in built.current if teacher_of[a.lesson_id] == teacher.id}
        closed = {slot.day for slot in teacher.unavailable}
        assert closed == set(careful.grid.days) - today
        assert len(teacher.unavailable) == len(closed) * len(careful.grid.periods)
    assert careful.lessons == built.instance.lessons


def test_metrics_of_the_current_timetable(built: Built) -> None:
    m = metrics(built.instance, list(built.current))
    # 6 weekly one-period sessions, a 3-hour block, two fortnightly ones (half a week each)
    assert m.session_periods == 8
    assert (m.late, m.saturday, m.saturday_afternoon) == (1, 1, 0)
    assert m.student_gaps == 0 and m.teacher_gaps == 0


def test_a_concrete_example_is_a_student_with_sessions(built: Built) -> None:
    atom = worst_atom(built.instance, list(built.current))
    assert atom in {s.id for s in built.instance.subgroups}  # group 11 is split: A or B


def test_worse_on_late_slots_or_saturday_is_flagged(built: Built) -> None:
    today = metrics(built.instance, list(built.current))
    assert worse_on_late_or_saturday(today, today) == []
    later = dataclasses.replace(today, late=today.late + 2, saturday_afternoon=1)
    assert [w.split(" :")[0] for w in worse_on_late_or_saturday(today, later)] == [
        "créneau tardif",
        "samedi après-midi",
    ]


def test_the_cli_writes_everything_to_its_folder(tmp_path: Path) -> None:
    assert main([str(SAMPLE), "--out", str(tmp_path), "--times", "1", "--workers", "1"]) == 0
    assert {p.name for p in tmp_path.iterdir()} == {
        "pseudonyms.json", "instance.json", "instance-prudent.json", "current.json",
        "results", "rapport-comparaison.md",
    }  # fmt: skip
    assert {p.name for p in (tmp_path / "results").iterdir()} == {"libre-1.json", "prudent-1.json"}
    report = (tmp_path / "rapport-comparaison.md").read_text("utf-8")
    assert "Séances exclues : 2 sur 10, soit 20.0%" in report
    assert "| Indicateur | EDT actuel | Libre 1 s | Prudent 1 s |" in report
    assert "### Créneaux tardifs et samedi" in report
    assert Day.SAT.value in report  # the example timetables
