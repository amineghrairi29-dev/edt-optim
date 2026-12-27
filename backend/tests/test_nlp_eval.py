"""The evaluation set and the score the rules must keep (nlp.eval)."""

import json

import pytest

from nlp.eval import (
    RULES_SCORE,
    Case,
    atoms,
    evaluate,
    expected_answers,
    judge,
    kind,
    load_cases,
    load_instance,
    model_reader,
    rules_reader,
    score,
)
from nlp.models import Interpretation, Question, QuestionCode
from nlp.names import NameIndex
from nlp.normalize import words
from nlp.providers import ProviderError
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
    known ids, days of the grid, and applies to the instance. All but those naming a teacher
    the sentence names in a way not recognized (a short surname alone, in Arabic): a model
    answer naming them is refused, as a guess."""
    results = evaluate(model_reader(expected_answers(cases, instance)), cases, instance)
    index = NameIndex(instance)
    refused = [r for r in results if r.outcome != "right"]
    assert all(r.outcome == "asked" for r in refused)
    for r in refused:
        mentions, _ = index.find(r.case.sentence, words(r.case.sentence))
        assert mentions == (), r.case.id
    assert len(refused) <= 4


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


def test_a_false_change_is_wrong_a_question_only_is_asked(
    cases: list[Case], instance: Instance
) -> None:
    case = next(c for c in cases if c.id == "fr-001")  # Haddouri (T2) absent Monday
    other = TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),))
    asked = Question(code=QuestionCode.NOT_UNDERSTOOD, about=case.sentence)
    assert judge(case, Interpretation(provider="ollama", changes=(other,)), instance) == "wrong"
    assert judge(case, Interpretation(provider="ollama", questions=(asked,)), instance) == "asked"
    assert judge(case, None, instance) == "none"
    assert kind(case) == "teacher_unavailable"
    assert kind(next(c for c in cases if c.expected.questions == ("unsupported",))).startswith(
        "question:unsupported"
    )


def test_model_readings_are_timed_and_provider_errors_counted(
    cases: list[Case], instance: Instance
) -> None:
    two = cases[:2]

    def down(case: Case, inst: Instance) -> Interpretation | None:
        raise ProviderError("ollama", "unreachable", "test")

    s = score(evaluate(down, two, instance))
    assert (s.errors, s.right, len(s.seconds)) == (2, 0, 2)
    # The rules alone: nothing is timed as a model's reading.
    assert score(evaluate(rules_reader, two, instance)).seconds == ()
