"""Write the API's OpenAPI document to a file, without starting a server.

python -m app.export_openapi ../frontend/openapi.json

The frontend generates its TypeScript types from this file; CI fails if it is out of date.
"""

import json
import sys
from pathlib import Path

from app.main import app


def render() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m app.export_openapi OUTPUT", file=sys.stderr)
        return 2
    Path(argv[0]).write_text(render(), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
