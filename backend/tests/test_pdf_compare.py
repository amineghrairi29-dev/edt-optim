"""Diagnosis, scenarios and comparison report (pdf_extract.compare, .cli), on the sample."""

import dataclasses
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from pdf_extract.anonymize import Pseudonyms
from pdf_extract.build import Built, build
from pdf_extract.cli import main
from pdf_extract.compare import (
    Run,
    prudent,
    seeds_table,
    spread,
    weights_table,
    worse_on_late_or_saturday,
    worst_atom,
)
from pdf_extract.extract import extract
from solver.metrics import metrics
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
    # The criteria recount the same sessions independently.
    assert (m.late_slot, m.saturday_periods) == (m.late, m.saturday)
    added = m.late * built.instance.weights.late_slot + m.saturday * built.instance.weights.saturday
    assert m.score_base == m.score - added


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


def test_spread_is_mean_min_and_max() -> None:
    assert spread([1.0, 2.0, 6.0], ".1f") == "3.0 [1.0 - 6.0]"
    assert spread([0.1, 0.3], ".0%") == "20% [10% - 30%]"


def test_tables_over_several_runs(built: Built) -> None:
    today = metrics(built.instance, list(built.current))
    runs = [Run(today, 0.1), Run(dataclasses.replace(today, late=today.late + 2), 0.3)]
    seeded = seeds_table({"Libre 1 s": runs, "Prudent 1 s": runs[:1]}).splitlines()
    assert seeded[0] == "| Indicateur | Libre 1 s | Prudent 1 s |"
    assert "| Écart à la borne | 20% [10% - 30%] | 10% [10% - 10%] |" in seeded
    late = next(
        line for line in seeded if line.startswith("| Périodes de séance en créneau tardif")
    )
    assert f"{today.late + 1:.1f} [{today.late:.1f} - {today.late + 2:.1f}]" in late
    weighed = weights_table({"1 / 1": runs}).splitlines()
    assert weighed[0].startswith("| Poids | Tardif | Samedi |")
    assert weighed[2].startswith(f"| 1 / 1 | {today.late + 1:.1f} [")
    assert weighed[2].endswith("| 20% [10% - 30%] |")


def test_the_cli_writes_everything_to_its_folder(tmp_path: Path) -> None:
    args = [str(SAMPLE), "--out", str(tmp_path), "--times", "1", "--workers", "1"]
    assert main([*args, "--seeds", "0", "1", "--weights", "1:1", "2:1"]) == 0
    assert {p.name for p in tmp_path.iterdir()} == {
        "pseudonyms.json", "instance.json", "instance-prudent.json", "current.json",
        "results", "rapport-comparaison.md",
    }  # fmt: skip
    # The instance's own weights (1 / 1) are the Libre runs: no separate solve.
    assert {p.name for p in (tmp_path / "results").iterdir()} == {
        "libre-1-s0.json", "libre-1-s1.json", "prudent-1-s0.json", "prudent-1-s1.json",
        "libre-1-w2-1-s0.json", "libre-1-w2-1-s1.json",
    }  # fmt: skip
    report = (tmp_path / "rapport-comparaison.md").read_text("utf-8")
    assert "Séances exclues : 2 sur 10, soit 20.0%" in report
    assert "| Indicateur | EDT actuel | Libre 1 s | Prudent 1 s |" in report
    assert "### Créneaux tardifs et samedi" in report
    assert Day.SAT.value in report  # the example timetables
    assert "## 6. Stabilité : 2 graines de solveur" in report
    assert "| Indicateur | Libre 1 s | Prudent 1 s |" in report
    assert "| 1 / 1 |" in report and "| 2 / 1 |" in report
    # One seed: no stability section, and saved results are reused.
    assert main([*args, "--seeds", "0", "--reuse"]) == 0
    assert "## 6." not in (tmp_path / "rapport-comparaison.md").read_text("utf-8")
