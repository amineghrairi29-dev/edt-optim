"""How well each provider reads the evaluation sentences (data/nlp/eval.jsonl).

Each case is a sentence (invented names, the teachers and rooms of data/nlp/
eval-instance.json) with the changes and questions it means, written by hand. An answer is
right when it says exactly that: the same (teacher, day, period) atoms however the slots are
grouped ("Monday" or its four periods), the same rooms and weights, the same question
codes. No answer (the rules leave the sentence) is counted apart from a wrong one.

    python -m nlp.eval                     # the rules alone
    python -m nlp.eval --provider fake     # the model path, with the expected answers
    python -m nlp.eval --provider ollama   # the rules, then Ollama for the rest (NLP_OLLAMA_*)
    python -m nlp.eval --provider groq --model-only   # Groq alone (GROQ_API_KEY), masked
    python -m nlp.eval --show wrong        # list the cases (wrong, none or all)

The rules' score is recorded in data/nlp/rules-score.json; a test holds it there (raise it
by commit when the rules improve).
"""

import argparse
import json
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from nlp import rules
from nlp.model import Aliases, FakeClient, ModelClient, with_model
from nlp.models import Interpretation, Target
from nlp.names import NameIndex, pseudonymize
from nlp.normalize import words
from nlp.providers import groq_from_env, ollama_from_env
from solver.models import FrozenModel, Instance
from solver.scenario import (
    Change,
    CloseSlot,
    DaySlot,
    OpenSlot,
    RemoveRoom,
    SetWeight,
    TeacherAvoid,
    TeacherUnavailable,
)

DATA = Path(__file__).resolve().parents[2] / "data" / "nlp"
CASES = DATA / "eval.jsonl"
INSTANCE = DATA / "eval-instance.json"
RULES_SCORE = DATA / "rules-score.json"

Lang = Literal["fr", "ar", "darija-ar", "darija-latn"]
Outcome = Literal["right", "wrong", "none"]
_CHANGES = TypeAdapter(list[Change])


class Expected(FrozenModel):
    changes: tuple[Change, ...] = ()
    questions: tuple[str, ...] = ()


class Case(FrozenModel):
    id: str
    lang: Lang
    target: Target
    sentence: str
    expected: Expected


@dataclass(frozen=True)
class Result:
    case: Case
    outcome: Outcome
    got: Interpretation | None


@dataclass(frozen=True)
class Score:
    total: int
    right: int
    wrong: int
    by_lang: dict[str, tuple[int, int]]  # lang: (right, total)

    def as_json(self) -> dict[str, int]:
        return {"total": self.total, "right": self.right, "wrong": self.wrong}


def load_cases(path: Path = CASES) -> list[Case]:
    return [
        Case.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_instance(path: Path = INSTANCE) -> Instance:
    return Instance.model_validate_json(path.read_text(encoding="utf-8"))


Atom = tuple[str | int | None, ...]


def atoms(changes: Sequence[Change], instance: Instance) -> Counter[Atom]:
    """What the changes say, slot by slot: two ways to say the same thing compare equal."""
    every = range(len(instance.grid.periods))

    def periods(s: DaySlot) -> list[Atom]:
        return [(s.day.value, p) for p in ([s.period] if s.period is not None else every)]

    out: Counter[Atom] = Counter()
    for c in changes:
        match c:
            case TeacherUnavailable() | TeacherAvoid():
                out.update({(c.type, c.teacher_id, *a) for s in c.slots for a in periods(s)})
            case CloseSlot() | OpenSlot():
                out.update((c.type, *a) for a in periods(c.slot))
            case RemoveRoom():
                out[(c.type, c.room_id)] += 1
            case SetWeight():
                out[(c.type, c.criterion, c.value)] += 1
            case _:
                out[(c.type, c.model_dump_json(exclude={"label"}))] += 1
    return out


def judge(case: Case, got: Interpretation | None, instance: Instance) -> Outcome:
    if got is None:
        return "none"
    same = atoms(got.changes, instance) == atoms(case.expected.changes, instance) and sorted(
        q.code.value for q in got.questions
    ) == sorted(case.expected.questions)
    return "right" if same else "wrong"


Reader = Callable[[Case, Instance], Interpretation | None]


def rules_reader(case: Case, instance: Instance) -> Interpretation | None:
    return rules.read(case.sentence, instance, case.target)


def model_reader(client: ModelClient | Mapping[Target, ModelClient]) -> Reader:
    """The model path; one client, or one per page (the fake answers differ by page)."""

    def read(case: Case, instance: Instance) -> Interpretation | None:
        chosen = client[case.target] if isinstance(client, Mapping) else client
        return with_model(case.sentence, instance, case.target, chosen)

    return read


def chain(first: Reader, then: Reader) -> Reader:
    def read(case: Case, instance: Instance) -> Interpretation | None:
        return first(case, instance) or then(case, instance)

    return read


def expected_answers(cases: Sequence[Case], instance: Instance) -> dict[Target, FakeClient]:
    """Fake models, one per page, giving each case's expected answer (checks the model path
    and that every expectation passes the checks a model's answer goes through)."""
    index = NameIndex(instance)
    aliases = Aliases.of(instance)
    answers: dict[Target, dict[str, str]] = {"scenario": {}, "unavailability": {}}
    for case in cases:
        ws = words(case.sentence)
        mentions, _ = index.find(case.sentence, ws)
        changes = _CHANGES.dump_python(list(case.expected.changes), mode="json")
        for change in changes:
            for key in ("teacher_id", "room_id"):
                if key in change:
                    change[key] = aliases.of_id[change[key]]
        text = pseudonymize(case.sentence, ws, mentions, aliases.of_id)
        answers[case.target][text] = json.dumps(
            {
                "changes": changes,
                "questions": [{"code": q} for q in case.expected.questions],
            }
        )
    return {target: FakeClient(by_text) for target, by_text in answers.items()}


def evaluate(reader: Reader, cases: Sequence[Case], instance: Instance) -> list[Result]:
    results = []
    for case in cases:
        got = reader(case, instance)
        results.append(Result(case, judge(case, got, instance), got))
    return results


def score(results: Sequence[Result]) -> Score:
    by_lang: dict[str, tuple[int, int]] = {}
    for r in results:
        right, total = by_lang.get(r.case.lang, (0, 0))
        by_lang[r.case.lang] = (right + (r.outcome == "right"), total + 1)
    return Score(
        total=len(results),
        right=sum(r.outcome == "right" for r in results),
        wrong=sum(r.outcome == "wrong" for r in results),
        by_lang=by_lang,
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m nlp.eval", description=__doc__.split("\n")[0])
    parser.add_argument("--provider", choices=["rules", "fake", "ollama", "groq"], default="rules")
    parser.add_argument("--model-only", action="store_true", help="without the rules first")
    parser.add_argument("--show", choices=["wrong", "none", "all"])
    args = parser.parse_args(argv)
    cases, instance = load_cases(), load_instance()
    client: ModelClient | Mapping[Target, ModelClient] | None
    match args.provider:
        case "fake":
            client = expected_answers(cases, instance)
        case "ollama":
            client = ollama_from_env()
        case "groq":
            if (client := groq_from_env()) is None:
                parser.error("GROQ_API_KEY is not set")
        case _:
            client = None
    reader = rules_reader if client is None else model_reader(client)
    if client is not None and not args.model_only:
        reader = chain(rules_reader, reader)
    results = evaluate(reader, cases, instance)
    s = score(results)
    print(
        f"{args.provider}: {s.right}/{s.total} right, {s.wrong} wrong, "
        f"{s.total - s.right - s.wrong} without answer"
    )
    for lang, (right, total) in sorted(s.by_lang.items()):
        print(f"  {lang:<12} {right:>3}/{total}")
    if args.show:
        for r in results:
            if args.show == "all" or r.outcome == args.show:
                got = "-" if r.got is None else r.got.model_dump_json(exclude={"provider"})
                print(f"{r.case.id} [{r.outcome}] {r.case.sentence}\n    got {got}")


if __name__ == "__main__":
    main()
