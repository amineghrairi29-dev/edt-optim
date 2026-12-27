# EDT-Optim

**English** · [Français](README.fr.md)

University and training-centre timetables with no conflict, computed by a constraint solver
(OR-Tools CP-SAT), then adjusted by hand and published to students' phones.

[![CI](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/ci.yml/badge.svg)](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/ci.yml)
[![Nightly](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/nightly.yml/badge.svg)](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/nightly.yml)

![The timetable of a group, generated: 0 conflict, verified](docs/screenshots/readme-timetable-fr.png)

![Generation: the tiles are placed as the solver finds better solutions](docs/screenshots/readme-generation-fr.gif)

<table>
  <tr>
    <td width="22%"><img src="docs/screenshots/c2-public-fr.png" alt="A group's timetable on a student's phone, in French"></td>
    <td width="22%"><img src="docs/screenshots/c2-public-ar.png" alt="The same page in Arabic, right to left"></td>
    <td>
      <img src="docs/screenshots/c1-publish-dialog-fr.png" alt="Publishing a revision: the sessions that changed, group by group">
      <img src="docs/screenshots/d1-scenario-comparison-fr.png" alt="A scenario compared with the current timetable">
    </td>
  </tr>
  <tr>
    <td colspan="2">Student view on a phone, French and Arabic</td>
    <td>Publishing a revision with its changes · a scenario compared with the current timetable</td>
  </tr>
  <tr>
    <td colspan="3"><img src="docs/screenshots/d2-sentence-teacher-fr.png" alt="A sentence in Tunisian darija turned into changes for the administration to confirm"></td>
  </tr>
  <tr>
    <td colspan="3">A sentence in Tunisian darija (Latin script) read as changes that the administration confirms or rejects</td>
  </tr>
</table>

## The problem

A timetable must place every session so that no teacher, room or group is ever in two places
at once, while respecting availability, room sizes and equipment, and the shape of each
student's week. It is a hard combinatorial problem. By hand, in a spreadsheet, it is slow to
build, every late change means checking everything again by eye, and the mistakes show up
after publication: gaps in students' days, double-booked rooms.

## Results on real, anonymised data

The published timetable of a Tunisian university institution (85 groups, 185 teachers,
907 sessions), read back from its PDF, then solved again with the same sessions.

| Per week | Current timetable | Generated (mean of 3 seeds) |
|---|---|---|
| Students with at least one gap in the week | 92 % | 0 % |
| Gaps per student | 2.98 | 0.00 |
| Days on site per teacher | 2.07 | 1.72 |
| Class periods in the late slot (16:30–18:00) | 54 | 33.8 |
| Class periods on Saturday | 81 | 28.3 |
| Of which Saturday afternoon | 0 | 0 |

- Every generated timetable has **0 conflict, checked by an independent verifier**.
- 10-minute solve, 8 workers; the three seeds give the same conclusions (ranges in
  [docs/benchmarks.md](docs/benchmarks.md)).
- Limits of the comparison: 54 sessions (5.6 %) that fall outside the six-slot grid or are
  followed by part of a section or by several sections are left out of both timetables, and
  teacher unavailabilities, which the PDF does not show, are not modelled. The data and the
  pseudonym table stay out of this repository.

## Constraints in plain language

The administration can type a constraint the way it would say it, in French, Arabic or
Tunisian darija (Arabic or Latin script): « Enseignant Maths ma yjich nhar el thnin ba3d 13h »
(not available on Monday after 1 pm). The
sentence becomes typed changes shown on a card; the administration confirms each one, and
only then does the solver compute a new timetable.

**The LLM translates; the solver decides.** Deterministic rules read the sentence first; a
local LLM (Ollama) only gets what the rules leave. Its output is validated against a schema,
and any change that names an id or a kind of change absent from the sentence is refused.
When in doubt, the system asks a question instead of asserting a change.

Evaluation set of 143 sentences (55 French, 28 Arabic, 23 darija in Arabic script, 37 in
Latin script), RTX 4050 laptop GPU with 6 GB:

| | Rules + qwen3.5:4b | Rules + qwen3.5:9b | qwen3.5:4b alone |
|---|---|---|---|
| Exact | 133 / 143 | 132 / 143 | 57 / 143 |
| Wrong changes asserted | **0** | **0** | 53 |
| Questions to the administration instead | 10 | 6 | 33 |
| Latency per model call, mean | 7.4 s | 18.6 s | 5.5 s |

## Features

- Data entry for teachers, rooms, sections, groups, sub-groups, subjects and lessons; import
  from Excel (with matching of group names) and from JSON.
- Generation as a background job: progress streamed live to the browser, tiles placed as
  better solutions arrive, a detailed quality score.
- Manual changes through a dialog: move a session, change its room or its teacher. Each change
  is checked for conflicts and its effect on the score is shown before it is accepted.
- Versions per semester: drafts, publication with the list of changes per group, holiday
  weeks, fortnightly sessions (week A / week B).
- A public page per group for phones, by link or QR code, in French and Arabic.
- Scenarios: try a change (close a day, remove a room) on a copy, compare it with the current
  timetable, get a diagnosis when it has no solution.
- Constraints in plain language (above).
- PDF (A4 landscape, French and Arabic) and Excel exports.
- Dashboard of teacher loads and room use.
- The establishment's own charter: colours, fonts, logo, with contrast corrections.
- Several establishments per account, admin and reader roles, invitations.

## Architecture

```mermaid
flowchart LR
  B["Browser<br/>Next.js"] -->|REST| A["FastAPI"]
  A -->|SSE: progress| B
  A --> P[("PostgreSQL")]
  A -->|jobs| R[("Redis")]
  R --> W["Celery worker"]
  W --> S["CP-SAT solver<br/>+ independent verifier"]
  W -->|progress| R
  W --> P
  W -.->|sentences| O["Ollama, local LLM<br/>(Groq if allowed)"]
  R --> E["Exporter container<br/>WeasyPrint, openpyxl"]
```

- **Only the solver produces a timetable.** Hard constraints (no teacher, room or group
  conflict) are guaranteed by the model, never repaired afterwards.
- **Every result goes through an independent verifier** that counts conflicts again, outside
  the solver.
- **Nothing is computed inside an HTTP request**: the API creates a job, a worker runs it.
- `backend/solver/` depends on neither FastAPI nor the database: plain Python objects in and
  out, tested on its own.

| Folder | Content |
|---|---|
| `backend/solver/` | CP-SAT model, constraints, quality score, verifier, command line |
| `backend/app/` | FastAPI, SQLAlchemy and Alembic, PDF and Excel exports |
| `backend/worker/` | Celery tasks: solving, exports, sentences |
| `backend/nlp/` | Rules, lexicon and LLM providers for plain-language constraints |
| `frontend/` | Next.js interface, French and Arabic (right to left) |
| `data/samples/` | Synthetic datasets |
| `docs/` | Decisions, benchmarks, design, screenshots |

## Quality

- 1,279 backend tests (pytest), 260 frontend tests (Vitest) and 15 end-to-end scenarios
  (Playwright) against a real API, a worker and a production build.
- CI on every push: formatting, ruff, mypy, migrations, generated API types in sync, tests,
  build, end-to-end. A nightly run adds the heavy tests.
- No retry, in CI too: a test that passes on its second try is a flaky test, and its cause
  gets fixed.
- Private-data guard: real data stays in a folder ignored by git, under stable pseudonyms;
  a test fails if a real data file, or Arabic script outside an allow-list, enters the
  tracked files.

## Quick start

Windows, with Docker, Python 3.14 and Node 24:

```powershell
copy .env.example .env
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -e ".[dev]"; cd ..
cd frontend; npm ci; cd ..
.\dev.ps1    # PostgreSQL, Redis and the exporter in Docker, then the API, worker and frontend
cd backend; python -m app.cli create-user --email admin@example.com --name "Admin" --superadmin
```

Then open http://localhost:3000. Without the script: `docker compose up -d --wait --build`,
then the API, worker and frontend commands. Every command (tests, checks, benchmarks, solver
command line) is listed in [CLAUDE.md](CLAUDE.md#commandes).

## Stack

- Solver: Python 3.14, Google OR-Tools (CP-SAT)
- Backend: FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL
- Jobs: Celery and Redis, progress to the browser by server-sent events
- Exports: WeasyPrint and Jinja2 (PDF), openpyxl (Excel)
- Frontend: Next.js, TypeScript, Tailwind, shadcn/ui, Framer Motion, next-intl
- Language: Ollama (local), Groq (optional), outputs validated by Pydantic
- Quality: pytest, ruff, mypy, Vitest, Playwright, Docker Compose, GitHub Actions

Technical decisions: [docs/decisions.md](docs/decisions.md) · measurements:
[docs/benchmarks.md](docs/benchmarks.md) (both in French).

## Licence

All rights reserved. The code is published to be read; it may not be used, copied or
redistributed without permission. See [LICENSE](LICENSE).
