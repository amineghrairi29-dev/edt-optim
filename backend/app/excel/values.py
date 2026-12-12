"""Tolerant parsing of cell values typed by hand.

Each parser takes the raw value of a cell (``str``, ``int``, ``float``, ``bool``, ``time``,
``datetime`` or ``None`` as openpyxl returns it) and returns a clean value, or raises
``CellError`` with a code the interface translates. Business rules (positive capacity, id
pattern, references...) are not checked here: they stay on the solver models.
"""

import math
import re
import unicodedata
from datetime import datetime, time
from typing import Any

from solver.models import Day

CellValue = Any  # what openpyxl returns for a cell


class CellError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def is_blank(value: CellValue) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def text(value: CellValue) -> str:
    """A cell as text: numbers without a useless ``.0``, spaces trimmed and collapsed."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        value = value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, time):
        value = value.strftime("%H:%M")
    return " ".join(str(value).split())


_ARABIC_MARKS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ARABIC_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})  # noqa: RUF001


def fold(value: str) -> str:
    """Comparison key: lower case, no accent, no Arabic diacritic, no punctuation."""
    value = _ARABIC_MARKS.sub("", value).translate(_ARABIC_LETTERS)
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    kept = "".join(c for c in decomposed if not unicodedata.combining(c))
    kept = kept.replace("œ", "oe").replace("æ", "ae")
    return " ".join(re.sub(r"[^\w]+", " ", kept).split())


# --- days -------------------------------------------------------------------------------

DAY_NAMES_FR = {
    Day.MON: "Lundi",
    Day.TUE: "Mardi",
    Day.WED: "Mercredi",
    Day.THU: "Jeudi",
    Day.FRI: "Vendredi",
    Day.SAT: "Samedi",
    Day.SUN: "Dimanche",
}
_DAYS_AR = {
    Day.MON: "اثنين",
    Day.TUE: "ثلاثاء",
    Day.WED: "اربعاء",
    Day.THU: "خميس",
    Day.FRI: "جمعه",
    Day.SAT: "سبت",
    Day.SUN: "احد",
}


def _day_keys() -> dict[str, Day]:
    keys: dict[str, Day] = {}
    for day, name in DAY_NAMES_FR.items():
        folded = fold(name)
        keys[folded] = day
        keys[folded[:3]] = day  # lun, mar, mer...
        keys[fold(day.value)] = day  # mon, tue... (the Instance codes)
    for day, name in _DAYS_AR.items():
        keys[fold(name)] = day
        keys[fold("ال" + name)] = day
    return keys


_DAY_KEYS = _day_keys()


def day(value: CellValue) -> Day:
    """Lundi, lun, LUN., MON, الاثنين, الإثنين, اثنين, يوم الاثنين..."""
    key = fold(text(value))
    if key.startswith("يوم "):
        key = key[4:]
    found = _DAY_KEYS.get(key)
    if found is None:
        raise CellError("excel_invalid_day", f"unknown day '{text(value)}'")
    return found


# --- times ------------------------------------------------------------------------------

_TIME = re.compile(r"^(\d{1,2})\s*(?:[h:.]\s*(\d{2})?\s*(?:mn|min)?)?$")


def clock(value: CellValue) -> time:
    """8h30, 8H30, 08:30, 8:30, 8h, 8, 08.30, an Excel time cell or day fraction."""
    if isinstance(value, datetime):
        return value.time().replace(second=0, microsecond=0)
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 0 <= value < 1:  # fraction of a day, as Excel stores times
            minutes = round(value * 24 * 60)
            return time(minutes // 60 % 24, minutes % 60)
        if float(value).is_integer() and 0 <= value <= 23:
            return time(int(value), 0)
        raise CellError("excel_invalid_time", f"invalid time '{text(value)}'")
    match = _TIME.match(text(value).casefold())
    if match:
        hours, minutes = int(match.group(1)), int(match.group(2) or 0)
        if hours <= 23 and minutes <= 59:
            return time(hours, minutes)
    raise CellError("excel_invalid_time", f"invalid time '{text(value)}'")


def format_clock(value: time) -> str:
    return value.strftime("%H:%M")


# --- numbers and yes / no ---------------------------------------------------------------


def integer(value: CellValue) -> int:
    """22, 22.0, " 22 ". Range rules (positive...) stay on the models."""
    if isinstance(value, bool):
        raise CellError("excel_invalid_number", f"whole number expected, got '{text(value)}'")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    raw = text(value).replace(" ", "")
    if re.fullmatch(r"[+-]?\d+(?:[.,]0+)?", raw):
        return int(re.split(r"[.,]", raw)[0])
    raise CellError("excel_invalid_number", f"whole number expected, got '{text(value)}'")


_YES = {"oui", "o", "x", "1", "vrai", "true", "yes", "y", "نعم"}
_NO = {"non", "n", "0", "faux", "false", "no", "لا"}


def yes_no(value: CellValue) -> bool:
    if isinstance(value, bool):
        return value
    key = fold(text(value))
    if key in _YES:
        return True
    if key in _NO:
        return False
    raise CellError("excel_invalid_bool", f"Oui or Non expected, got '{text(value)}'")


# --- keys typed by hand -----------------------------------------------------------------


def identifier(value: CellValue) -> str:
    """An id as typed, trimmed (``12.0`` from a number cell becomes ``12``)."""
    return text(value)


def room_kind(value: CellValue) -> str:
    """Labo Info -> labo_info, Électronique -> electronique (the model's pattern)."""
    return fold(text(value)).replace(" ", "_")
