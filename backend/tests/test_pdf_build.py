"""Instance and current timetable built from raw sessions (pdf_extract.build, .anonymize)."""

import json
from datetime import time
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from pdf_extract.anonymize import Pseudonyms, name_key
from pdf_extract.build import WEIGHTS, Built, Exclusion, build, periods_of, section_name
from pdf_extract.extract import Extraction, RawSession, extract
from solver.models import Day, SessionKind, Week
from solver.verify import verify

SAMPLE = Path(__file__).parent / "data" / "pdf_sample.pdf"


@pytest.fixture(scope="module")
def built() -> Built:
    return build(extract(SAMPLE), Pseudonyms())


def _raw(group: str, day: Day, start: time, end: time, **kw: object) -> RawSession:
    values: dict[str, object] = {
        "page": 1, "group": group, "day": day, "start": start, "end": end, "subject": "Cours",
        "teacher": "T", "room": "Salle 01", "kind": SessionKind.TD, "fortnightly": False,
        "subgroup": None,
    }  # fmt: skip
    values.update(kw)
    return RawSession(**values)  # type: ignore[arg-type]


def test_the_sample_gives_a_valid_instance_and_timetable(built: Built) -> None:
    i = built.instance
    assert built.occurrences == 10  # the shared lecture once, not three times
    assert len(built.current) == 8
    assert [(e.reason, e.occurrence.subject) for e in built.excluded] == [
        # printed alike on two of the three groups' pages: one session for both
        (Exclusion.PARTIAL_SECTION, "Gestion"),
        (Exclusion.OFF_GRID, "Atelier"),
    ]
    assert verify(i, built.current) == []
    assert {(s.day, s.period) for s in i.grid.closed} == {(Day.SAT, p) for p in (3, 4, 5)}
    assert (i.weights.late_slot, i.weights.saturday) == (WEIGHTS.late_slot, WEIGHTS.saturday)
    assert WEIGHTS.late_slot > 0 and WEIGHTS.saturday > 0
    assert [s.name for s in i.sections] == ["1 Tst 1x"]
    assert {(g.id, g.size) for g in i.groups} == {("1_Tst_11", None), ("1_Tst_12", 30),
                                                  ("1_Tst_13", 30)}  # fmt: skip
    assert {s.id for s in i.subgroups} == {"1_Tst_11_A", "1_Tst_11_B"}
    assert len(i.teachers) == 6 and len(i.lessons) == 8


def test_audiences_and_rhythms(built: Built) -> None:
    i = built.instance
    subject = {s.id: s.name for s in i.subjects}
    lessons = {(subject[x.subject_id], x.section_id or x.group_id or x.subgroup_id): x
               for x in i.lessons}  # fmt: skip
    shared = lessons[("Matière commune", i.sections[0].id)]
    assert (shared.kind, shared.room_kind, shared.sessions_per_week) == (SessionKind.C, "amphi", 1)
    assert lessons[("Réseaux", "1_Tst_11_A")].fortnightly_sessions == 1
    assert lessons[("Réseaux", "1_Tst_11_B")].fortnightly_sessions == 1
    assert lessons[("Projet", "1_Tst_12")].duration == 2  # a 3-hour block
    assert lessons[("Anglais", "1_Tst_11")].room_kind == "language_lab"


def test_fortnightly_sessions_that_would_collide_alternate(built: Built) -> None:
    weeks = sorted(a.week for a in built.current if a.week is not None)
    assert weeks == [Week.A, Week.B]  # Réseaux, subgroups A and B: same teacher, same room
    assert (built.fortnightly, built.weeks_b) == (2, 1)


def test_room_capacity_is_the_largest_audience_held_today(built: Built) -> None:
    capacity = {r.kind: r.capacity for r in built.instance.rooms}
    assert capacity["amphi"] == 90  # the three groups of the section
    assert capacity["lab_info"] == 15  # a subgroup


def test_pseudonyms_replace_every_name(built: Built) -> None:
    i = built.instance
    assert [t.id for t in i.teachers] == [f"ENS-{n:03d}" for n in range(1, 7)]
    assert all(t.name == t.id for t in i.teachers)
    assert [r.id for r in i.rooms] == [f"SAL-{n:03d}" for n in range(1, 8)]
    assert all(r.name == r.id for r in i.rooms)


def test_pseudonyms_are_stable_and_extended(tmp_path: Path) -> None:
    path = tmp_path / "pseudonyms.json"
    first = Pseudonyms()
    first.assign(teachers={"b", "a"}, rooms={"Salle 02"})
    first.save(path)
    again = Pseudonyms.load(path)
    again.assign(teachers={"c", "a"}, rooms={"Amphi 01", "Salle 02"})
    assert again.teachers == {"a": "ENS-001", "b": "ENS-002", "c": "ENS-003"}
    assert again.rooms == {"Salle 02": "SAL-001", "Amphi 01": "SAL-002"}
    assert json.loads(path.read_text("utf-8"))["teachers"] == {"a": "ENS-001", "b": "ENS-002"}


def test_a_name_has_one_key_whatever_its_printed_forms() -> None:
    # Arabic presentation forms (as a PDF prints them) and the plain letters
    assert name_key("\ufe8d\ufedf  \ufee3") == name_key("\u0627\u0644 \u0645")


@pytest.mark.parametrize(
    ("group", "section"),
    [("1 IAG 12", "1 IAG 1x"), ("1 IAG 21", "1 IAG 2x"), ("3 Mkg 2", "3 Mkg"),
     ("3 Log Pro 1", "3 Log Pro"), ("1MP IDM", "1MP IDM")],
)  # fmt: skip
def test_sections_come_from_the_printed_names(group: str, section: str) -> None:
    assert section_name(group) == section


def test_grid_periods() -> None:
    assert periods_of(time(8), time(9, 30)) == (0, 1)
    assert periods_of(time(14, 55), time(18)) == (4, 2)  # a 3-hour block
    assert periods_of(time(11, 10), time(14, 55)) is None  # over the lunch break
    assert periods_of(time(9, 40), time(11, 40)) is None  # off the grid


def test_part_of_a_section_is_excluded() -> None:
    mon = Day.MON
    raw = [
        _raw(g, mon, time(8), time(9, 30), kind=SessionKind.C, room="Amphi 01")
        for g in ("1 X 11", "1 X 12")
    ] + [_raw("1 X 13", Day.TUE, time(8), time(9, 30))]
    built = build(Extraction(pages=3, sessions=raw), Pseudonyms())
    assert [e.reason for e in built.excluded] == [Exclusion.PARTIAL_SECTION]
    assert len(built.current) == 1


def test_a_lesson_held_twice_a_day_today_becomes_two_lessons() -> None:
    raw = [
        _raw("1 X 11", Day.MON, time(8), time(9, 30)),
        _raw("1 X 11", Day.MON, time(9, 40), time(11, 10)),
        _raw("1 X 11", Day.TUE, time(8), time(9, 30)),
    ]
    built = build(Extraction(pages=1, sessions=raw), Pseudonyms())
    assert sorted(x.sessions_per_week for x in built.instance.lessons) == [1, 2]
    assert built.split_lessons == 1
    assert verify(built.instance, built.current) == []
