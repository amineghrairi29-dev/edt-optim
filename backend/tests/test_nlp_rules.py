"""Sentences read without a model (nlp.rules), on mini-nested.json.

Grid: MON-FRI, periods 0 (08:30) 1 (10:15) | break | 2 (13:00) 3 (14:45).
Teachers: T1 "Enseignant Gestion", T2 "Enseignant Maths"; rooms AMPHI, R1, R2, LAB."""

import json
from typing import Any

import pytest

from nlp.models import Interpretation, QuestionCode
from nlp.rules import read
from solver.models import Day, Instance
from solver.scenario import (
    CloseSlot,
    DaySlot,
    OpenSlot,
    RemoveRoom,
    TeacherAvoid,
    TeacherUnavailable,
)
from tests.conftest import SAMPLES_DIR

MON, TUE, WED, FRI = Day.MON, Day.TUE, Day.WED, Day.FRI


@pytest.fixture(scope="module")
def instance() -> Instance:
    data: dict[str, Any] = json.loads(
        (SAMPLES_DIR / "mini-nested.json").read_text(encoding="utf-8")
    )
    return Instance.model_validate(data)


def slots(*pairs: tuple[Day, int | None]) -> tuple[DaySlot, ...]:
    return tuple(DaySlot(day=d, period=p) for d, p in pairs)


def changes(instance: Instance, sentence: str, target: str = "scenario") -> tuple[Any, ...]:
    result = read(sentence, instance, target)  # type: ignore[arg-type]
    assert isinstance(result, Interpretation), sentence
    assert result.questions == (), result.questions
    assert result.provider == "rules"
    return result.changes


def questions(instance: Instance, sentence: str) -> list[QuestionCode]:
    result = read(sentence, instance, "scenario")
    assert result is not None and result.changes == ()
    return [q.code for q in result.questions]


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        (
            "Enseignant Maths indisponible lundi matin et mardi",
            slots((MON, 0), (MON, 1), (TUE, None)),
        ),
        (
            "Enseignant Maths absent lundi et mardi matin",
            slots((MON, 0), (MON, 1), (TUE, 0), (TUE, 1)),
        ),
        ("Le matin, lundi : T2 absent", slots((MON, 0), (MON, 1))),
        ("T2 en congé mercredi après-midi", slots((WED, 2), (WED, 3))),
        ("T2 indisponible vendredi après 13h", slots((FRI, 2), (FRI, 3))),
        (
            "T2 indisponible lundi avant 10h",
            slots(
                (MON, 0),
            ),
        ),
        (
            "T2 absent lundi de 8h30 à 10h",
            slots(
                (MON, 0),
            ),
        ),
        (
            "T2 absent mardi la deuxième séance",
            slots(
                (TUE, 1),
            ),
        ),
        (
            "T2 absent mardi dernière séance",
            slots(
                (TUE, 3),
            ),
        ),
        (
            "T2 absent tous les jours l'après-midi",
            tuple(DaySlot(day=d, period=p) for d in (MON, TUE, WED, Day.THU, FRI) for p in (2, 3)),
        ),
        ("الأستاذ T2 غائب يوم الاثنين صباحا", slots((MON, 0), (MON, 1))),
        ("T2 غير متاح الثلاثاء بعد الظهر", slots((TUE, 2), (TUE, 3))),
    ],
)
def test_a_teacher_unavailable(
    instance: Instance, sentence: str, expected: tuple[DaySlot, ...]
) -> None:
    assert changes(instance, sentence) == (TeacherUnavailable(teacher_id="T2", slots=expected),)


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Enseignant Gestion ma ynajjemch nhar el thnin ba3d 2h", slots((MON, 2), (MON, 3))),
        (
            "Enseignant Gestion ma yjich ba3d 3h nhar ethleth",
            slots(
                (TUE, 3),
            ),
        ),
        (
            "Enseignant Gestion msafer el arb3a",
            slots(
                (WED, None),
            ),
        ),
        ("Enseignant Gestion ghayeb el jom3a 3chiya", slots((FRI, 2), (FRI, 3))),
        (
            "Enseignant Gestion ma yjich nhar thnin 9bal 10h",
            slots(
                (MON, 0),
            ),
        ),
    ],
)
def test_darija_in_latin_letters_hours_stay_hours(
    instance: Instance, sentence: str, expected: tuple[DaySlot, ...]
) -> None:
    assert changes(instance, sentence) == (TeacherUnavailable(teacher_id="T1", slots=expected),)


def test_would_rather_not_is_a_wish_not_an_unavailability(instance: Instance) -> None:
    assert changes(instance, "T1 préfère ne pas venir le vendredi après-midi") == (
        TeacherAvoid(teacher_id="T1", slots=slots((FRI, 2), (FRI, 3))),
    )
    assert changes(instance, "T1 ma y7ebch el sbe7 nhar el thnin") == (
        TeacherAvoid(teacher_id="T1", slots=slots((MON, 0), (MON, 1))),
    )


def test_two_teachers_get_one_change_each(instance: Instance) -> None:
    assert changes(instance, "T1 et T2 absents jeudi matin") == (
        TeacherUnavailable(teacher_id="T1", slots=slots((Day.THU, 0), (Day.THU, 1))),
        TeacherUnavailable(teacher_id="T2", slots=slots((Day.THU, 0), (Day.THU, 1))),
    )


def test_closing_and_opening_slots(instance: Instance) -> None:
    assert changes(instance, "Pas de cours mercredi après-midi") == (
        CloseSlot(slot=DaySlot(day=WED, period=2)),
        CloseSlot(slot=DaySlot(day=WED, period=3)),
    )
    assert changes(instance, "vendredi fermé") == (CloseSlot(slot=DaySlot(day=FRI)),)
    assert changes(instance, "ouvrir le samedi matin") == (
        OpenSlot(slot=DaySlot(day=Day.SAT, period=0)),
        OpenSlot(slot=DaySlot(day=Day.SAT, period=1)),
    )


def test_a_room_out_of_service(instance: Instance) -> None:
    assert changes(instance, "La salle R2 est en travaux") == (RemoveRoom(room_id="R2"),)
    assert changes(instance, "sans le Labo info") == (RemoveRoom(room_id="LAB"),)
    # A room closed some days only is no change the scenarios have.
    assert questions(instance, "Labo info fermé le lundi") == [QuestionCode.UNSUPPORTED]


def test_names_and_days_come_back_as_questions(instance: Instance) -> None:
    assert questions(instance, "M. Dupont est absent lundi") == [QuestionCode.UNKNOWN_NAME]
    assert questions(instance, "T2 absent samedi") == [QuestionCode.DAY_NOT_IN_GRID]


@pytest.mark.parametrize(
    "sentence",
    [
        "T2 absent lundi ou mardi",  # a choice: not for the rules
        "T2 absent toute la semaine sauf lundi",
        "T2 absent le 12/03",
        "T2 absent demain",
        "T2 absent",  # no day
        "lundi matin",  # nothing to do
        "T2 absent et fermé lundi",  # two intents
        "T2 fermé lundi",  # a teacher closed?
        "absent lundi",  # nobody
        "Enseignant absent lundi",  # a title, no name
        "bonjour",
        "",
    ],
)
def test_other_shapes_go_to_the_next_provider(instance: Instance, sentence: str) -> None:
    assert read(sentence, instance, "scenario") is None


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Enseignant Maths ما يقريش نهار الاثنين", slots((MON, None))),
        ("Enseignant Maths ما يقراش الثلاثاء الصباح", slots((TUE, 0), (TUE, 1))),
        ("Enseignant Maths ما يدرّسش يوم الأربعاء", slots((WED, None))),
        ("Enseignant Maths لا يدرّس يوم الخميس", slots((Day.THU, None))),
        ("Enseignant Maths ma y9rich nhar el thnin", slots((MON, None))),
        ("Enseignant Maths may9rich el jom3a ba3d 13h", slots((FRI, 2), (FRI, 3))),
        ("Enseignant Maths ma ydarrech nhar ethleth 9bal 10h", slots((TUE, 0))),
        ("Enseignant Maths n'enseigne pas le lundi", slots((MON, None))),
    ],
)
def test_not_teaching_is_unavailable(
    instance: Instance, sentence: str, expected: tuple[DaySlot, ...]
) -> None:
    assert changes(instance, sentence) == (TeacherUnavailable(teacher_id="T2", slots=expected),)


@pytest.mark.parametrize(
    "sentence",
    [
        "Enseignant Maths y9ra ken nhar ethleth",
        "Enseignant Maths يقري كان نهار الثلاثاء",
        "Enseignant Maths n'enseigne que le mardi",
        "Enseignant Maths enseigne seulement le mardi",
    ],
)
def test_teaching_only_on_a_day_is_for_a_model(instance: Instance, sentence: str) -> None:
    # "Only Tuesday": the rules never turn it into "unavailable on Tuesday".
    assert read(sentence, instance, "scenario") is None


def test_the_teachers_page_takes_teacher_changes_only(instance: Instance) -> None:
    assert changes(instance, "T2 absent lundi", target="unavailability") == (
        TeacherUnavailable(
            teacher_id="T2",
            slots=slots(
                (MON, None),
            ),
        ),
    )
    result = read("vendredi fermé", instance, "unavailability")
    assert result is not None and result.changes == ()
    assert [q.code for q in result.questions] == [QuestionCode.UNSUPPORTED]
