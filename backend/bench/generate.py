"""Write a realistic instance as JSON.

python -m bench.generate --size M --seed 1 -o instance.json

data/samples/m.json was written this way, by an earlier generator: it is a fixed test
document now, not regenerated (the generator has changed since).
"""

import argparse
import sys
from pathlib import Path

from bench.realistic import Size, generate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.generate", description=__doc__)
    parser.add_argument("--size", type=Size, choices=list(Size), default=Size.M)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args(argv)

    case = generate(args.size, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        case.instance.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    s = case.stats
    instance = case.instance
    print(
        f"{args.output}: size {args.size}, seed {args.seed} - "
        f"{len(instance.teachers)} teachers, {len(instance.rooms)} rooms, "
        f"{len(instance.groups)} groups, {len(instance.lessons)} lessons, "
        f"{s.sessions} sessions ({s.periods} periods, {s.dropped_sessions} dropped), "
        f"teacher unavailability {s.teacher_unavailable_pct:.1f} %, avoid {s.avoid_pct:.1f} %",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
