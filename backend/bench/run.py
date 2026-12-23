"""Benchmark the solver on realistic instances and write docs/benchmarks.md.

    python -m bench.run [--sizes S M L] [--seeds 1 2 3] [--modes auto direct]
                        [--time-limit 120] [--workers 8] [--block NAME]

One solve per (size, seed, mode). The progress callback records every improving solution, so
the objective at each checkpoint (10 s, 30 s, ...) comes from that single run. Only the
part of docs/benchmarks.md between the bench markers is rewritten; the rest (analysis,
conclusion) is kept. ``--block u`` writes between the ``bench-u`` markers instead, so
each table is measured on its own.
"""

import argparse
import io
import os
import platform
import sys
import time
from dataclasses import dataclass
from datetime import date
from importlib.metadata import version
from pathlib import Path

from bench.realistic import Size, generate
from solver.cpsat import solve
from solver.render import gap_pct
from solver.result import Progress, SolveMode, SolveStatus
from solver.score import score
from solver.verify import verify

DOC = Path(__file__).resolve().parents[2] / "docs" / "benchmarks.md"


def markers(block: str | None) -> tuple[str, str]:
    name = "bench" if block is None else f"bench-{block}"
    return f"<!-- {name}:start -->", f"<!-- {name}:end -->"


@dataclass(frozen=True)
class RunResult:
    size: Size
    seed: int
    mode: SolveMode  # requested
    used_mode: SolveMode
    fallback: bool
    sessions: int
    variables: int
    constraints: int
    build_s: float
    first_solution_s: float | None
    checkpoints: dict[float, int | None]
    status: SolveStatus
    objective: int | None
    bound: int | None
    planted_score: int
    violations: int


def run_one(
    size: Size,
    seed: int,
    mode: SolveMode,
    time_limit: float,
    workers: int,
    checkpoints: list[float],
) -> RunResult:
    case = generate(size, seed)
    events: list[Progress] = []
    started = time.perf_counter()
    result = solve(
        case.instance,
        time_limit_s=time_limit,
        seed=seed,
        num_workers=workers,
        on_solution=events.append,
        mode=mode,
    )
    total_s = time.perf_counter() - started

    def objective_at(t: float) -> int | None:
        # After a fallback, only events of the mode that produced the result count.
        found = [e.objective_value for e in events if e.elapsed_s <= t and e.mode is result.mode]
        return found[-1] if found else None

    violations = verify(case.instance, result.assignments) if result.status.has_solution else []
    if result.score is not None and result.objective_value is not None:
        assert result.objective_value >= result.score.total, "objective below the real score"
    return RunResult(
        size=size,
        seed=seed,
        mode=mode,
        used_mode=result.mode,
        fallback=result.fallback_used,
        sessions=case.stats.sessions,
        variables=result.stats.num_variables,
        constraints=result.stats.num_constraints,
        build_s=total_s - result.solve_time_s,
        first_solution_s=next((e.elapsed_s for e in events if e.mode is result.mode), None),
        checkpoints={t: objective_at(t) for t in checkpoints},
        status=result.status,
        objective=result.objective_value,
        bound=result.best_bound,
        planted_score=score(case.instance, case.solution).total,
        violations=len(violations),
    )


def _fmt(value: int | float | None, digits: int = 1) -> str:
    if value is None:
        return "-"
    return f"{value:.{digits}f}" if isinstance(value, float) else str(value)


def render(results: list[RunResult], args: argparse.Namespace) -> str:
    cps = args.checkpoints
    header = (
        [
            "Taille",
            "Seed",
            "Mode",
            "Repli",
            "Séances",
            "Variables",
            "Contraintes",
            "Construction (s)",
            "1re sol. (s)",
        ]
        + [f"Obj @{t:g} s" for t in cps]
        + ["Statut final", "Borne", "Gap", "Score planté", "verify"]
    )
    lines = [
        f"_Mesuré le {date.today():%Y-%m-%d} - limite {args.time_limit:g} s, "
        f"{args.workers} workers, seeds {', '.join(map(str, args.seeds))}, "
        f"modes {', '.join(m.value for m in args.modes)}._",
        "",
        f"Machine : {platform.processor() or platform.machine()}, {os.cpu_count()} cœurs logiques, "
        f"{platform.system()} {platform.release()}, Python {platform.python_version()}, "
        f"OR-Tools {version('ortools')}.",
        "",
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    for r in results:
        gap = (
            f"{gap_pct(r.objective, r.bound):.1f} %"
            if r.objective is not None and r.bound is not None
            else "-"
        )
        row = (
            [r.size.value, str(r.seed), r.mode.value, "oui" if r.fallback else "non"]
            + [str(r.sessions), str(r.variables), str(r.constraints)]
            + [_fmt(r.build_s), _fmt(r.first_solution_s)]
            + [_fmt(r.checkpoints[t]) for t in cps]
            + [r.status.value, _fmt(r.bound), gap, str(r.planted_score)]
            + ["OK" if r.violations == 0 else f"{r.violations} violations"]
        )
        lines.append("| " + " | ".join(row) + " |")
    can_fall_back = [r for r in results if r.mode is SolveMode.AUTO]
    if can_fall_back:
        fallbacks = sum(r.fallback for r in can_fall_back)
        lines += [
            "",
            f"Replis sur le modèle direct : {fallbacks} / {len(can_fall_back)} runs auto.",
        ]
    return "\n".join(lines)


def write_doc(table: str, name: str | None = None) -> None:
    start, end = markers(name)
    block = f"{start}\n{table}\n{end}"
    if DOC.exists():
        text = DOC.read_text(encoding="utf-8")
        if start in text and end in text:
            before, rest = text.split(start, 1)
            after = rest.split(end, 1)[1]
            DOC.write_text(before + block + after, encoding="utf-8", newline="\n")
            return
        DOC.write_text(text.rstrip("\n") + f"\n\n{block}\n", encoding="utf-8", newline="\n")
        return
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(f"# Benchmarks du solveur\n\n{block}\n", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="python -m bench.run", description=__doc__)
    parser.add_argument("--sizes", type=Size, nargs="+", default=list(Size))
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument(
        "--modes", type=SolveMode, nargs="+", default=[SolveMode.AUTO, SolveMode.DIRECT]
    )
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--checkpoints", type=float, nargs="+", default=[10.0, 30.0, 120.0])
    parser.add_argument("--no-write", action="store_true", help="print the table only")
    parser.add_argument("--block", help="write between the bench-BLOCK markers (e.g. u)")
    args = parser.parse_args(argv)

    results = []
    for size in args.sizes:
        for seed in args.seeds:
            for mode in args.modes:
                print(f"size {size} seed {seed} mode {mode} ...", file=sys.stderr, flush=True)
                r = run_one(size, seed, mode, args.time_limit, args.workers, args.checkpoints)
                print(
                    f"  {r.status} ({r.used_mode}{', fallback' if r.fallback else ''}) "
                    f"objective {r.objective} bound {r.bound} "
                    f"first solution {_fmt(r.first_solution_s)} s, violations {r.violations}",
                    file=sys.stderr,
                    flush=True,
                )
                results.append(r)

    table = render(results, args)
    print(table)
    if not args.no_write:
        write_doc(table, args.block)
        print(f"written to {DOC}", file=sys.stderr)
    return 1 if any(r.violations for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
