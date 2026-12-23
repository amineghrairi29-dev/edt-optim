import json
from pathlib import Path
from typing import Any

import pytest

from solver.cli import EXIT_INPUT, EXIT_NO_SOLUTION, EXIT_OK, main
from solver.render import gap_pct
from solver.result import SolveResult
from tests.conftest import SAMPLES_DIR

MINI = SAMPLES_DIR / "mini.json"


def _write(tmp_path: Path, data: dict[str, Any]) -> Path:
    path = tmp_path / "instance.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_solves_mini_and_writes_result(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / "out" / "result.json"

    code = main([str(MINI), "--time-limit", "10", "--output", str(output)])

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "status      OPTIMAL" in out
    assert "| TOTAL " in out
    assert "G1 - Groupe 1, 22 students" in out
    assert "verify: OK (0 violation)" in out
    result = SolveResult.model_validate_json(output.read_text(encoding="utf-8"))
    assert len(result.assignments) == 10


@pytest.mark.parametrize(
    ("view", "expected"),
    [("teacher", "T3 - Enseignant Informatique"), ("room", "LAB - Labo info, lab_info")],
)
def test_views(view: str, expected: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(MINI), "--time-limit", "10", "--view", view]) == EXIT_OK
    assert expected in capsys.readouterr().out


def test_double_session_is_shown_on_both_periods(
    tmp_path: Path, mini_data: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    # Keep only L3 (INFO, double session in the lab): its two periods appear in G1's table.
    mini_data["lessons"] = [ls for ls in mini_data["lessons"] if ls["id"] == "L3"]

    assert main([str(_write(tmp_path, mini_data)), "--time-limit", "10"]) == EXIT_OK

    out = capsys.readouterr().out
    assert out.count("INFO TD T3 @LAB") == 1
    assert '| "' in out


def test_invalid_instance(tmp_path: Path, mini_data: dict[str, Any]) -> None:
    mini_data["lessons"][0]["teacher_id"] = "T99"

    assert main([str(_write(tmp_path, mini_data))]) == EXIT_INPUT


def test_missing_file(tmp_path: Path) -> None:
    assert main([str(tmp_path / "nope.json")]) == EXIT_INPUT


def test_infeasible_instance(tmp_path: Path, mini_data: dict[str, Any]) -> None:
    mini_data["lessons"][0]["sessions_per_week"] = 5  # T1 is off on Friday: 4 days only

    assert main([str(_write(tmp_path, mini_data)), "--time-limit", "10"]) == EXIT_NO_SOLUTION


def test_gap_of_zero_objective_is_zero() -> None:
    assert gap_pct(0, 0) == 0.0
    assert gap_pct(200, 150) == 25.0


@pytest.mark.parametrize("mode", ["auto", "two_phase", "direct"])
def test_mode_option(mode: str, capsys: pytest.CaptureFixture[str]) -> None:
    code = main([str(MINI), "--time-limit", "10", "--mode", mode])

    out = capsys.readouterr().out
    assert code == EXIT_OK
    used = "direct" if mode == "direct" else "two_phase"
    assert f"mode        {used}\n" in out
