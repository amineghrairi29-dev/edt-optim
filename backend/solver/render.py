"""Plain-text rendering of solve results (ASCII only, safe for any console)."""

from collections.abc import Sequence
from enum import StrEnum

from solver.models import Audiences, Day, Instance
from solver.result import Assignment, ScoreReport, SolveResult
from solver.verify import Violation

_DITTO = '"'


class View(StrEnum):
    GROUP = "group"  # one timetable per atom: a subgroup, or a group without subgroups
    TEACHER = "teacher"
    ROOM = "room"


def gap_pct(objective: int, bound: int) -> float:
    """Relative distance between the objective and the bound; 0 when the objective is 0."""
    return 0.0 if objective == 0 else 100 * (objective - bound) / objective


def render_summary(result: SolveResult) -> str:
    mode = f"{result.mode}" + (" (fallback from two_phase)" if result.fallback_used else "")
    lines = [
        f"status      {result.status}" + (f" ({result.reason})" if result.reason else ""),
        f"mode        {mode}",
        f"time        {result.solve_time_s:.2f} s",
        f"model       {result.stats.num_variables} variables, "
        f"{result.stats.num_constraints} constraints",
    ]
    if result.objective_value is not None and result.best_bound is not None:
        gap = gap_pct(result.objective_value, result.best_bound)
        lines += [
            f"objective   {result.objective_value}",
            f"best bound  {result.best_bound} (gap {gap:.1f} %)",
        ]
    return "\n".join(lines)


def render_score(report: ScoreReport, max_penalties: int = 10) -> str:
    """With a two-week cycle: counts of week A and B, and the total per week (average)."""
    two = report.weeks == 2
    header = ["criterion", "weight", *(["A", "B"] if two else []), "count", "penalty"]
    rows = [
        [
            c.criterion.value,
            str(c.weight),
            *([str(c.count_a), str(c.count_b)] if two else []),
            str(c.count),
            str(c.penalty),
        ]
        for c in report.criteria
    ]
    rows.append(["TOTAL", *[""] * (len(header) - 2), str(report.total)])
    if two:
        rows.append(["PER WEEK", *[""] * (len(header) - 2), f"{report.per_week:g}"])
    lines = [_table(header, rows, separators={len(report.criteria) - 1})]
    shown = report.penalties[:max_penalties]
    lines += [f"  - {p.message}" for p in shown]
    if len(report.penalties) > len(shown):
        lines.append(f"  ... and {len(report.penalties) - len(shown)} more")
    return "\n".join(lines)


def render_timetable(instance: Instance, assignments: Sequence[Assignment], view: View) -> str:
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    audiences = Audiences(instance)
    match view:
        case View.GROUP:
            groups = {g.id: g for g in instance.groups}
            subgroups = {s.id: s for s in instance.subgroups}
            entities = []
            for atom in audiences.atoms():
                if atom.level == "group":
                    group = groups[atom.id]
                    entities.append((atom.id, f"{group.name}, {group.size} students"))
                else:
                    sub = subgroups[atom.id]
                    name = f"{groups[sub.group_id].name} {sub.name}"
                    entities.append((atom.id, f"{name}, {sub.size} students"))
        case View.TEACHER:
            entities = [(t.id, t.name) for t in instance.teachers]
        case View.ROOM:
            entities = [
                (r.id, f"{r.name}, {r.kind}, capacity {r.capacity}") for r in instance.rooms
            ]

    # A slot may hold a fortnightly session of week A and another of week B.
    cells: dict[str, dict[tuple[Day, int], list[str]]] = {e: {} for e, _ in entities}
    for a in sorted(assignments, key=lambda a: a.week or ""):
        lesson = lessons[a.lesson_id]
        subject = f"{lesson.subject_id} {lesson.kind}" + (f" Q-{a.week}" if a.week else "")
        audience = lesson.audience.id
        match view:
            case View.GROUP:
                resolved = audiences.resolve(lesson.audience)
                owners = [atom.id for atom in resolved.atoms] if resolved else []
                text = f"{subject} {lesson.teacher_id} @{a.room_id}"
            case View.TEACHER:
                owners, text = [lesson.teacher_id], f"{subject} {audience} @{a.room_id}"
            case View.ROOM:
                owners, text = [a.room_id], f"{subject} {audience} {lesson.teacher_id}"
        for owner in owners:
            for offset in range(lesson.duration):
                cells[owner].setdefault((a.day, a.start_period + offset), []).append(
                    text if offset == 0 else _DITTO
                )

    days = list(instance.grid.days)
    block_ends = {block[-1] for block in instance.grid.blocks[:-1]}
    blocks = []
    for entity_id, label in entities:
        rows = [
            [f"{period.start:%H:%M}-{period.end:%H:%M}"]
            + [" / ".join(cells[entity_id].get((day, p), [])) for day in days]
            for p, period in enumerate(instance.grid.periods)
        ]
        table = _table(["period", *[d.value for d in days]], rows, separators=block_ends)
        blocks.append(f"{entity_id} - {label}\n{table}")
    return "\n\n".join(blocks)


def render_violations(violations: Sequence[Violation]) -> str:
    if not violations:
        return "verify: OK (0 violation)"
    lines = [f"verify: FAILED ({len(violations)} violations)"]
    lines += [f"  - [{v.kind}] {v.message}" for v in violations]
    return "\n".join(lines)


def _table(
    header: list[str], rows: list[list[str]], separators: set[int] | frozenset[int] = frozenset()
) -> str:
    """ASCII table; a rule is drawn after each row index in ``separators``."""
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    rule = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(cells: list[str]) -> str:
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)) + " |"

    out = [rule, line(header), rule]
    for i, row in enumerate(rows):
        out.append(line(row))
        if i in separators:
            out.append(rule)
    out.append(rule)
    return "\n".join(out)
