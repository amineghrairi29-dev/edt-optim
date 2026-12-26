"""The evaluation set and the score the rules must keep (nlp.eval)."""

import json

import pytest

from nlp.eval import (
    RULES_SCORE,
    Case,
    atoms,
    evaluate,
    expected_answers,
    load_cases,
    load_instance,
    model_reader,
    rules_reader,
    score,
)
from solver.models import Day, Instance
from solver.scenario import CloseSlot, DaySlot, TeacherUnavailable


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return load_cases()


@pytest.fixture(scope="module")
def instance() -> Instance:
    return load_instance()


def test_the_set_covers_every_language_and_both_pages(cases: list[Case]) -> None:
    assert len(cases) >= 100
    assert len({c.id for c in cases}) == len(cases)
    langs = {c.lang for c in cases}
    assert langs == {"fr", "ar", "darija-ar", "darija-latn"}
    assert {c.target for c in cases} == {"scenario", "unavailability"}
    # The darija hours: digits before h or ':' stay digits.
    sentences = " ".join(c.sentence for c in cases)
    for hour in ("ba3d 9h", "ba3d 3h", "9:30", "9bal 10h"):
        assert hour in sentences


def test_every_expected_answer_passes_the_model_checks(
    cases: list[Case], instance: Instance
) -> None:
    """A fake model giving the expected answers scores them all: each expectation names
    known ids, days of the grid, and applies to the instance."""
    s = score(evaluate(model_reader(expected_answers(cases, instance)), cases, instance))
    assert (s.right, s.wrong) == (s.total, 0)


def test_the_rules_keep_their_recorded_score(cases: list[Case], instance: Instance) -> None:
    recorded = json.loads(RULES_SCORE.read_text(encoding="utf-8"))
    got = score(evaluate(rules_reader, cases, instance)).as_json()
    assert got == recorded, (
        f"rules score {got}, recorded {recorded}: if the rules got better, write the new "
        f"score in data/nlp/rules-score.json (python -m nlp.eval --show wrong lists the cases)"
    )


def test_the_same_slots_said_two_ways_are_the_same(instance: Instance) -> None:
    whole = TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),))
    periods = TeacherUnavailable(
        teacher_id="T1", slots=tuple(DaySlot(day=Day.MON, period=p) for p in range(4))
    )
    assert atoms([whole], instance) == atoms([periods], instance)
    closed = [CloseSlot(slot=DaySlot(day=Day.MON, period=p)) for p in range(4)]
    assert atoms([CloseSlot(slot=DaySlot(day=Day.MON))], instance) == atoms(closed, instance)
    assert atoms([whole], instance) != atoms(closed, instance)
