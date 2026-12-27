"""A sentence read by a language model, behind the same checks as everything else.

The model gets the sentence with the names found replaced by aliases (T1, R2: an
establishment's own ids are typed by its admins and may be names) and, as context, only the
aliases and the grid: never a name, whoever runs the model. For an online model, every other
word that is not of the lexicon or a number is masked as well (X1, X2): a name the matcher
missed does not leave. The answer is read back with the real ids. Its answer
must be JSON of ``validate.ModelOutput``, and stand on the sentence: no teacher or room the
sentence does not name, no closed or opened slot nor weight it does not speak of (a model
guesses rather than ask); an answer that fails the checks is sent back once with the errors
(one repair attempt), then becomes an INVALID_OUTPUT question. A name the
matcher finds ambiguous or unknown is asked about before any model is called.

``interpret`` is the chain: the rules first, the model only for what they leave.
"""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from nlp import rules, slots
from nlp.lexicon import TEACHING
from nlp.models import (
    ALLOWED,
    Interpretation,
    Provider,
    Question,
    QuestionCode,
    Target,
    not_understood,
)
from nlp.names import NameIndex, pseudonymize
from nlp.normalize import normalize, words
from nlp.validate import check, output_schema
from nlp.vocabulary import CLOSE, COMMON, OPEN, WEIGHT_WORDS, contains
from solver.models import Instance, Weights


class Message(TypedDict):
    role: str  # system, user, assistant
    content: str


class ModelClient(Protocol):
    """A model behind an API: the messages and the JSON schema in, the raw answer out.
    Network errors are raised (the caller decides what the admin sees)."""

    @property
    def provider(self) -> Provider: ...

    @property
    def online(self) -> bool: ...  # the sentence leaves the establishment's machine

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str: ...


@dataclass(frozen=True)
class Aliases:
    """Teachers T1, T2... and rooms R1, R2... in the instance's order, both ways."""

    of_id: dict[str, str]
    teachers: tuple[str, ...]
    rooms: tuple[str, ...]

    @classmethod
    def of(cls, instance: Instance) -> Aliases:
        teachers = {t.id: f"T{i}" for i, t in enumerate(instance.teachers, 1)}
        rooms = {r.id: f"R{i}" for i, r in enumerate(instance.rooms, 1)}
        return cls({**teachers, **rooms}, tuple(teachers.values()), tuple(rooms.values()))

    def read_back(self, raw: str) -> str:
        """The model's answer with the real ids (left as is when it is not JSON)."""
        try:
            data = json.loads(raw)
        except ValueError:
            return raw
        changes = data.get("changes") if isinstance(data, dict) else None
        ids = {alias: id_ for id_, alias in self.of_id.items()}
        for change in changes if isinstance(changes, list) else []:
            for key in ("teacher_id", "room_id"):
                if isinstance(change, dict) and change.get(key) in ids:
                    change[key] = ids[change[key]]
        return json.dumps(data, ensure_ascii=False)

    def hide(self, text: str) -> str:
        """Errors about the answer, with aliases for the real ids."""
        for id_, alias in self.of_id.items():
            text = re.sub(rf"(?<![\w-]){re.escape(id_)}(?![\w-])", alias, text)
        return text


_NUMBER = re.compile(r"^\d+(?:[h:]\d*)?(?:e|er|ere|eme)?$")  # 9, 14h30, 9:30, 2e


def mask(text: str, aliases: Aliases) -> str:
    """For an online model: only aliases, the words of the lexicon and numbers are kept;
    any other word becomes X1, X2... (the same word, the same mask)."""
    keep = {normalize(a) for a in (*aliases.teachers, *aliases.rooms)}
    masks: dict[str, str] = {}
    out: list[str] = []
    at = 0
    for w in words(text):
        if w.text in COMMON or w.text in keep or _NUMBER.match(w.text):
            continue
        masks.setdefault(w.text, f"X{len(masks) + 1}")
        out += [text[at : w.start], masks[w.text]]
        at = w.end
    out.append(text[at:])
    return "".join(out)


def context(instance: Instance, target: Target, aliases: Aliases | None = None) -> str:
    """What the model knows of the establishment: aliases and the grid, no names."""
    aliases = aliases or Aliases.of(instance)
    grid = instance.grid
    morning, afternoon = slots.day_parts(grid)
    periods = [f"{i}: {p.start:%H:%M}-{p.end:%H:%M}" for i, p in enumerate(grid.periods)]
    lines = [
        f"Teacher ids: {', '.join(aliases.teachers)}",
        f"Room ids: {', '.join(aliases.rooms)}",
        f"Days of the grid: {', '.join(d.value for d in grid.days)}",
        f"Periods (index: time): {'; '.join(periods)}",
        f"Morning periods: {sorted(morning)}; afternoon periods: {sorted(afternoon)}",
        f"Allowed change types: {', '.join(sorted(ALLOWED[target]))}",
    ]
    if "set_weight" in ALLOWED[target]:
        lines.append(f"Weight criteria: {', '.join(Weights.model_fields)}")
    return "\n".join(lines)


SYSTEM = (
    """You translate one sentence typed by a school administrator into changes to a \
weekly timetable's constraints. The sentence may be in French, Arabic or Tunisian darija \
(Arabic or Latin letters; in Latin darija 3, 7, 9 are letters, but a digit before h or : is \
an hour). Teachers and rooms appear as ids (T2, R1); X1, X2... are masked words (a word \
masked after a title is likely an unknown name).

Rules:
- Use only the ids, days, periods and change types listed below. A slot without a period \
is the whole day.
- teacher_unavailable: the teacher cannot teach then. teacher_avoid: they would rather not.
"""
    + TEACHING
    + """
- close_slot / open_slot: no class at all then / a day or period opened.
- Never invent: if a person is unclear, ask (unknown_name, ambiguous_name); a precise \
date (12/03, tomorrow, next week), ask one_off_date: only the typical week is handled; if \
the sentence asks for something else no change type expresses (a room closed on some \
days), ask unsupported; a day not in the grid (except to open it), ask day_not_in_grid; if \
it is a choice or unclear, ask not_understood.
- Answer with JSON of the given schema only. Never write a timetable.

"""
)


@dataclass
class FakeClient:
    """A model for tests and CI: canned answers by the text it is sent (the pseudonymized
    sentence), several for a repair; anything else is not understood. Records every call."""

    answers: Mapping[str, str | Sequence[str]] = field(default_factory=dict)
    calls: list[list[Message]] = field(default_factory=list)
    is_online: bool = False

    @property
    def provider(self) -> Provider:
        return "fake"

    @property
    def online(self) -> bool:
        return self.is_online

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str:
        self.calls.append(list(messages))
        sentence = next(m["content"] for m in messages if m["role"] == "user")
        answer = self.answers.get(sentence, '{"questions": [{"code": "not_understood"}]}')
        if isinstance(answer, str):
            return answer
        attempt = sum(1 for m in messages if m["role"] == "assistant")
        return answer[min(attempt, len(answer) - 1)]


def with_model(
    sentence: str,
    instance: Instance,
    target: Target,
    client: ModelClient,
    on_sent: Callable[[str], None] | None = None,
) -> Interpretation:
    """The sentence read by the model, checked; names asked about first. ``on_sent`` gets
    the text the model receives (for the journal), before the call."""
    ws = words(sentence)
    mentions, questions = NameIndex(instance).find(sentence, ws)
    if questions:
        return Interpretation(provider="rules", questions=questions)
    aliases = Aliases.of(instance)
    text = pseudonymize(sentence, ws, mentions, aliases.of_id)
    if client.online:
        text = mask(text, aliases)
    if on_sent is not None:
        on_sent(text)
    messages: list[Message] = [
        {"role": "system", "content": SYSTEM + context(instance, target, aliases)},
        {"role": "user", "content": text},
    ]
    schema = output_schema()
    named = {c.id for m in mentions if (c := m.resolved) is not None}
    said = [w.text for w in ws]
    for attempt in range(2):
        raw = client.complete(messages, schema)
        result = check(aliases.read_back(raw), instance, target, client.provider)
        if isinstance(result, Interpretation):
            unfounded = _unfounded(result, named, said)
            if not unfounded:
                return result
            result = unfounded
        if attempt == 0:
            messages += [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": "Your answer has these errors; answer again with JSON only:\n"
                    + aliases.hide("\n".join(result)),
                },
            ]
    return Interpretation(
        provider=client.provider, questions=(Question(code=QuestionCode.INVALID_OUTPUT),)
    )


# A change of these types needs one of these words in the sentence.
_SPOKEN_OF = {"close_slot": CLOSE, "open_slot": OPEN, "set_weight": WEIGHT_WORDS}


def _unfounded(result: Interpretation, named: set[str], said: Sequence[str]) -> list[str]:
    """What the changes say that the sentence does not: a teacher or room it does not name,
    a slot closed or opened, a weight, when it says nothing of the kind."""
    ids = {
        id_
        for change in result.changes
        for key in ("teacher_id", "room_id")
        if isinstance(id_ := getattr(change, key, None), str)
    }
    errors = [
        f"{id_} is not in the sentence: use only the ids it contains, or ask"
        for id_ in sorted(ids - named)
    ]
    kinds = sorted({c.type for c in result.changes if c.type in _SPOKEN_OF})
    errors += [
        f"{kind}: the sentence says nothing of the kind; ask not_understood instead"
        for kind in kinds
        if not contains(said, _SPOKEN_OF[kind])
    ]
    return errors


def interpret(
    sentence: str, instance: Instance, target: Target, client: ModelClient | None = None
) -> Interpretation:
    """The rules, then the model for what they leave (when there is one)."""
    if (result := rules.read(sentence, instance, target)) is not None:
        return result
    if client is None:
        return not_understood("rules")
    return with_model(sentence, instance, target, client)
