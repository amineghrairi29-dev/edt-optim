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

MON, TUE, WED, THU, FRI = Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI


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
        "T2 absent lundi, mais pas le matin",  # "mais": not for the rules
        "T2 absent une semaine sur deux",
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
    ("sentence", "about"),
    [
        ("T2 absent le 12/03", "12/03"),
        ("T2 absent le 12/03/2027", "12/03/2027"),
        ("T2 absent le 3 avril", "3 avril"),
        ("T2 absent demain", "demain"),
        ("T2 absent la semaine prochaine", "semaine prochaine"),
        ("T2 absent lundi prochain", "lundi prochain"),
        ("T2 absent prochain lundi", "prochain lundi"),
        ("T2 غائب غدا", "غدا"),
        ("T2 ما يجيش الاثنين الجاي", "الاثنين الجاي"),
        ("T2 غائب يوم 15 مارس", "15 مارس"),
        ("T2 ma yjich ghodwa", "ghodwa"),
        ("T2 ma yjich nhar el thnin jey", "thnin jey"),
        ("salle R1 fermée demain", "demain"),
    ],
)
def test_a_precise_date_is_said_unhandled(instance: Instance, sentence: str, about: str) -> None:
    # Only the typical week: a question, never a change, and never for a model to guess.
    result = read(sentence, instance, "scenario")
    assert result is not None and result.provider == "rules" and result.changes == ()
    assert [(q.code, q.about) for q in result.questions] == [(QuestionCode.ONE_OFF_DATE, about)]


def test_a_date_question_names_the_teacher_for_the_form(instance: Instance) -> None:
    result = read("Enseignant Maths absent demain", instance, "unavailability")
    assert result is not None
    assert [c.id for c in result.questions[0].candidates] == ["T2"]


@pytest.mark.parametrize(
    "sentence",
    [
        "T2 jeya nhar el thnin",  # "she comes on Monday": "coming" before a day is no date
        "pas de cours lundi la dernière séance",
        "T2 absent lundi 14h",
    ],
)
def test_coming_and_hours_are_no_date(instance: Instance, sentence: str) -> None:
    result = read(sentence, instance, "scenario")
    assert result is None or all(q.code != QuestionCode.ONE_OFF_DATE for q in result.questions)


OTHERS = (MON, TUE, WED, THU, FRI)


@pytest.mark.parametrize(
    ("sentence", "kept"),
    [
        ("Enseignant Maths y9ra ken nhar ethleth", TUE),
        ("Enseignant Maths يقري كان نهار الثلاثاء", TUE),
        ("Enseignant Maths n'enseigne que le mardi", TUE),
        ("Enseignant Maths enseigne seulement le mardi", TUE),
        ("Enseignant Maths disponible uniquement le mardi", TUE),
        ("Enseignant Maths يدرس يوم الثلاثاء فقط", TUE),
        ("Enseignant Maths يقري نهار الثلاثاء برك", TUE),
        ("Enseignant Maths t9ra nhar ethleth bark", TUE),
        ("Enseignant Maths ma yji ken nhar ethleth", TUE),
    ],
)
def test_only_some_days_is_unavailable_the_others(
    instance: Instance, sentence: str, kept: Day
) -> None:
    expected = slots(*((d, None) for d in OTHERS if d != kept))
    assert changes(instance, sentence) == (TeacherUnavailable(teacher_id="T2", slots=expected),)


def test_only_some_hours_is_unavailable_the_rest_of_the_grid(instance: Instance) -> None:
    # Available Monday morning only: Monday afternoon and every other day are taken out.
    assert changes(instance, "T2 disponible seulement lundi matin") == (
        TeacherUnavailable(
            teacher_id="T2",
            slots=slots((MON, 2), (MON, 3), (TUE, None), (WED, None), (THU, None), (FRI, None)),
        ),
    )
    # A time with no day: every day.
    assert changes(instance, "T2 vient uniquement l'après-midi") == (
        TeacherUnavailable(
            teacher_id="T2", slots=tuple(DaySlot(day=d, period=p) for d in OTHERS for p in (0, 1))
        ),
    )


def test_only_with_a_wish_is_avoided(instance: Instance) -> None:
    assert changes(instance, "T2 préfère venir seulement le lundi et le mardi") == (
        TeacherAvoid(teacher_id="T2", slots=slots((WED, None), (THU, None), (FRI, None))),
    )


@pytest.mark.parametrize(
    ("sentence", "code"),
    [
        # "Absent only on Monday": the opposite of "teaches only on Monday". The admin says.
        ("T2 absent seulement le lundi", QuestionCode.NOT_UNDERSTOOD),
        ("T2 ما يقريش كان نهار الاثنين", QuestionCode.NOT_UNDERSTOOD),
        ("salle R1 seulement le lundi", QuestionCode.NOT_UNDERSTOOD),
        ("seulement le lundi", QuestionCode.NOT_UNDERSTOOD),  # nobody
        ("T2 seulement", QuestionCode.NOT_UNDERSTOOD),  # no day
        ("T2 disponible seulement tous les jours", QuestionCode.NOT_UNDERSTOOD),  # no change
        ("T2 disponible seulement samedi", QuestionCode.DAY_NOT_IN_GRID),
    ],
)
def test_only_otherwise_is_a_question(
    instance: Instance, sentence: str, code: QuestionCode
) -> None:
    assert questions(instance, sentence) == [code]


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("T2 absent toute la semaine sauf lundi", slots(*((d, None) for d in OTHERS[1:]))),
        ("T2 absent sauf le lundi et le mardi", slots((WED, None), (THU, None), (FRI, None))),
        ("T2 غائب كل الأسبوع ما عدا الاثنين", slots(*((d, None) for d in OTHERS[1:]))),
        ("T2 ما يجيش كل نهار إلا الاثنين", slots(*((d, None) for d in OTHERS[1:]))),
        ("T2 ma yjich kol nhar ella nhar el thnin", slots(*((d, None) for d in OTHERS[1:]))),
        # Before "sauf", the days said; after it, the slots taken out of them.
        ("T2 absent lundi et mardi sauf le matin", slots((MON, 2), (MON, 3), (TUE, 2), (TUE, 3))),
    ],
)
def test_except_takes_slots_out(
    instance: Instance, sentence: str, expected: tuple[DaySlot, ...]
) -> None:
    assert changes(instance, sentence) == (TeacherUnavailable(teacher_id="T2", slots=expected),)


def test_except_with_a_wish_is_avoided(instance: Instance) -> None:
    assert changes(instance, "T2 préfère éviter tous les jours sauf le mercredi") == (
        TeacherAvoid(
            teacher_id="T2", slots=slots((MON, None), (TUE, None), (THU, None), (FRI, None))
        ),
    )


@pytest.mark.parametrize(
    "sentence",
    [
        "T2 absent sauf",  # nothing after
        "salle R1 fermée sauf lundi",
        "absent toute la semaine sauf lundi",  # nobody
        "T2 tous les jours sauf lundi",  # no intent
        "T2 absent lundi sauf lundi",  # nothing left
    ],
)
def test_except_otherwise_is_a_question(instance: Instance, sentence: str) -> None:
    assert questions(instance, sentence) == [QuestionCode.NOT_UNDERSTOOD]


@pytest.mark.parametrize(
    "sentence",
    [
        "T2 absent lundi ou mardi",
        "T2 ou Enseignant Gestion absent lundi",
        "T2 غائب الاثنين او الثلاثاء",
        "T2 ما يجيش الاثنين ولا الثلاثاء",
        "T2 ma yjich el thnin walla ethleth",
    ],
)
def test_a_choice_is_asked_never_guessed(instance: Instance, sentence: str) -> None:
    # Only the admin knows which: a question from the rules, no model.
    assert questions(instance, sentence) == [QuestionCode.NOT_UNDERSTOOD]


def test_que_without_ne_is_no_only(instance: Instance) -> None:
    # "Je veux que T2 soit absent lundi": "que" is "that" here.
    assert changes(instance, "je veux que T2 soit absent lundi") == (
        TeacherUnavailable(teacher_id="T2", slots=slots((MON, None))),
    )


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
