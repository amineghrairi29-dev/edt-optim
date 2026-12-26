"""A sentence read by a language model, behind the same checks as everything else.

The model gets the sentence with the names found replaced by ids (``names.pseudonymize``)
and, as context, only ids and the grid: never a name, whoever runs the model. Its answer
must be JSON of ``validate.ModelOutput``; an answer that fails the checks is sent back once
with the errors (one repair attempt), then becomes an INVALID_OUTPUT question. A name the
matcher finds ambiguous or unknown is asked about before any model is called.

``interpret`` is the chain: the rules first, the model only for what they leave.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from nlp import rules, slots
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
from nlp.normalize import words
from nlp.validate import check, output_schema
from solver.models import Instance, Weights


class Message(TypedDict):
    role: str  # system, user, assistant
    content: str


class ModelClient(Protocol):
    """A model behind an API: the messages and the JSON schema in, the raw answer out.
    Network errors are raised (the caller decides what the admin sees)."""

    @property
    def provider(self) -> Provider: ...

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str: ...


def context(instance: Instance, target: Target) -> str:
    """What the model knows of the establishment: ids and the grid, no names."""
    grid = instance.grid
    morning, afternoon = slots.day_parts(grid)
    periods = [f"{i}: {p.start:%H:%M}-{p.end:%H:%M}" for i, p in enumerate(grid.periods)]
    lines = [
        f"Teacher ids: {', '.join(t.id for t in instance.teachers)}",
        f"Room ids: {', '.join(r.id for r in instance.rooms)}",
        f"Days of the grid: {', '.join(d.value for d in grid.days)}",
        f"Periods (index: time): {'; '.join(periods)}",
        f"Morning periods: {sorted(morning)}; afternoon periods: {sorted(afternoon)}",
        f"Allowed change types: {', '.join(sorted(ALLOWED[target]))}",
    ]
    if "set_weight" in ALLOWED[target]:
        lines.append(f"Weight criteria: {', '.join(Weights.model_fields)}")
    return "\n".join(lines)


SYSTEM = """You translate one sentence typed by a school administrator into changes to a \
weekly timetable's constraints. The sentence may be in French, Arabic or Tunisian darija \
(Arabic or Latin letters; in Latin darija 3, 7, 9 are letters, but a digit before h or : is \
an hour). Teachers and rooms appear as ids (T2, R1).

Rules:
- Use only the ids, days, periods and change types listed below. A slot without a period \
is the whole day.
- teacher_unavailable: the teacher cannot teach then. teacher_avoid: they would rather not.
- close_slot / open_slot: no class at all then / a day or period opened.
- Never invent: if a person is unclear, ask (unknown_name, ambiguous_name); if the \
sentence asks for something no change type expresses (a date, one week, a room closed on \
some days), ask unsupported; a day not in the grid (except to open it), ask \
day_not_in_grid; if it is a choice or unclear, ask not_understood.
- Answer with JSON of the given schema only. Never write a timetable.

"""


@dataclass
class FakeClient:
    """A model for tests and CI: canned answers by the text it is sent (the pseudonymized
    sentence), several for a repair; anything else is not understood. Records every call."""

    answers: Mapping[str, str | Sequence[str]] = field(default_factory=dict)
    calls: list[list[Message]] = field(default_factory=list)

    @property
    def provider(self) -> Provider:
        return "fake"

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str:
        self.calls.append(list(messages))
        sentence = next(m["content"] for m in messages if m["role"] == "user")
        answer = self.answers.get(sentence, '{"questions": [{"code": "not_understood"}]}')
        if isinstance(answer, str):
            return answer
        attempt = sum(1 for m in messages if m["role"] == "assistant")
        return answer[min(attempt, len(answer) - 1)]


def with_model(
    sentence: str, instance: Instance, target: Target, client: ModelClient
) -> Interpretation:
    """The sentence read by the model, checked; names asked about first."""
    ws = words(sentence)
    mentions, questions = NameIndex(instance).find(sentence, ws)
    if questions:
        return Interpretation(provider="rules", questions=questions)
    text = pseudonymize(sentence, ws, mentions)
    messages: list[Message] = [
        {"role": "system", "content": SYSTEM + context(instance, target)},
        {"role": "user", "content": text},
    ]
    schema = output_schema()
    for attempt in range(2):
        raw = client.complete(messages, schema)
        result = check(raw, instance, target, client.provider)
        if isinstance(result, Interpretation):
            return result
        if attempt == 0:
            messages += [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": "Your answer has these errors; answer again with JSON only:\n"
                    + "\n".join(result),
                },
            ]
    return Interpretation(
        provider=client.provider, questions=(Question(code=QuestionCode.INVALID_OUTPUT),)
    )


def interpret(
    sentence: str, instance: Instance, target: Target, client: ModelClient | None = None
) -> Interpretation:
    """The rules, then the model for what they leave (when there is one)."""
    if (result := rules.read(sentence, instance, target)) is not None:
        return result
    if client is None:
        return not_understood("rules")
    return with_model(sentence, instance, target, client)
