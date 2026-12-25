"""Read the published timetable, diagnose it and compare it with generated ones.

    python -m pdf_extract PDF [--out ../private/school] [--times 300,600] [--seeds 0 1 2]
                              [--weights 1:1 2:1 1:2] [--workers 8] [--reuse]

Everything written goes to ``--out`` (``private/school`` at the repository root by default,
ignored by git): table of pseudonyms, instance, current timetable, solver results and the
comparison report. Only aggregated figures are printed.

Each scenario (Libre, Prudent) is solved for every time limit with every solver seed; the
first seed fills sections 3 to 5 of the report, all of them section 6 (mean, min and max).
Section 6 also compares the late-slot / Saturday weight settings of ``--weights`` (Libre,
shortest time limit, every seed); the instance's own setting is the Libre run itself.
"""

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from pdf_extract.anonymize import Pseudonyms
from pdf_extract.build import Built, Exclusion, build
from pdf_extract.compare import (
    Run,
    busiest_teacher,
    comparison_table,
    criteria_lines,
    prudent,
    seeds_table,
    timetable,
    violations_summary,
    weights_table,
    worse_on_late_or_saturday,
    worst_atom,
)
from pdf_extract.extract import extract
from solver.cpsat import solve
from solver.metrics import Metrics, metrics
from solver.models import Instance
from solver.result import SolveResult
from solver.score import score
from solver.verify import verify

PRIVATE = Path(__file__).resolve().parents[2] / "private" / "school"
EXCLUSIONS = {
    Exclusion.OFF_GRID: "hors de la grille de six créneaux (horaires irréguliers)",
    Exclusion.PARTIAL_SECTION: "public d'une partie de section, ou de plusieurs sections",
    Exclusion.NO_KIND: "sans type de séance",
}
UNREAD = {
    "no teacher line": "sans ligne enseignant",
    "several kinds": "plusieurs types",
    "subgroup of another group": "sous-groupe d'un autre groupe",
    "subgroup label alone": "étiquette de sous-groupe seule",
    "text without a room line": "texte sans ligne de salle",
    "cell outside the day and time grid": "cellule hors des jours et horaires",
    "page without a group or a table": "page sans groupe ni tableau",
    "no J/Q header": "en-tête J/Q absent",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pdf_extract", description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path, default=PRIVATE)
    parser.add_argument("--times", default="300,600", help="seconds, comma-separated")
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2], help="solver seeds")
    parser.add_argument(
        "--weights",
        nargs="+",
        default=["1:1", "2:1", "1:2"],
        help="late-slot:Saturday weight settings compared in section 6",
    )
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--reuse", action="store_true", help="keep solver results already saved")
    args = parser.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    extraction = extract(args.pdf)
    pseudonyms = Pseudonyms.load(out / "pseudonyms.json")
    built = build(extraction, pseudonyms)
    pseudonyms.save(out / "pseudonyms.json")
    careful = prudent(built.instance, built.current)
    _write(out / "instance.json", built.instance.model_dump_json(indent=2))
    _write(out / "instance-prudent.json", careful.model_dump_json(indent=2))
    current = [a.model_dump(mode="json") for a in built.current]
    _write(out / "current.json", json.dumps(current, indent=2))
    print(
        f"{extraction.pages} pages, {built.occurrences} sessions read, "
        f"{len(built.excluded)} excluded, {len(built.current)} kept, "
        f"{len(built.instance.lessons)} lessons",
        file=sys.stderr,
    )

    times = [int(t) for t in args.times.split(",")]
    seeds: list[int] = args.seeds

    def run(name: str, instance: Instance, seconds: int, seed: int, tag: str = "") -> SolveResult:
        label = f"{name} {seconds} s{tag}, seed {seed}"
        path = out / "results" / f"{name.lower()}-{seconds}{tag}-s{seed}.json"
        if args.reuse and path.exists():
            result = SolveResult.model_validate_json(path.read_text("utf-8"))
        else:
            print(f"{label}...", file=sys.stderr)
            result = solve(instance, time_limit_s=seconds, seed=seed, num_workers=args.workers)
            _write(path, result.model_dump_json(indent=2))
        if verify(instance, result.assignments):
            raise SystemExit(f"{label}: the verifier found conflicts")
        print(f"  {label}: {result.status}, score {_per_week(result)}", file=sys.stderr)
        return result

    runs: dict[str, list[SolveResult]] = {}
    for seconds in times:
        for name, instance in (("Libre", built.instance), ("Prudent", careful)):
            runs[f"{name} {seconds} s"] = [run(name, instance, seconds, s) for s in seeds]

    own = built.instance.weights
    settings: dict[str, list[SolveResult]] = {}
    for setting in args.weights:
        late, saturday = (int(w) for w in setting.split(":"))
        key = f"{late} / {saturday}"
        if (late, saturday) == (own.late_slot, own.saturday):
            settings[key] = runs[f"Libre {times[0]} s"]
            continue
        weighed = built.instance.model_copy(
            update={"weights": own.model_copy(update={"late_slot": late, "saturday": saturday})}
        )
        settings[key] = [run("Libre", weighed, times[0], s, f"-w{late}-{saturday}") for s in seeds]

    _write(
        out / "rapport-comparaison.md",
        report(built, careful, runs, args.pdf.name, settings if len(seeds) > 1 else None),
    )
    print(f"report: {out / 'rapport-comparaison.md'}", file=sys.stderr)
    return 0


def _per_week(result: SolveResult) -> str:
    return f"{result.score.total / result.score.weeks:g}" if result.score else "-"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", "utf-8", newline="\n")


def _run(instance: Instance, result: SolveResult) -> Run:
    objective, bound = result.objective_value or 0, result.best_bound or 0
    gap = (objective - bound) / objective if objective else 0.0
    return Run(metrics(instance, list(result.assignments)), gap)


def report(
    built: Built,
    careful: Instance,
    runs: dict[str, list[SolveResult]],
    source: str,
    settings: dict[str, list[SolveResult]] | None = None,
) -> str:
    """The local report. ``runs``: each scenario's solves, one per seed (the first fills
    sections 3 to 5). Section 6, every seed and the weight ``settings``, when given."""
    instance, current = built.instance, list(built.current)
    results = {name: solves[0] for name, solves in runs.items()}
    columns: dict[str, Metrics] = {"EDT actuel": metrics(instance, current)}
    for name, result in results.items():
        columns[name] = metrics(instance, list(result.assignments))
    total = built.occurrences
    excluded = Counter(e.reason for e in built.excluded)
    violations = verify(instance, current)
    unread = Counter(UNREAD.get(u.reason, u.reason) for u in built.unread)
    kinds = violations_summary(violations)
    by_kind = f" ({', '.join(f'{n} {k}' for k, n in kinds.items())})" if kinds else ""

    lines = [
        "# EDT de l'école étudiée : diagnostic et comparaison",
        "",
        f"Document local (hors du dépôt), généré le {date.today():%d/%m/%Y} depuis `{source}`.",
        "Enseignants et salles sous pseudonymes (ENS-…, SAL-…).",
        "",
        "## 1. Extraction",
        "",
        f"- Séances distinctes lues : **{total}** (une séance commune à plusieurs groupes "
        "compte une fois).",
        f"- **Séances exclues : {len(built.excluded)} sur {total}, soit "
        f"{len(built.excluded) / total:.1%}**, retirées aussi de l'EDT actuel : les trois EDT "
        "comparés portent sur les mêmes séances.",
        *(f"  - {n} {EXCLUSIONS[r]}" for r, n in excluded.most_common()),
        f"- Séances comparées : **{len(current)}** ({built.fortnightly} par quinzaine), "
        f"{len(instance.lessons)} cours.",
        f"- Morceaux de cellule non lus (ni séance ni exclusion) : {len(built.unread)}"
        + (f" ({', '.join(f'{n} {r}' for r, n in unread.items())})" if unread else "")
        + ".",
        f"- {len(instance.teachers)} enseignants, {len(instance.rooms)} salles, "
        f"{len(instance.sections)} sections, {len(instance.groups)} groupes, "
        f"{len(instance.subgroups)} sous-groupes, {len(instance.subjects)} matières.",
        "",
        "### Ce que l'extraction n'a pas pu reconstruire",
        "",
        "- **Effectifs et capacités** : absents du PDF. Hypothèse : 30 étudiants par groupe, 15 "
        "par sous-groupe ; capacité d'une salle = le plus grand public qu'elle accueille "
        "aujourd'hui.",
        "- **Indisponibilités des enseignants** : absentes (d'où le scénario Prudent).",
        f"- **Semaine A/B des séances par quinzaine** : non imprimée ; {built.weeks_b} sur "
        f"{built.fortnightly} mises en semaine B pour éviter une collision, les autres en A.",
        f"- **Même cours deux fois le même jour** : {built.split_lessons} cours, séparés en "
        "cours distincts (le solveur interdit deux séances d'un cours le même jour).",
        "- **Identité des enseignants** : par le nom imprimé ; deux graphies d'un même nom "
        "donnent deux enseignants.",
        "- **Séances exclues** : voir ci-dessus ; aucune n'est placée par le solveur non plus.",
        "",
        "## 2. Diagnostic de l'EDT actuel",
        "",
        f"- `verify()` : **{len(violations)} violation(s)**{by_kind}.",
        *(f"  - {v.message}" for v in violations),
        "- `score()` par critère :",
        *(f"  {line}" for line in criteria_lines(score(instance, current))),
        "",
        "## 3. Comparaison",
        "",
        "Libre : contraintes connues seulement. Prudent : chaque enseignant n'enseigne que les "
        "jours où il enseigne aujourd'hui. Valeurs par semaine (moyenne des semaines A et B).",
        f"Samedi après-midi fermé (contrainte dure). Poids : créneau tardif "
        f"{instance.weights.late_slot}, samedi {instance.weights.saturday} (par période).",
        "",
        comparison_table(columns),
        "",
    ]
    alerts = [
        f"- **{name}** : {', '.join(worse)}"
        for name, m in columns.items()
        if name != "EDT actuel" and (worse := worse_on_late_or_saturday(columns["EDT actuel"], m))
    ]
    lines += ["### Créneaux tardifs et samedi", ""]
    lines += (
        [
            "**Attention : moins bon que l'EDT actuel sur ces points.** Ajouter des critères "
            "souples avant de présenter quoi que ce soit.",
            "",
            *alerts,
        ]
        if alerts
        else ["Aucun EDT généré n'est moins bon que l'actuel sur ces points."]
    )
    lines += ["", "## 4. Solveur", ""]
    lines.append("| Scénario | Statut | Temps (s) | Score / sem. | Borne / sem. | Écart | Repli |")
    lines.append("|---|---|---|---|---|---|---|")
    for name, r in results.items():
        weeks = r.score.weeks if r.score else 1
        bound = r.best_bound or 0
        gap = (r.objective_value or 0) - bound
        rel = f"{gap / r.objective_value:.0%}" if r.objective_value else "-"
        lines.append(
            f"| {name} | {r.status} | {r.solve_time_s:.0f} | {_per_week(r)} | "
            f"{bound / weeks:g} | {rel} | {'oui' if r.fallback_used else 'non'} |"
        )

    best = {name: r for name, r in results.items() if r.assignments}
    atom = worst_atom(instance, current)
    teacher = busiest_teacher(instance, current)
    lines += ["", "## 5. Exemples (avant / après)", ""]
    examples = [(f"Étudiant : {atom}", {"atom": atom})]
    examples.append((f"Enseignant : {teacher}", {"teacher": teacher}))
    for title, kw in examples:
        lines += [f"### {title}", "", "**EDT actuel**", "", timetable(instance, current, **kw), ""]
        for name in (n for n in best if n.endswith(f"{max(_seconds(n) for n in best)} s")):
            lines += [
                f"**{name}**",
                "",
                timetable(instance, list(best[name].assignments), **kw),
                "",
            ]
    if settings:
        lines += _stability(instance, columns["EDT actuel"], runs, settings)
    return "\n".join(lines)


def _stability(
    instance: Instance,
    today: Metrics,
    runs: dict[str, list[SolveResult]],
    settings: dict[str, list[SolveResult]],
) -> list[str]:
    """Section 6: every seed of every scenario, and the weight settings."""
    seeded = {name: [_run(instance, r) for r in solves] for name, solves in runs.items()}
    weighed = {key: [_run(instance, r) for r in solves] for key, solves in settings.items()}
    late = max(r.metrics.late for rs in seeded.values() for r in rs)
    saturday = max(r.metrics.saturday for rs in seeded.values() for r in rs)
    afternoon = max(r.metrics.saturday_afternoon for rs in seeded.values() for r in rs)
    seeds = len(next(iter(runs.values())))
    return [
        "",
        f"## 6. Stabilité : {seeds} graines de solveur",
        "",
        "Chaque scénario est relancé avec chaque graine (la première : sections 3 à 5). Chaque "
        "case : moyenne [min - max] des runs.",
        "",
        "### Comparaison",
        "",
        seeds_table(seeded),
        "",
        f"Pire run : {late:.1f} périodes en créneau tardif (EDT actuel : {today.late:.1f}), "
        f"{saturday:.1f} le samedi (actuel : {today.saturday:.1f}), {afternoon:.1f} le samedi "
        "après-midi.",
        "",
        f"### Réglages des poids tardif / samedi (Libre, {_seconds(next(iter(runs)))} s)",
        "",
        weights_table(weighed),
    ]


def _seconds(name: str) -> int:
    return int(name.split()[-2])


if __name__ == "__main__":
    raise SystemExit(main())
