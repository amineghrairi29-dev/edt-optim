from datetime import datetime, time
from typing import Any

import pytest

from app.excel import values as vals
from solver.models import Day


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("lundi", Day.MON),
        ("Lundi", Day.MON),
        ("  LUNDI ", Day.MON),
        ("Lun", Day.MON),
        ("lun.", Day.MON),
        ("MON", Day.MON),
        ("mardi", Day.TUE),
        ("Mercredi", Day.WED),
        ("Mer", Day.WED),
        ("jeudi", Day.THU),
        ("Vendredi", Day.FRI),
        ("sam", Day.SAT),
        ("Dimanche", Day.SUN),
        ("الاثنين", Day.MON),
        ("الإثنين", Day.MON),
        ("اثنين", Day.MON),
        ("يوم الاثنين", Day.MON),
        ("الثلاثاء", Day.TUE),
        ("الأربعاء", Day.WED),
        ("الخميس", Day.THU),
        ("الجمعة", Day.FRI),
        ("جمعة", Day.FRI),
        ("السبت", Day.SAT),
        ("الأحد", Day.SUN),
        ("الأَحَد", Day.SUN),  # with diacritics
    ],
)
def test_days_in_french_or_arabic(raw: str, expected: Day) -> None:
    assert vals.day(raw) is expected


@pytest.mark.parametrize("raw", ["lundy", "L", "", 3, "الاثن"])
def test_unknown_day(raw: Any) -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.day(raw)
    assert exc.value.code == "excel_invalid_day"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8h30", time(8, 30)),
        ("8H30", time(8, 30)),
        ("08:30", time(8, 30)),
        ("8:30", time(8, 30)),
        (" 8 h 30 ", time(8, 30)),
        ("8h", time(8, 0)),
        ("14h05", time(14, 5)),
        ("08.30", time(8, 30)),
        ("8h30mn", time(8, 30)),
        (8, time(8, 0)),
        (time(10, 15), time(10, 15)),
        (time(10, 15, 30), time(10, 15)),
        (datetime(1899, 12, 30, 13, 0), time(13, 0)),
        (0.5, time(12, 0)),  # Excel stores times as day fractions
        (0.354166666, time(8, 30)),
    ],
)
def test_times(raw: Any, expected: time) -> None:
    assert vals.clock(raw) == expected


@pytest.mark.parametrize("raw", ["25h", "8h75", "huit heures", "", 30, True])
def test_invalid_time(raw: Any) -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.clock(raw)
    assert exc.value.code == "excel_invalid_time"


@pytest.mark.parametrize(
    ("raw", "expected"), [(22, 22), (22.0, 22), (" 22 ", 22), ("22,0", 22), ("-1", -1)]
)
def test_integers(raw: Any, expected: int) -> None:
    assert vals.integer(raw) == expected


@pytest.mark.parametrize("raw", [22.5, "vingt", "2 2a", True])
def test_invalid_integer(raw: Any) -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.integer(raw)
    assert exc.value.code == "excel_invalid_number"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        *[("Oui", True), ("o", True), ("X", True), (1, True), (True, True), ("نعم", True)],
        *[("non", False), ("N", False), (0, False), (False, False), ("لا", False)],
    ],
)
def test_yes_no(raw: Any, expected: bool) -> None:
    assert vals.yes_no(raw) is expected


def test_invalid_yes_no() -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.yes_no("peut-être")
    assert exc.value.code == "excel_invalid_bool"


def test_text_and_keys() -> None:
    assert vals.text(None) == ""
    assert vals.text(12.0) == "12"
    assert vals.text("  Mme   Ben  Salah ") == "Mme Ben Salah"
    assert vals.identifier(7) == "7"
    assert vals.room_kind("Labo Info") == "labo_info"
    assert vals.room_kind(" Électronique ") == "electronique"
    assert vals.room_kind("lab-info") == "lab_info"
    assert vals.is_blank("   ") and vals.is_blank(None) and not vals.is_blank(0)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (2, (2, 0)),
        (2.0, (2, 0)),
        ("3", (3, 0)),
        ("Q", (0, 1)),
        ("q", (0, 1)),
        ("1+Q", (1, 1)),
        (" 1 + q ", (1, 1)),
        ("2Q", (0, 2)),
        ("1+2Q", (1, 2)),
    ],
)
def test_rhythm(raw: Any, expected: tuple[int, int]) -> None:
    assert vals.rhythm(raw) == expected
    assert vals.rhythm(vals.format_rhythm(*expected)) == expected


@pytest.mark.parametrize("raw", ["deux", "1+", "Q+1", "+Q", "1Q2", True])
def test_invalid_rhythm(raw: Any) -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.rhythm(raw)
    assert exc.value.code == "excel_invalid_rhythm"


def test_format_rhythm_keeps_a_plain_number_without_q() -> None:
    assert [vals.format_rhythm(*r) for r in [(2, 0), (0, 1), (1, 1), (0, 2)]] == [
        2,
        "Q",
        "1+Q",
        "2Q",
    ]


@pytest.mark.parametrize(
    ("raw", "expected"), [(42, 42.0), (10.5, 10.5), ("10,5", 10.5), ("31.5 h", 31.5)]
)
def test_hours(raw: Any, expected: float) -> None:
    assert vals.hours(raw) == expected


@pytest.mark.parametrize("raw", ["beaucoup", "10,5,0", True])
def test_invalid_hours(raw: Any) -> None:
    with pytest.raises(vals.CellError) as exc:
        vals.hours(raw)
    assert exc.value.code == "excel_invalid_hours"
