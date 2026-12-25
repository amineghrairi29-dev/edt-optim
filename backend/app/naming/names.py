"""One group name: its normalised spelling, its comparison key, its parts."""

import re
import unicodedata
from dataclasses import dataclass

_PUNCTUATION = re.compile(r"[.\-_/]+")
_BOUNDARY = re.compile(r"(?<=\d)(?=[^\W\d])|(?<=[^\W\d])(?=\d)")
_SPACES = re.compile(r"\s+")
# Level (one digit), track (letters, maybe several words), number (one or two digits).
_PARTS = re.compile(r"^(\d) ([^\W\d]+(?: [^\W\d]+)*?)(?: (\d{1,2}))?$")


def spelling(name: str) -> str:
    """``" 1Fin-24 "`` -> ``"1 Fin 24"``: compatibility forms, Arabic-Indic digits, punctuation
    as a space, a space between digits and letters, single spaces. Case is kept."""
    text = unicodedata.normalize("NFKC", name)
    text = "".join(
        str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text
    )
    text = _PUNCTUATION.sub(" ", text)
    text = _BOUNDARY.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def key(name: str) -> str:
    """What two spellings of one name share: the spelling, without case or accents."""
    decomposed = unicodedata.normalize("NFD", spelling(name).casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@dataclass(frozen=True)
class Parts:
    """``1 Fin 24`` -> level 1, track ``fin``, number ``24`` (the track as a key)."""

    level: int
    track: str
    number: str | None

    @property
    def cohort(self) -> str | None:
        """First digit of a two-digit number: ``1 Fin 24`` is in the cohort ``2``."""
        return self.number[0] if self.number and len(self.number) == 2 else None


def parts(name: str) -> Parts | None:
    """The parts of a name of the usual form, else None (left as it is)."""
    found = _PARTS.match(key(name))
    if found is None:
        return None
    return Parts(int(found[1]), found[2], found[3])


def abbreviates(short: str, long: str) -> bool:
    """``cmpt`` abbreviates ``compta``: same first letter, at least three letters, and its
    letters in order in the other (a prefix is one case). Spaces ignored."""
    a, b = short.replace(" ", ""), long.replace(" ", "")
    if len(a) < 3 or len(a) >= len(b) or a[0] != b[0]:
        return False
    rest = iter(b)
    return all(c in rest for c in a)
