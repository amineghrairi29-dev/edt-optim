"""One spelling for the many ways a sentence is typed (French, Arabic, darija).

- lower case, no accents (``é`` → ``e``), apostrophes and hyphens as spaces;
- Arabic: no tashkeel nor tatweel, one alef, alif maqsura as ya, ta marbuta as ha,
  Arabic-Indic digits as Western digits (the tables are in ``nlp.lexicon``);
- darija in Latin letters: a digit inside a word is a letter (``ba3d``: 3 is ain, ``9bal``:
  9 is qaf), but a digit followed by ``h``, ``:`` or another digit, or preceded by
  a digit, stays a digit: ``ba3d 9h``, ``3h``, ``9:30``, ``14h30``, ``10`` are hours and
  numbers.
"""

import re
import unicodedata
from dataclasses import dataclass

from nlp.lexicon import (
    ARABIC_DIGITS,
    ARABIC_LETTERS,
    DIGIT_LETTERS,
    FEMININE,
    FEMININE_KEPT,
    SKELETON,
)

_SPACES = re.compile(r"\s+")
# Kept: letters, digits, ':' (9:30) and '/' (a date: the rules defer on it).
_PUNCTUATION = re.compile(r"[^\w:/]+")
_LATIN = re.compile(r"[a-z]")


def _strip_marks(text: str) -> str:
    """Accents and Arabic tashkeel (both combining marks once decomposed)."""
    decomposed = unicodedata.normalize("NFD", text)
    kept = "".join(c for c in decomposed if not unicodedata.combining(c))
    return unicodedata.normalize("NFC", kept)


def _digit_is_letter(word: str, i: int) -> bool:
    before = word[i - 1] if i > 0 else ""
    after = word[i + 1] if i + 1 < len(word) else ""
    if before.isdigit() or after.isdigit() or after in ("h", ":"):
        return False
    return bool(_LATIN.match(before) or _LATIN.match(after))


def _darija_letters(word: str) -> str:
    if not _LATIN.search(word):
        return word
    return "".join(
        DIGIT_LETTERS[c] if c in DIGIT_LETTERS and _digit_is_letter(word, i) else c
        for i, c in enumerate(word)
    )


def normalize(text: str) -> str:
    """The sentence in one spelling, words separated by single spaces."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.translate(ARABIC_DIGITS)
    # Hamza forms first (alef with hamza to plain alef), then the marks (accents, tashkeel) go.
    text = text.translate(ARABIC_LETTERS)
    text = _strip_marks(text)
    text = text.replace("_", " ")
    text = _PUNCTUATION.sub(" ", text)
    return " ".join(_darija_letters(w) for w in _SPACES.split(text) if w)


@dataclass(frozen=True)
class Word:
    """A normalized word and where it comes from in the sentence as typed (``start`` to
    ``end``, the whole chunk between spaces it was read from)."""

    text: str
    start: int
    end: int


def words(sentence: str) -> tuple[Word, ...]:
    """The normalized words of ``sentence``, each with its place in the original."""
    found: list[Word] = []
    for chunk in re.finditer(r"\S+", sentence):
        for text in normalize(chunk.group()).split():
            found.append(Word(text, chunk.start(), chunk.end()))
    return tuple(found)


def tokens(text: str) -> tuple[str, ...]:
    """The words of a normalized sentence."""
    return tuple(normalize(text).split())


def skeleton(word: str) -> str:
    """Consonants only, in Latin letters, to match a name across scripts and spellings
    ("Ben Salah", "ben salah" and the Arabic spelling all give "bn", "slh"; "Haddad" and
    "Hadad" give "hd")."""
    if word.endswith(FEMININE) and not word.endswith(FEMININE_KEPT):
        word = word[: -len(FEMININE)]  # the Arabic feminine ending, unwritten in Latin
    word = word.translate(SKELETON)
    word = word.replace("ch", "sh").replace("dh", "d").replace("th", "t").replace("ou", "w")
    word = word.replace("q", "k").replace("g", "k")
    word = re.sub(r"[aeiouyw'\u0621-\u064a]", "", word)
    return re.sub(r"(.)\1+", r"\1", word)  # Arabic writes no double letter
