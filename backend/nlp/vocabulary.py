"""The lexicon normalized once, as sequences of words, for matching sentences."""

from collections.abc import Iterable, Sequence

from nlp import lexicon
from nlp.normalize import normalize, tokens
from solver.models import Day

Phrase = tuple[str, ...]


def phrases(entries: Iterable[str]) -> frozenset[Phrase]:
    return frozenset(t for e in entries if (t := tokens(e)))


DAYS: dict[Phrase, Day] = {
    t: day for day, entries in lexicon.DAYS.items() for t in phrases(entries)
}
EVERY_DAY = phrases(lexicon.EVERY_DAY)
MORNING = phrases(lexicon.MORNING)
AFTERNOON = phrases(lexicon.AFTERNOON)
WHOLE_DAY = phrases(lexicon.WHOLE_DAY)
AVOID = phrases(lexicon.AVOID)
UNAVAILABLE = phrases(lexicon.UNAVAILABLE)
CLOSE = phrases(lexicon.CLOSE)
OPEN = phrases(lexicon.OPEN)
REMOVE_ROOM = phrases(lexicon.REMOVE_ROOM)
WEIGHT_WORDS = phrases(lexicon.WEIGHT_WORDS)
ROOM_WORDS = phrases(lexicon.ROOM_WORDS)
# Each room word, normalized: its kind ("salle", "labo", "amphi").
ROOM_KIND = {
    normalize(word): kind for kind, spellings in lexicon.ROOM_KINDS.items() for word in spellings
}
TITLES = phrases(lexicon.TITLES)
PERIOD_WORDS = phrases(lexicon.PERIOD_WORDS)
ORDINALS: dict[Phrase, int] = {
    t: n for n, entries in lexicon.ORDINALS.items() for t in phrases(entries)
}
AFTER = phrases(lexicon.AFTER)
BEFORE = phrases(lexicon.BEFORE)
FROM = phrases(lexicon.FROM)
TO = phrases(lexicon.TO)
HOUR_WORDS = phrases(lexicon.HOUR_WORDS)
DEFER = phrases(lexicon.DEFER)
EXCEPT = phrases(lexicon.EXCEPT)
CHOICE = phrases(lexicon.CHOICE)
ONE_OFF = phrases(lexicon.ONE_OFF)
NEXT = phrases(lexicon.NEXT)
NEXT_FIRST = phrases(lexicon.NEXT_FIRST)
WEEKS = phrases(lexicon.WEEKS)
MONTHS = frozenset(tokens(lexicon.MONTHS))
ONLY = phrases(lexicon.ONLY)
ONLY_NE = frozenset(tokens(" ".join(lexicon.ONLY_NE)))
ONLY_QUE = frozenset(tokens(" ".join(lexicon.ONLY_QUE)))
PREFER = phrases(lexicon.PREFER)

# Single words never read as (part of) a name on their own.
COMMON: frozenset[str] = frozenset(
    {
        w
        for group in (
            DAYS,
            EVERY_DAY,
            MORNING,
            AFTERNOON,
            WHOLE_DAY,
            AVOID,
            UNAVAILABLE,
            CLOSE,
            OPEN,
            REMOVE_ROOM,
            WEIGHT_WORDS,
            ROOM_WORDS,
            TITLES,
            PERIOD_WORDS,
            ORDINALS,
            AFTER,
            BEFORE,
            FROM,
            TO,
            HOUR_WORDS,
            DEFER,
            EXCEPT,
            CHOICE,
            ONE_OFF,
            NEXT,
            WEEKS,
            ONLY,
            PREFER,
        )
        for phrase in group
        for w in phrase
    }
    | MONTHS
    | set(tokens(lexicon.STOPWORDS))
)
LONGEST = max(len(p) for group in (DAYS, AVOID, UNAVAILABLE, CLOSE, WHOLE_DAY) for p in group)


def match_at(words: Sequence[str], i: int, group: Iterable[Phrase]) -> Phrase | None:
    """The longest phrase of ``group`` starting at ``words[i]``."""
    best: Phrase | None = None
    for phrase in group:
        if tuple(words[i : i + len(phrase)]) == phrase and (
            best is None or len(phrase) > len(best)
        ):
            best = phrase
    return best


def contains(words: Sequence[str], group: Iterable[Phrase]) -> bool:
    return any(match_at(words, i, group) is not None for i in range(len(words)))


def article_free(word: str) -> str:
    """An Arabic word without its article or a leading 'and', 'with', 'in'."""
    for prefix in lexicon.ARABIC_PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            return word[len(prefix) :]
    return word
