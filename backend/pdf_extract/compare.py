"""Diagnosis of the current timetable and its comparison with generated ones (phase B).

Two scenarios are generated on the same instance as the current timetable:

- **Libre**: the known constraints only (no unavailability: the PDF has none);
- **Prudent**: each teacher teaches only on the days they teach today, a stand-in for the
  real unavailabilities, so that the comparison is fair.

Metrics are per week (the mean of weeks A and B when there are fortnightly sessions). A
student is an atom: a subgroup, or a group without subgroups. A gap is a free period between
two sessions of the same day (the lunch break is not a period). "Late" is the last period of
the day (16:30-18:00).
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from statistics import mean

from solver.models import Day, Instance, TimeSlot, Week
from solver.result import Assignment, ScoreReport
from solver.score import score
from solver.verify import Violation, reach

AFTERNOON = 3  # first period after the lunch break


def prudent(instance: Instance, current: Iterable[Assignment]) -> Instance:
    """The instance, each teacher unavailable on the days they do not teach today."""
    teacher_of = {lesson.id: lesson.teacher_id for lesson in instance.lessons}
    days: defaultdict[str, set[Day]] = defaultdict(set)
    for a in current:
        days[teacher_of[a.lesson_id]].add(a.day)
    grid = instance.grid
    data = instance.model_dump(mode="json")
    for teacher in data["teachers"]:
        closed = [d for d in grid.days if d not in days[teacher["id"]]]
        teacher["unavailable"] = [
            TimeSlot(day=d, period=p).model_dump(mode="json")
            for d in closed
            for p in range(len(grid.periods))
        ]
    return Instance.model_validate(data)


@dataclass(frozen=True)
class Metrics:
    """One timetable, per week."""

    score: float
    score_base: float  # without the late-slot and Saturday criteria (comparable with before)
    group_gap: float  # score criteria, counts
    teacher_gap: float
    teacher_day: float
    lesson_spread: float
    late_slot: float
    saturday_periods: float  # the SATURDAY criterion
    student_gaps: float  # mean gaps of a student (atom)
    student_gaps_max: float
    students_with_gaps: float  # share of students with at least one gap
    student_days: float  # mean days of presence of a student
    teacher_days: float  # mean days of presence of a teacher
    teacher_gaps: float  # mean gaps of a teacher
    room_occupancy: float  # share of room periods used
    rooms_used: float
    session_periods: float  # periods of sessions held
    late: float  # periods of sessions held in the last period of the day
    saturday: float  # periods of sessions held on Saturday
    saturday_afternoon: float


def metrics(instance: Instance, assignments: Sequence[Assignment]) -> Metrics:
    report = score(instance, assignments)
    weeks = _weeks(instance)
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    reaches = reach(instance)
    atoms = {atom for r in reaches.values() for atom in r.atoms}
    teachers = {lesson.teacher_id for lesson in instance.lessons}
    late = len(instance.grid.periods) - 1

    totals: defaultdict[str, float] = defaultdict(float)
    gaps_per_atom: defaultdict[tuple[str, str], float] = defaultdict(float)
    rooms_used: set[str] = set()
    for week in weeks:
        busy: defaultdict[tuple[str, str], defaultdict[Day, set[int]]] = defaultdict(
            lambda: defaultdict(set)
        )
        rooms: set[tuple[str, Day, int]] = set()
        for a in assignments:
            if a.week not in (None, week):
                continue
            lesson = lessons[a.lesson_id]
            periods = range(a.start_period, a.start_period + lesson.duration)
            for key in (("teacher", lesson.teacher_id), *reaches[a.lesson_id].atoms):
                busy[key][a.day].update(periods)
            rooms.update((a.room_id, a.day, p) for p in periods)
            rooms_used.add(a.room_id)
            totals["session_periods"] += len(periods)
            totals["late"] += late in periods
            totals["saturday"] += len(periods) * (a.day == Day.SAT)
            totals["saturday_afternoon"] += sum(p >= AFTERNOON for p in periods) * (
                a.day == Day.SAT
            )
        for atom in atoms:
            gaps = _gaps(busy[atom])
            gaps_per_atom[atom] += gaps
            totals["student_days"] += len(busy[atom])
        for teacher in teachers:
            totals["teacher_days"] += len(busy[("teacher", teacher)])
            totals["teacher_gaps"] += _gaps(busy[("teacher", teacher)])
        totals["room_periods"] += len(rooms)

    n = len(weeks)
    count = {c.criterion.value: c.count / n for c in report.criteria}
    added = sum(c.penalty for c in report.criteria if c.criterion.value in _ADDED)
    capacity = len(instance.rooms) * len(instance.grid.days) * len(instance.grid.periods)
    return Metrics(
        score=report.total / report.weeks,
        score_base=(report.total - added) / report.weeks,
        group_gap=count.get("GROUP_GAP", 0),
        teacher_gap=count.get("TEACHER_GAP", 0),
        teacher_day=count.get("TEACHER_DAY", 0),
        lesson_spread=count.get("LESSON_SPREAD", 0),
        late_slot=count.get("LATE_SLOT", 0),
        saturday_periods=count.get("SATURDAY", 0),
        student_gaps=sum(gaps_per_atom.values()) / n / max(len(atoms), 1),
        student_gaps_max=max(gaps_per_atom.values(), default=0) / n,
        students_with_gaps=sum(g > 0 for g in gaps_per_atom.values()) / max(len(atoms), 1),
        student_days=totals["student_days"] / n / max(len(atoms), 1),
        teacher_days=totals["teacher_days"] / n / max(len(teachers), 1),
        teacher_gaps=totals["teacher_gaps"] / n / max(len(teachers), 1),
        room_occupancy=totals["room_periods"] / n / capacity,
        rooms_used=len(rooms_used),
        session_periods=totals["session_periods"] / n,
        late=totals["late"] / n,
        saturday=totals["saturday"] / n,
        saturday_afternoon=totals["saturday_afternoon"] / n,
    )


_ADDED = ("LATE_SLOT", "SATURDAY")  # criteria added in phase B


def _weeks(instance: Instance) -> tuple[Week | None, ...]:
    return (Week.A, Week.B) if any(x.fortnightly_sessions for x in instance.lessons) else (None,)


def _gaps(days: dict[Day, set[int]]) -> int:
    return sum(max(p) - min(p) + 1 - len(p) for p in days.values() if p)


def worst_atom(instance: Instance, assignments: Sequence[Assignment]) -> str:
    """The student (atom id) with the most gaps, then the most sessions: a concrete example."""
    gaps: defaultdict[str, int] = defaultdict(int)
    for penalty in score(instance, assignments).penalties:
        if penalty.criterion.value == "GROUP_GAP":
            gaps[penalty.subgroup_id or penalty.group_id or ""] += 1
    sessions: defaultdict[str, int] = defaultdict(int)
    reaches = reach(instance)
    for a in assignments:
        for _, atom in reaches[a.lesson_id].atoms:
            sessions[atom] += 1
    return max(sorted(sessions), key=lambda atom: (gaps[atom], sessions[atom]))


def busiest_teacher(instance: Instance, assignments: Sequence[Assignment]) -> str:
    """The teacher present on the most days: a concrete example."""
    teacher_of = {lesson.id: lesson.teacher_id for lesson in instance.lessons}
    days: defaultdict[str, set[Day]] = defaultdict(set)
    for a in assignments:
        days[teacher_of[a.lesson_id]].add(a.day)
    return max(sorted(days), key=lambda t: len(days[t]))


def timetable(
    instance: Instance, assignments: Sequence[Assignment], *, atom: str = "", teacher: str = ""
) -> str:
    """A week as a Markdown table (periods x days), for one student or one teacher."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    subjects = {s.id: s.name for s in instance.subjects}
    reaches = reach(instance)
    cells: defaultdict[tuple[Day, int], list[str]] = defaultdict(list)
    for a in sorted(assignments, key=lambda a: (a.day, a.start_period, a.week or "")):
        lesson = lessons[a.lesson_id]
        mine = (
            lesson.teacher_id == teacher
            if teacher
            else any(node[1] == atom for node in reaches[a.lesson_id].atoms)
        )
        if not mine:
            continue
        name = subjects[lesson.subject_id]
        label = f"{name[:24]}{'…' if len(name) > 24 else ''} ({lesson.kind}, {a.room_id})"
        if a.week:
            label += f" sem. {a.week}"
        for p in range(a.start_period, a.start_period + lesson.duration):
            cells[(a.day, p)].append(label)
    grid = instance.grid
    head = "| | " + " | ".join(str(d) for d in grid.days) + " |"
    rows = [head, "|---" * (len(grid.days) + 1) + "|"]
    for p, period in enumerate(grid.periods):
        start, end = period.start.strftime("%Hh%M"), period.end.strftime("%Hh%M")
        line = " | ".join("<br>".join(cells[(d, p)]) for d in grid.days)
        rows.append(f"| {start}-{end} | {line} |")
    return "\n".join(rows)


ROWS: list[tuple[str, str, str]] = [  # field, label, format
    ("score", "Score total (par semaine)", ".1f"),
    ("score_base", "  dont hors tardif et samedi (comparable à avant)", ".1f"),
    ("student_gaps", "Trous par étudiant (moyenne)", ".2f"),
    ("student_gaps_max", "Trous de l'étudiant le plus touché", ".1f"),
    ("students_with_gaps", "Étudiants avec au moins un trou", ".0%"),
    ("student_days", "Jours de présence par étudiant", ".2f"),
    ("teacher_days", "Jours de présence par enseignant", ".2f"),
    ("teacher_gaps", "Trous par enseignant (moyenne)", ".2f"),
    ("room_occupancy", "Occupation des salles", ".1%"),
    ("rooms_used", "Salles utilisées", ".0f"),
    ("late", "Périodes de séance en créneau tardif (16h30-18h)", ".1f"),
    ("saturday", "Périodes de séance le samedi", ".1f"),
    ("saturday_afternoon", "  dont samedi après-midi", ".1f"),
    ("session_periods", "Périodes de séance (contrôle : identique)", ".1f"),
    ("group_gap", "Critère GROUP_GAP (nombre)", ".1f"),
    ("teacher_gap", "Critère TEACHER_GAP (nombre)", ".1f"),
    ("teacher_day", "Critère TEACHER_DAY (nombre)", ".1f"),
    ("lesson_spread", "Critère LESSON_SPREAD (nombre)", ".1f"),
    ("late_slot", "Critère LATE_SLOT (nombre)", ".1f"),
    ("saturday_periods", "Critère SATURDAY (nombre)", ".1f"),
]
assert {r[0] for r in ROWS} == {f.name for f in fields(Metrics)}


def comparison_table(columns: dict[str, Metrics]) -> str:
    head = "| Indicateur | " + " | ".join(columns) + " |"
    rows = [head, "|---" * (len(columns) + 1) + "|"]
    for name, label, fmt in ROWS:
        values = " | ".join(format(getattr(m, name), fmt) for m in columns.values())
        rows.append(f"| {label} | {values} |")
    return "\n".join(rows)


@dataclass(frozen=True)
class Run:
    """One solve of a scenario: its metrics and its relative gap to the solver's bound."""

    metrics: Metrics
    gap: float  # (objective - bound) / objective


def spread(values: Sequence[float], fmt: str) -> str:
    """Mean [min - max] of the runs of one configuration."""
    return f"{mean(values):{fmt}} [{min(values):{fmt}} - {max(values):{fmt}}]"


def _value(run: Run, name: str) -> float:
    return run.gap if name == "gap" else float(getattr(run.metrics, name))


# The comparison over several seeds: every row but the controls, plus the gap to the bound.
SEED_ROWS = [r for r in ROWS if r[0] not in ("session_periods", "rooms_used")] + [
    ("gap", "Écart à la borne", ".0%")
]
WEIGHT_ROWS = [  # the calibration: what the weights trade
    ("late", "Tardif", ".1f"),
    ("saturday", "Samedi", ".1f"),
    ("teacher_days", "Jours enseignant", ".2f"),
    ("student_days", "Jours étudiant", ".2f"),
    ("student_gaps", "Trous / étudiant", ".2f"),
    ("teacher_gaps", "Trous enseignant", ".2f"),
    ("score_base", "Score hors tardif/samedi", ".0f"),
    ("gap", "Écart à la borne", ".0%"),
]


def seeds_table(columns: Mapping[str, Sequence[Run]]) -> str:
    """Indicators in rows, scenarios in columns, each cell over the runs of its scenario."""
    head = "| Indicateur | " + " | ".join(columns) + " |"
    rows = [head, "|---" * (len(columns) + 1) + "|"]
    for name, label, fmt in SEED_ROWS:
        cells = " | ".join(
            spread([_value(r, name) for r in runs], fmt) for runs in columns.values()
        )
        rows.append(f"| {label.strip()} | {cells} |")
    return "\n".join(rows)


def weights_table(settings: Mapping[str, Sequence[Run]]) -> str:
    """One row per weight setting, each cell over its runs."""
    rows = ["| Poids | " + " | ".join(h for _, h, _ in WEIGHT_ROWS) + " |"]
    rows.append("|---" * (len(WEIGHT_ROWS) + 1) + "|")
    for setting, runs in settings.items():
        cells = " | ".join(spread([_value(r, n) for r in runs], f) for n, _, f in WEIGHT_ROWS)
        rows.append(f"| {setting} | {cells} |")
    return "\n".join(rows)


def worse_on_late_or_saturday(current: Metrics, generated: Metrics) -> list[str]:
    """What the user asked to flag: a generated timetable worse than today on these points."""
    worse = []
    if generated.late > current.late:
        worse.append(f"créneau tardif : {generated.late:.1f} périodes contre {current.late:.1f}")
    if generated.saturday > current.saturday:
        worse.append(f"samedi : {generated.saturday:.1f} périodes contre {current.saturday:.1f}")
    if generated.saturday_afternoon > current.saturday_afternoon:
        worse.append(
            f"samedi après-midi : {generated.saturday_afternoon:.1f} périodes "
            f"contre {current.saturday_afternoon:.1f}"
        )
    return worse


def violations_summary(violations: Sequence[Violation]) -> dict[str, int]:
    found: defaultdict[str, int] = defaultdict(int)
    for v in violations:
        found[v.kind.value] += 1
    return dict(found)


def criteria_lines(report: ScoreReport) -> list[str]:
    return [
        f"- {c.criterion.value} : {c.count / report.weeks:g} x {c.weight} = "
        f"{c.penalty / report.weeks:g} par semaine"
        for c in report.criteria
    ]
