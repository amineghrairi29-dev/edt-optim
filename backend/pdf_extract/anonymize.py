"""Stable pseudonyms for teachers (ENS-001...) and rooms (SAL-001...).

The table maps each real name to its pseudonym. It lives in ``private/`` (ignored by git) and
is reused and extended from one run to the next: a teacher keeps their pseudonym when the
timetable is read again or another semester is read. New names are numbered after the
largest number in use, in sorted order, so the same input always gives the same table.
``tests/test_private_data.py`` looks for every real name of this table in the repository.
"""

import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


def name_key(printed: str) -> str:
    """One key per name: compatibility forms (Arabic presentation forms) and spacing folded."""
    return " ".join(unicodedata.normalize("NFKC", printed).split())


@dataclass
class Pseudonyms:
    teachers: dict[str, str] = field(default_factory=dict)  # real name key -> "ENS-001"
    rooms: dict[str, str] = field(default_factory=dict)  # real room name -> "SAL-001"

    @classmethod
    def load(cls, path: Path) -> Pseudonyms:
        if not path.exists():
            return cls()
        data = json.loads(path.read_text("utf-8"))
        return cls(teachers=dict(data["teachers"]), rooms=dict(data["rooms"]))

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"teachers": self.teachers, "rooms": self.rooms}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")

    def assign(self, teachers: set[str], rooms: set[str]) -> None:
        """Give a pseudonym to every name not in the table yet."""
        _extend(self.teachers, {name_key(t) for t in teachers}, "ENS")
        _extend(self.rooms, rooms, "SAL")

    def teacher(self, printed: str) -> str:
        return self.teachers[name_key(printed)]

    def room(self, printed: str) -> str:
        return self.rooms[printed]


def _extend(table: dict[str, str], names: set[str], prefix: str) -> None:
    used = max((int(p.rsplit("-", 1)[1]) for p in table.values()), default=0)
    for name in sorted(names - table.keys()):
        used += 1
        table[name] = f"{prefix}-{used:03d}"
