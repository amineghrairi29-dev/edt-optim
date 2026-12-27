"""How well each provider reads the evaluation sentences (data/nlp/eval.jsonl).

Each case is a sentence (invented names, the teachers and rooms of data/nlp/
eval-instance.json) with the changes and questions it means, written by hand. An answer is
right when it says exactly that: the same (teacher, day, period) atoms however the slots are
grouped ("Monday" or its four periods), the same rooms and weights, the same question
codes. A wrong answer proposes changes other than the expected ones (the harm: a false
change the admin might accept); an answer that only asks (not understood, another question)
is counted apart, and so is no answer (the rules leave the sentence, a provider error).

    python -m nlp.eval                     # the rules alone
    python -m nlp.eval --provider fake     # the model path, with the expected answers
    python -m nlp.eval --provider ollama   # the rules, then Ollama for the rest (NLP_OLLAMA_*)
    python -m nlp.eval --provider ollama --model qwen3.5:9b --json out.json   # with a summary
    python -m nlp.eval --provider groq --model-only   # Groq alone (GROQ_API_KEY), masked
    python -m nlp.eval --show wrong        # list the cases (wrong, none or all)

The rules' score is recorded in data/nlp/rules-score.json; a test holds it there (raise it
by commit when the rules improve).
"""

import argparse
import json
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from nlp import rules
from nlp.model import Aliases, FakeClient, ModelClient, with_model
from nlp.models import Interpretation, Target
from nlp.names import NameIndex, pseudonymize
from nlp.normalize import words
from nlp.providers import ProviderError, groq_from_env, ollama_from_env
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
Outcome = Literal["right", "wrong", "asked", "none"]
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
    seconds: float | None = None  # the time of a model's reading; None when it had no part
    error: str | None = None  # a provider error's code


@dataclass(frozen=True)
class Score:
    total: int
    right: int
    wrong: int
    asked: int
    by_lang: dict[str, tuple[int, int]]  # lang: (right, total)
    by_kind: dict[str, tuple[int, int]]  # kind: (right, total)
    seconds: tuple[float, ...] = ()  # each model reading
    errors: int = 0

    def as_json(self) -> dict[str, int]:
        return {"total": self.total, "right": self.right, "wrong": self.wrong, "asked": self.asked}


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
    if same:
        return "right"
    return "wrong" if got.changes else "asked"


def kind(case: Case) -> str:
    """What a case is about: its change types, or the question it should raise."""
    types = sorted({c.type for c in case.expected.changes})
    return "+".join(types) if types else "question:" + "+".join(sorted(case.expected.questions))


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
        start = time.perf_counter()
        try:
            got, error = reader(case, instance), None
        except ProviderError as exc:
            got, error = None, exc.code
        seconds = time.perf_counter() - start
        by_model = error is not None or (got is not None and got.provider != "rules")
        outcome = judge(case, got, instance)
        results.append(Result(case, outcome, got, seconds if by_model else None, error))
    return results


def score(results: Sequence[Result]) -> Score:
    by_lang: dict[str, tuple[int, int]] = {}
    by_kind: dict[str, tuple[int, int]] = {}
    for r in results:
        for table, key in ((by_lang, r.case.lang), (by_kind, kind(r.case))):
            right, total = table.get(key, (0, 0))
            table[key] = (right + (r.outcome == "right"), total + 1)
    return Score(
        total=len(results),
        right=sum(r.outcome == "right" for r in results),
        wrong=sum(r.outcome == "wrong" for r in results),
        asked=sum(r.outcome == "asked" for r in results),
        by_lang=by_lang,
        by_kind=by_kind,
        seconds=tuple(r.seconds for r in results if r.seconds is not None),
        errors=sum(r.error is not None for r in results),
    )


def summary(s: Score, provider: str, model: str | None, model_only: bool) -> dict[str, object]:
    """What a benchmark keeps of a run (docs/benchmarks.md): no sentence, no answer."""
    return {
        "provider": provider,
        "model": model,
        "model_only": model_only,
        **s.as_json(),
        "none": s.total - s.right - s.wrong - s.asked,
        "errors": s.errors,
        "by_lang": {k: list(v) for k, v in sorted(s.by_lang.items())},
        "by_kind": {k: list(v) for k, v in sorted(s.by_kind.items())},
        "model_calls": len(s.seconds),
        "seconds_mean": round(sum(s.seconds) / len(s.seconds), 2) if s.seconds else None,
        "seconds_max": round(max(s.seconds), 2) if s.seconds else None,
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m nlp.eval", description=__doc__.split("\n")[0])
    parser.add_argument("--provider", choices=["rules", "fake", "ollama", "groq"], default="rules")
    parser.add_argument("--model-only", action="store_true", help="without the rules first")
    parser.add_argument("--model", help="the model's name (else NLP_OLLAMA_MODEL, NLP_GROQ_MODEL)")
    parser.add_argument("--show", choices=["wrong", "asked", "none", "all"])
    parser.add_argument("--json", type=Path, help="write the summary there")
    args = parser.parse_args(argv)
    cases, instance = load_cases(), load_instance()
    client: ModelClient | Mapping[Target, ModelClient] | None
    match args.provider:
        case "fake":
            client = expected_answers(cases, instance)
        case "ollama":
            client = ollama_from_env()
            if args.model:
                client = replace(client, model=args.model)
        case "groq":
            if (groq := groq_from_env()) is None:
                parser.error("GROQ_API_KEY is not set")
            client = replace(groq, model=args.model) if args.model else groq
        case _:
            client = None
    reader = rules_reader if client is None else model_reader(client)
    if client is not None and not args.model_only:
        reader = chain(rules_reader, reader)
    results = evaluate(reader, cases, instance)
    s = score(results)
    model = getattr(client, "model", None)
    out = summary(s, args.provider, model, args.model_only)
    print(
        f"{args.provider}{f' ({model})' if model else ''}: {s.right}/{s.total} right, "
        f"{s.wrong} wrong, {s.asked} asked instead, {out['none']} without answer"
        f"{f' ({s.errors} provider errors)' if s.errors else ''}"
    )
    for table in (s.by_lang, s.by_kind):
        for key, (right, total) in sorted(table.items()):
            print(f"  {key:<40} {right:>3}/{total}")
    if s.seconds:
        print(
            f"  model: {len(s.seconds)} readings, {out['seconds_mean']} s mean, "
            f"{out['seconds_max']} s max"
        )
    if args.json:
        args.json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    if args.show:
        for r in results:
            if args.show == "all" or r.outcome == args.show:
                got = "-" if r.got is None else r.got.model_dump_json(exclude={"provider"})
                print(f"{r.case.id} [{r.outcome}] {r.case.sentence}\n    got {got}")


if __name__ == "__main__":
    main()
