"""Solve a timetable instance from the command line.

    python -m solver.cli instance.json [--time-limit 60] [--workers 8] [--seed 0]
                         [--mode auto|two_phase|direct]
                         [--output result.json] [--view group|teacher|room]

Exit codes: 0 solved and verified, 1 verification failed, 2 invalid input, 3 no solution.
"""

import argparse
import io
import sys
from pathlib import Path

from pydantic import ValidationError

from solver.cpsat import solve
from solver.models import Instance
from solver.render import (
    View,
    gap_pct,
    render_score,
    render_summary,
    render_timetable,
    render_violations,
)
from solver.result import Progress, SolveMode
from solver.verify import verify

EXIT_OK, EXIT_VIOLATION, EXIT_INPUT, EXIT_NO_SOLUTION = 0, 1, 2, 3


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="python -m solver.cli",
        description="Solve a timetable instance and print the result.",
    )
    parser.add_argument("instance", type=Path, help="instance JSON file")
    parser.add_argument("--time-limit", type=float, default=60.0, help="seconds (default 60)")
    parser.add_argument("--workers", type=int, default=8, help="CP-SAT workers (default 8)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--mode", type=SolveMode, choices=list(SolveMode), default=SolveMode.AUTO)
    parser.add_argument("--output", type=Path, help="write the SolveResult as JSON")
    parser.add_argument("--view", type=View, choices=list(View), default=View.GROUP)
    args = parser.parse_args(argv)

    try:
        instance = Instance.model_validate_json(args.instance.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"error: cannot read {args.instance}: {exc}", file=sys.stderr)
        return EXIT_INPUT
    except ValidationError as exc:
        print(f"error: invalid instance {args.instance}\n{exc}", file=sys.stderr)
        return EXIT_INPUT

    print(
        f"{args.instance}: {len(instance.teachers)} teachers, {len(instance.rooms)} rooms, "
        f"{len(instance.groups)} groups, {len(instance.lessons)} lessons, "
        f"{_sessions(instance)}",
        file=sys.stderr,
    )

    def show_progress(p: Progress) -> None:
        gap = gap_pct(p.objective_value, p.best_bound)
        print(
            f"  {p.elapsed_s:7.2f} s  {p.mode:<9}  objective {p.objective_value:>7}  "
            f"bound {p.best_bound:>7}  gap {gap:5.1f} %",
            file=sys.stderr,
            flush=True,
        )

    result = solve(
        instance,
        time_limit_s=args.time_limit,
        seed=args.seed,
        num_workers=args.workers,
        on_solution=show_progress,
        mode=args.mode,
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            result.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
        )

    print(render_summary(result))
    if not result.status.has_solution:
        return EXIT_NO_SOLUTION

    if result.score is not None:
        print()
        print(render_score(result.score))
    print()
    print(render_timetable(instance, result.assignments, args.view))
    print()
    violations = verify(instance, result.assignments)
    print(render_violations(violations))
    return EXIT_VIOLATION if violations else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())


def _sessions(instance: Instance) -> str:
    weekly = sum(ls.sessions_per_week for ls in instance.lessons)
    fortnightly = sum(ls.fortnightly_sessions for ls in instance.lessons)
    if not fortnightly:
        return f"{weekly} sessions"
    return f"{weekly} weekly sessions, {fortnightly} fortnightly"
