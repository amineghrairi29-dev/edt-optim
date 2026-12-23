"""Explicit conversion of documents written before sections existed."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from solver.cpsat import solve
from solver.legacy import legacy_groups, upgrade
from solver.models import Instance
from solver.verify import verify

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


def _old(name: str) -> dict[str, Any]:
    """A sample as it was written before sections: no sections, no section_id."""
    data: dict[str, Any] = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
    data.pop("sections")
    data["groups"] = [{k: v for k, v in g.items() if k != "section_id"} for g in data["groups"]]
    return data


def test_a_group_needs_a_section() -> None:
    with pytest.raises(ValidationError, match="section_id"):
        Instance.model_validate(_old("mini.json"))


def test_upgrade_gives_each_group_its_own_section() -> None:
    old = _old("mini.json")

    new, converted = upgrade(old)

    assert converted == ["G1", "G2"]
    assert legacy_groups(old) == ["G1", "G2"]  # the input is not changed
    assert new["sections"] == [{"id": "G1", "name": "Groupe 1"}, {"id": "G2", "name": "Groupe 2"}]
    assert [g["section_id"] for g in new["groups"]] == ["G1", "G2"]
    assert Instance.model_validate(new).groups[0].size == 22


def test_upgrade_matches_the_stored_samples() -> None:
    for name in ("mini.json", "s.json", "m.json"):
        stored = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
        new, _ = upgrade(_old(name))
        assert Instance.model_validate(new) == Instance.model_validate(stored), name


def test_upgrade_of_a_current_document_changes_nothing() -> None:
    stored = json.loads((SAMPLES / "mini.json").read_text(encoding="utf-8"))

    assert upgrade(stored) == (stored, [])


def test_upgrade_avoids_a_taken_section_id() -> None:
    old = _old("mini.json")
    old["sections"] = [{"id": "G1", "name": "Existing"}]
    old["groups"][1]["section_id"] = "G1"

    new, converted = upgrade(old)

    assert converted == ["G1"]
    assert new["groups"][0]["section_id"] == "G1-S2"
    Instance.model_validate(new)


def test_converted_instance_solves_like_before() -> None:
    new, _ = upgrade(_old("mini.json"))
    result = solve(Instance.model_validate(new), time_limit_s=10, seed=1, num_workers=1)

    assert result.status.has_solution


def test_nested_sample_solves_without_conversion() -> None:
    """mini-nested.json (used by the end-to-end tests): a section lecture, a split group."""
    stored = json.loads((SAMPLES / "mini-nested.json").read_text(encoding="utf-8"))
    assert upgrade(stored) == (stored, [])

    instance = Instance.model_validate(stored)
    result = solve(instance, time_limit_s=10, seed=1, num_workers=1)

    assert result.status.has_solution
    assert verify(instance, result.assignments) == []
