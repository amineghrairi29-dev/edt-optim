"""Simple sentences read without any model: who (a teacher, a room), what (unavailable,
would rather not, closed, opened, without a room) and when (days, morning, afternoon, hours,
"the n-th period").

Cautious by design: ``read`` answers only when the sentence is of a shape it knows, and
returns None otherwise (the next provider then tries). A word that changes the meaning in a
way the rules do not follow ("sauf", "ou", "semaine"...) sends the sentence on.

Two shapes are answered here so that no model ever guesses them:
- a precise date ("le 12/03", "demain", "la semaine prochaine"): only the typical week is
  handled, so a ONE_OFF_DATE question, never a change;
- "only" with days ("seulement le lundi", "ken nhar ethleth", lexicon.ONLY): available only
  then, so unavailable (or, with "préfère", avoided) on every other slot of the grid;
- "except" ("absent toute la semaine sauf lundi"): the slots said before it but those after;
- a choice ("lundi ou mardi", "walla"): a question, only the admin knows.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import time

from nlp import slots
from nlp.models import ALLOWED, Interpretation, Question, QuestionCode, Target
from nlp.names import Mention, NameIndex
from nlp.normalize import Word, words
from nlp.vocabulary import (
    AFTER,
    AFTERNOON,
    AVOID,
    BEFORE,
    CHOICE,
    CLOSE,
    DAYS,
    DEFER,
    EVERY_DAY,
    EXCEPT,
    FROM,
    HOUR_WORDS,
    MONTHS,
    MORNING,
    NEXT,
    NEXT_FIRST,
    ONE_OFF,
    ONLY,
    ONLY_NE,
    ONLY_QUE,
    OPEN,
    ORDINALS,
    PERIOD_WORDS,
    PREFER,
    REMOVE_ROOM,
    TO,
    UNAVAILABLE,
    WEEKS,
    WHOLE_DAY,
    Phrase,
    article_free,
    contains,
    match_at,
)
from solver.models import Day, Instance, TimeGrid
from solver.scenario import (
    Change,
    CloseSlot,
    DaySlot,
    OpenSlot,
    RemoveRoom,
    TeacherAvoid,
    TeacherUnavailable,
)

_NAME = "\u00a7"  # stands for a name in the words read for days and hours
_DATE = re.compile(r"^\d{1,2}/\d{1,2}(/\d{2,4})?$")  # 12/03, 12/03/2027


@dataclass(frozen=True)
class _Day:
    days: tuple[Day, ...]
    about: str


@dataclass(frozen=True)
class _When:
    part: frozenset[int] | None = None  # morning, afternoon, whole day
    precise: frozenset[int] | None = None  # hours, n-th period


def _hour(texts: Sequence[str], i: int, *, bare: bool) -> tuple[time, int] | None:
    """An hour at ``texts[i]`` ("14h", "14 h", "la 14", or after the Arabic word for hour):
    (time, next index)."""
    if i < len(texts) and (texts[i],) in HOUR_WORDS and i + 1 < len(texts):
        i += 1
        bare = True
    if i >= len(texts):
        return None
    followed = i + 1 < len(texts) and (texts[i + 1],) in HOUR_WORDS
    t = slots.parse_hour(texts[i], bare=bare or followed)
    if t is None:
        return None
    return t, i + (2 if followed else 1)


def _when_at(texts: Sequence[str], i: int, grid: TimeGrid) -> tuple[_When, int] | None:
    """A part of the day, hours or an n-th period at ``texts[i]``: (when, next index)."""
    morning, afternoon = slots.day_parts(grid)
    count = len(grid.periods)
    for group, part in (
        (WHOLE_DAY, frozenset(range(count))),
        (AFTERNOON, afternoon),
        (MORNING, morning),
    ):
        if (p := match_at(texts, i, group)) is not None:
            return _When(part=part), i + len(p)
    for group in (AFTER, BEFORE):
        if (p := match_at(texts, i, group)) is not None and (
            h := _hour(texts, i + len(p), bare=True)
        ):
            t, nxt = h
            periods = slots.after(grid, t) if group is AFTER else slots.before(grid, t)
            return _When(precise=periods), nxt
    if (p := match_at(texts, i, FROM)) is not None and (h := _hour(texts, i + len(p), bare=True)):
        start, nxt = h
        if (q := match_at(texts, nxt, TO)) is not None and (
            h2 := _hour(texts, nxt + len(q), bare=True)
        ):
            end, last = h2
            return _When(precise=slots.between(grid, start, end)), last
        return _When(precise=slots.after(grid, start)), nxt  # "à partir de" without an end
    if (h := _hour(texts, i, bare=False)) is not None:
        t, nxt = h
        return _When(precise=slots.at(grid, t)), nxt
    return _ordinal_at(texts, i, count)


def _ordinal_at(texts: Sequence[str], i: int, count: int) -> tuple[_When, int] | None:
    """ "la deuxième séance", "créneau 2", "l7essa loula", and the same in Arabic letters."""

    def index(n: int) -> frozenset[int] | None:
        n = count - 1 if n == -1 else n
        return frozenset({n}) if 0 <= n < count else None

    def ordinal(j: int) -> tuple[int, Phrase] | None:
        if j >= len(texts):
            return None
        if (p := match_at(texts, j, ORDINALS)) is not None:
            return ORDINALS[p], p
        if (texts[j],) in ORDINALS:
            return ORDINALS[(texts[j],)], (texts[j],)
        if texts[j].isdigit():
            return int(texts[j]) - 1, (texts[j],)
        return None

    if (
        (p := match_at(texts, i, PERIOD_WORDS)) is not None  # word first: "séance 2"
        and (o := ordinal(i + len(p))) is not None
        and (periods := index(o[0])) is not None
    ):
        return _When(precise=periods), i + len(p) + len(o[1])
    o = ordinal(i)
    if o is not None and not texts[i].isdigit():  # ordinal first: "deuxième séance"
        nxt = i + len(o[1])
        if (p := match_at(texts, nxt, PERIOD_WORDS)) is not None and (
            periods := index(o[0])
        ) is not None:
            return _When(precise=periods), nxt + len(p)
    return None


def _day_at(texts: Sequence[str], i: int, grid: TimeGrid) -> tuple[tuple[Day, ...], int] | None:
    if (p := match_at(texts, i, EVERY_DAY)) is not None:
        return tuple(grid.days), i + len(p)
    if (p := match_at(texts, i, DAYS)) is not None:
        return (DAYS[p],), i + len(p)
    bare = (article_free(texts[i]),)
    if bare in DAYS:
        return (DAYS[bare],), i + 1
    return None


def _schedule(
    sentence: str,
    ws: Sequence[Word],
    texts: Sequence[str],
    grid: TimeGrid,
    *,
    every_day: bool = False,
) -> list[tuple[_Day, frozenset[int] | None]] | None:
    """Days, each with its periods (None: the whole day). A part of the day or an hour goes
    with the days just before it ("lundi et mardi matin": both mornings; "lundi matin et
    mardi": Tuesday whole), or with those after when it comes first ("le matin, lundi")."""
    groups: list[tuple[list[_Day], list[_When]]] = []
    days: list[_Day] = []
    whens: list[_When] = []
    i = 0
    while i < len(texts):
        if (d := _day_at(texts, i, grid)) is not None:
            if days and whens:
                groups.append((days, whens))
                days, whens = [], []
            found, nxt = d
            days.append(_Day(found, sentence[ws[i].start : ws[nxt - 1].end]))
            i = nxt
        elif (w := _when_at(texts, i, grid)) is not None:
            whens.append(w[0])
            i = w[1]
        else:
            i += 1
    if days:
        groups.append((days, whens))
    elif whens and every_day:  # "seulement le matin": every morning
        groups.append(([_Day(tuple(grid.days), "")], whens))
    elif whens:
        return None  # a time with no day: not for the rules
    result: list[tuple[_Day, frozenset[int] | None]] = []
    every = frozenset(range(len(grid.periods)))
    for group_days, group_whens in groups:
        parts = [w.part for w in group_whens if w.part is not None]
        precise = [w.precise for w in group_whens if w.precise is not None]
        periods = (frozenset().union(*parts) if parts else every) & (
            frozenset().union(*precise) if precise else every
        )
        if not periods:
            return None
        for day in group_days:
            result.append((day, None if periods == every else periods))
    return result


def _day_slots(day: Day, periods: frozenset[int] | None) -> list[DaySlot]:
    if periods is None:
        return [DaySlot(day=day)]
    return [DaySlot(day=day, period=p) for p in sorted(periods)]


def one_off(sentence: str, ws: Sequence[Word], texts: Sequence[str]) -> str | None:
    """The words of a precise date in the sentence, as typed, or None: a date written out
    (12/03), a month, "demain", "cette semaine", a day, week or month "prochain"."""

    def span(i: int, j: int) -> str:
        return sentence[ws[i].start : ws[j - 1].end]

    for i, text in enumerate(texts):
        if _DATE.match(text) or text in MONTHS:
            start = i - 1 if i > 0 and texts[i - 1].isdigit() else i
            return span(start, i + 1)
        if (p := match_at(texts, i, ONE_OFF)) is not None:
            return span(i, i + len(p))
        unit = _unit_at(texts, i)
        if unit is not None:
            if (p := match_at(texts, i + unit, NEXT)) is not None:
                return span(i, i + unit + len(p))
            if i > 0 and (texts[i - 1],) in NEXT_FIRST:
                return span(i - 1, i + unit)
    return None


def _unit_at(texts: Sequence[str], i: int) -> int | None:
    """The length of a day or of "semaine", "mois" at ``texts[i]``."""
    if (p := match_at(texts, i, WEEKS)) is not None:
        return len(p)
    if (p := match_at(texts, i, DAYS)) is not None:
        return len(p)
    if (article_free(texts[i]),) in DAYS:
        return 1
    return None


def _only(texts: Sequence[str]) -> bool:
    """ "seulement", "ken nhar" (lexicon.ONLY), or "ne ... que"."""
    if contains(texts, ONLY):
        return True
    ne = next((i for i, t in enumerate(texts) if t in ONLY_NE), None)
    return ne is not None and any(t in ONLY_QUE for t in texts[ne + 1 :])


def _question(code: QuestionCode, about: str | None) -> Interpretation:
    return Interpretation(provider="rules", questions=(Question(code=code, about=about),))


def read(sentence: str, instance: Instance, target: Target) -> Interpretation | None:
    """The sentence understood, or None when it is not of a shape the rules know."""
    ws = words(sentence)
    texts = [w.text for w in ws]
    if not texts:
        return None
    index = NameIndex(instance)
    if (date := one_off(sentence, ws, texts)) is not None:
        # Whoever it is about: a date is not a change of the typical week.
        mentions, _ = index.find(sentence, ws)
        return Interpretation(
            provider="rules",
            questions=(
                Question(
                    code=QuestionCode.ONE_OFF_DATE,
                    about=date,
                    candidates=tuple(
                        m.resolved for m in mentions if m.resolved and m.resolved.kind == "teacher"
                    ),
                ),
            ),
        )
    if contains(_without(texts, EVERY_DAY), DEFER) or any("/" in t for t in texts):
        return None
    mentions, questions = index.find(sentence, ws)
    if questions:  # names first: no guess on who is meant
        return Interpretation(provider="rules", questions=questions)
    free = list(texts)
    for m in mentions:
        free[m.start : m.end] = [_NAME] * (m.end - m.start)
    teachers = _ids(mentions, "teacher")
    rooms = _ids(mentions, "room")
    if contains(free, CHOICE):
        return _question(QuestionCode.NOT_UNDERSTOOD, sentence)
    if (cut := _first(free, EXCEPT)) is not None:
        return _except_then(sentence, ws, free, cut, teachers, rooms, instance, target)
    if _only(free):
        return _only_then(sentence, ws, free, teachers, rooms, instance, target)

    intents = [
        name
        for name, group in (
            ("avoid", AVOID),
            ("unavailable", UNAVAILABLE),
            ("close", CLOSE),
            ("open", OPEN),
            ("remove", REMOVE_ROOM),
        )
        if contains(free, group)
    ]
    if "avoid" in intents:
        intents = [i for i in intents if i != "unavailable"]  # "préfère ne pas venir"
    schedule = _schedule(sentence, ws, free, instance.grid)

    changes: list[Change] = []
    if rooms and not teachers and intents and set(intents) <= {"remove", "close", "unavailable"}:
        if schedule:  # a room closed some days only: no such change
            return Interpretation(
                provider="rules",
                questions=(Question(code=QuestionCode.UNSUPPORTED, about=sentence),),
            )
        changes = [RemoveRoom(room_id=r) for r in rooms]
    elif rooms or not schedule or len([i for i in intents if i != "remove"]) != 1:
        return None
    else:
        intent = next(i for i in intents if i != "remove")
        outside = [d for d, _ in schedule for day in d.days if day not in instance.grid.days]
        if outside and intent != "open":
            return Interpretation(
                provider="rules",
                questions=tuple(
                    Question(code=QuestionCode.DAY_NOT_IN_GRID, about=d.about) for d in outside
                ),
            )
        day_slots = [
            s for d, periods in schedule for day in d.days for s in _day_slots(day, periods)
        ]
        if intent in ("avoid", "unavailable"):
            if not teachers:
                return None
            kind = TeacherAvoid if intent == "avoid" else TeacherUnavailable
            changes = [kind(teacher_id=t, slots=tuple(day_slots)) for t in teachers]
        elif teachers:
            return None  # a teacher with "fermé" or "ouvert": not clear enough
        elif intent == "close":
            changes = [CloseSlot(slot=s) for s in day_slots]
        else:
            changes = [OpenSlot(slot=s) for s in day_slots]

    refused = [c for c in changes if c.type not in ALLOWED[target]]
    if refused:
        return Interpretation(
            provider="rules",
            questions=(Question(code=QuestionCode.UNSUPPORTED, about=sentence),),
        )
    return Interpretation(provider="rules", changes=tuple(changes))


def _only_then(
    sentence: str,
    ws: Sequence[Word],
    free: Sequence[str],
    teachers: Sequence[str],
    rooms: Sequence[str],
    instance: Instance,
    target: Target,
) -> Interpretation:
    """ "X seulement lundi": every other slot of the grid unavailable (avoided with
    "préfère"). Anything else with "only" is a question: never a guess, never a model."""
    grid = instance.grid
    intents = [g for g in (UNAVAILABLE, AVOID, CLOSE, OPEN, REMOVE_ROOM) if contains(free, g)]
    schedule = _schedule(sentence, ws, free, grid, every_day=True)
    if rooms or not teachers or intents or not schedule:
        # "absent seulement lundi" would be the opposite reading: the admin says which.
        return _question(QuestionCode.NOT_UNDERSTOOD, sentence)
    outside = [d for d, _ in schedule for day in d.days if day not in grid.days]
    if outside:
        return Interpretation(
            provider="rules",
            questions=tuple(
                Question(code=QuestionCode.DAY_NOT_IN_GRID, about=d.about) for d in outside
            ),
        )
    day_slots = _slots_of(_minus(_whole(grid), _atoms(schedule, grid)), grid)
    if not day_slots:  # available on every slot: nothing to change
        return _question(QuestionCode.NOT_UNDERSTOOD, sentence)
    kind = TeacherAvoid if contains(free, PREFER) else TeacherUnavailable
    return _teacher_changes(kind, teachers, day_slots, sentence, target)


def _except_then(
    sentence: str,
    ws: Sequence[Word],
    free: Sequence[str],
    cut: tuple[int, int],
    teachers: Sequence[str],
    rooms: Sequence[str],
    instance: Instance,
    target: Target,
) -> Interpretation:
    """ "X absent toute la semaine sauf lundi": what is said before "sauf" (the whole grid
    when no day is), but what is said after. Anything else with "except" is a question."""
    grid = instance.grid
    start, end = cut
    before = [t if i < start else "" for i, t in enumerate(free)]
    after = [t if i >= end else "" for i, t in enumerate(free)]
    avoid, unavailable = contains(free, AVOID), contains(free, UNAVAILABLE)
    others = [g for g in (CLOSE, OPEN, REMOVE_ROOM) if contains(free, g)]
    kept = _schedule(sentence, ws, after, grid, every_day=True)
    if rooms or not teachers or others or not (avoid or unavailable) or not kept:
        return _question(QuestionCode.NOT_UNDERSTOOD, sentence)
    said = _schedule(sentence, ws, before, grid, every_day=True) or []
    outside = [d for d, _ in (*said, *kept) for day in d.days if day not in grid.days]
    if outside:
        return Interpretation(
            provider="rules",
            questions=tuple(
                Question(code=QuestionCode.DAY_NOT_IN_GRID, about=d.about) for d in outside
            ),
        )
    base = _atoms(said, grid) if said else _whole(grid)
    day_slots = _slots_of(_minus(base, _atoms(kept, grid)), grid)
    if not day_slots:
        return _question(QuestionCode.NOT_UNDERSTOOD, sentence)
    kind = TeacherAvoid if avoid else TeacherUnavailable
    return _teacher_changes(kind, teachers, day_slots, sentence, target)


_Atoms = dict[Day, frozenset[int]]


def _whole(grid: TimeGrid) -> _Atoms:
    return {day: frozenset(range(len(grid.periods))) for day in grid.days}


def _atoms(schedule: Sequence[tuple[_Day, frozenset[int] | None]], grid: TimeGrid) -> _Atoms:
    every = frozenset(range(len(grid.periods)))
    atoms: _Atoms = {}
    for d, periods in schedule:
        for day in d.days:
            atoms[day] = atoms.get(day, frozenset()) | (every if periods is None else periods)
    return atoms


def _minus(base: _Atoms, taken: _Atoms) -> _Atoms:
    return {day: rest for day, ps in base.items() if (rest := ps - taken.get(day, frozenset()))}


def _slots_of(atoms: _Atoms, grid: TimeGrid) -> list[DaySlot]:
    every = frozenset(range(len(grid.periods)))
    return [
        s
        for day in grid.days
        if day in atoms
        for s in _day_slots(day, None if atoms[day] == every else atoms[day])
    ]


def _teacher_changes(
    kind: type[TeacherAvoid] | type[TeacherUnavailable],
    teachers: Sequence[str],
    day_slots: Sequence[DaySlot],
    sentence: str,
    target: Target,
) -> Interpretation:
    changes: list[Change] = [kind(teacher_id=t, slots=tuple(day_slots)) for t in teachers]
    if any(c.type not in ALLOWED[target] for c in changes):
        return _question(QuestionCode.UNSUPPORTED, sentence)
    return Interpretation(provider="rules", changes=tuple(changes))


def _first(texts: Sequence[str], group: Iterable[Phrase]) -> tuple[int, int] | None:
    """Where the first phrase of ``group`` starts and ends."""
    for i in range(len(texts)):
        if (p := match_at(texts, i, group)) is not None:
            return i, i + len(p)
    return None


def _without(texts: Sequence[str], group: Iterable[Phrase]) -> list[str]:
    """The words, those of the phrases of ``group`` blanked ("toute la semaine" is every
    day, not the word "semaine" that defers)."""
    out = list(texts)
    i = 0
    while i < len(out):
        if (p := match_at(out, i, group)) is not None:
            out[i : i + len(p)] = [""] * len(p)
            i += len(p)
        else:
            i += 1
    return out


def _ids(mentions: Sequence[Mention], kind: str) -> list[str]:
    ids: list[str] = []
    for m in mentions:
        if (c := m.resolved) is not None and c.kind == kind and c.id not in ids:
            ids.append(c.id)
    return ids
