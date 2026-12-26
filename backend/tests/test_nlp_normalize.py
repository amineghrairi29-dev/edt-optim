"""One spelling for French, Arabic and darija (nlp.normalize)."""

import pytest

from nlp.normalize import normalize, skeleton, words


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Après-midi", "apres midi"),
        ("jusqu'à 10h", "jusqu a 10h"),
        ("L'ENSEIGNANT", "l enseignant"),
        ("الأستاذة غائبة يوم الإثنين", "الاستاذه غايبه يوم الاثنين"),
        ("مُدَرِّسٌ", "مدرس"),  # tashkeel
        ("الجمعـــة", "الجمعه"),  # tatweel, ta marbuta
        ("٣ حصص", "3 حصص"),  # Arabic-Indic digits
    ],
)
def test_one_spelling(typed: str, expected: str) -> None:
    assert normalize(typed) == expected


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        # A digit inside a word is a letter: 3 is ain, 9 qaf, 7 ha, 5 kha.
        ("ba3d", "baعd"),
        ("9bal", "قbal"),
        ("l3chiya", "lعchiya"),
        ("7atta", "حatta"),
        ("5mis", "خmis"),
        # Followed by h, ':' or another digit, or after a digit: an hour, a number.
        ("ba3d 9h", "baعd 9h"),
        ("3h", "3h"),
        ("Ba3d 3h", "baعd 3h"),
        ("9:30", "9:30"),
        ("14h30", "14h30"),
        ("8h", "8h"),
        ("10", "10"),
        ("93", "93"),
        ("3 seances", "3 seances"),  # alone: a number
        ("9bal 10h", "قbal 10h"),
        ("mel 8h30 l 9:30", "mel 8h30 l 9:30"),
    ],
)
def test_darija_digits_are_letters_inside_words_and_hours_elsewhere(
    typed: str, expected: str
) -> None:
    assert normalize(typed) == expected


def test_words_keep_their_place_in_the_sentence() -> None:
    sentence = "M. Ben-Salah, absent"
    found = words(sentence)
    assert [w.text for w in found] == ["m", "ben", "salah", "absent"]
    assert sentence[found[1].start : found[1].end] == "Ben-Salah,"
    assert sentence[found[3].start : found[3].end] == "absent"


def test_a_name_has_one_skeleton_across_scripts() -> None:
    assert [skeleton(w) for w in normalize("Ben Salah").split()] == ["bn", "slh"]
    assert [skeleton(w) for w in normalize("بن صالح").split()] == ["bn", "slh"]
    assert skeleton(normalize("Chaabane")) == skeleton(normalize("شعبان")) == "shbn"
    assert skeleton(normalize("Mohamed")) == skeleton(normalize("محمد")) == "mhmd"


def test_double_letters_and_the_feminine_ending_are_unwritten() -> None:
    assert skeleton(normalize("Haddouri")) == skeleton(normalize("حدوري")) == "hdr"
    assert skeleton(normalize("Hela")) == skeleton(normalize("هالة")) == "hl"
    assert skeleton(normalize("Abdallah")) == skeleton(normalize("عبدالله")) == "bdlh"
