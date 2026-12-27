"""Names found in a sentence whatever the script, and replaced by ids (nlp.names).

Invented names only."""

from typing import Any

import pytest

from nlp.models import Candidate, QuestionCode
from nlp.names import NameIndex, pseudonymize
from nlp.normalize import words
from solver.models import Instance


@pytest.fixture
def instance(mini_data: dict[str, Any]) -> Instance:
    names = {"T1": "Selma Bou Zarnad", "T2": "Karim Haddouri", "T3": "Karim Ferjouli"}
    for teacher in mini_data["teachers"]:
        teacher["name"] = names[teacher["id"]]
    return Instance.model_validate(mini_data)


def find(instance: Instance, sentence: str) -> tuple[list[tuple[str, ...]], list[QuestionCode]]:
    mentions, questions = NameIndex(instance).find(sentence, words(sentence))
    return [tuple(c.id for c in m.candidates) for m in mentions], [q.code for q in questions]


@pytest.mark.parametrize(
    "sentence",
    [
        "Mme Selma Bou Zarnad est absente",
        "selma bou zarnad absente",
        "Mme Bou Zarnad absente",
        "الأستاذة بو زرناد غائبة",
        "T1 absente lundi",
        "si Zarnad ma tjich",
    ],
)
def test_a_teacher_by_name_part_of_it_script_or_id(instance: Instance, sentence: str) -> None:
    assert find(instance, sentence) == ([("T1",)], [])


def test_a_shared_first_name_is_a_question_with_the_candidates(instance: Instance) -> None:
    sentence = "Karim est absent lundi"
    _, questions = NameIndex(instance).find(sentence, words(sentence))
    assert [q.code for q in questions] == [QuestionCode.AMBIGUOUS_NAME]
    assert questions[0].about == "Karim"
    assert questions[0].candidates == (
        Candidate(id="T2", kind="teacher"),
        Candidate(id="T3", kind="teacher"),
    )
    assert find(instance, "Karim Ferjouli absent") == ([("T3",)], [])


def test_a_title_before_an_unknown_word_is_an_unknown_name(instance: Instance) -> None:
    assert find(instance, "M. Dupont est absent lundi") == ([], [QuestionCode.UNKNOWN_NAME])
    assert find(instance, "la salle Zeta est fermée") == ([], [QuestionCode.UNKNOWN_NAME])
    # Common words after a title are not names.
    assert find(instance, "le prof est absent lundi") == ([], [])


def test_rooms_by_their_whole_name_or_id(instance: Instance) -> None:
    assert find(instance, "la salle Labo info est en travaux") == ([("LAB",)], [])
    assert find(instance, "sans R1") == ([("R1",)], [])
    # Days and common words never match a name alone.
    assert find(instance, "lundi matin pas de cours") == ([], [])


def test_names_are_replaced_by_ids_and_nothing_else_changes(instance: Instance) -> None:
    sentence = "Mme Bou Zarnad ma tjich nhar el thnin, w Karim Haddouri 3andou congé."
    ws = words(sentence)
    mentions, questions = NameIndex(instance).find(sentence, ws)
    assert questions == ()
    assert pseudonymize(sentence, ws, mentions) == (
        "Mme T1 ma tjich nhar el thnin, w T2 3andou congé."
    )


def test_arabic_spellings_of_latin_names(instance: Instance) -> None:
    assert find(instance, "كريم حدوري غائب") == ([("T2",)], [])
    # A first letter like the Arabic prefix "and then" is kept: Ferjouli, after a title.
    assert find(instance, "الأستاذ فرجولي غائب") == ([("T3",)], [])
    # One short word in another script, without a title, may be an ordinary word: the
    # word for "attending" has the skeleton of Haddouri.
    assert find(instance, "لا يستطيع الحضور يوم الاثنين") == ([], [])
    assert find(instance, "Haddouri absent") == ([("T2",)], [])  # spelled as in the name


def test_a_surname_alone_in_arabic_when_its_skeleton_is_long(instance: Instance) -> None:
    # "Ferjouli" in Arabic starts with the letter of "and then": without it, the skeleton is
    # short, but the one that matches is long.
    assert find(instance, "فرجولي غائب يوم الخميس") == ([("T3",)], [])
    # "Haddouri" has three consonants, like ordinary Arabic words ("present"): alone, in
    # another script, it is no name; with a title it is.
    assert find(instance, "حدوري غائب يوم الخميس") == ([], [])
    assert find(instance, "الأستاذ حدوري غائب يوم الخميس") == ([("T2",)], [])
