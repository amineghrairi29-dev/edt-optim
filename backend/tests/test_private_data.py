"""Real data (phase B, docs/decisions.md) never enters the repository.

The real timetable, its extraction and the table of pseudonyms live in ``private/`` at the
repository root, ignored by git. The main check is the last test: every real name of the
table of pseudonyms is looked for in every tracked file and every commit message. It runs
where the table exists (the machine that ran the extraction) and is skipped elsewhere; the
other checks run everywhere, CI included.
"""

import json
import re
import shutil
import subprocess
import unicodedata
from functools import cache
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PSEUDONYMS = REPO / "private" / "school" / "pseudonyms.json"

# The only PDF the repository may hold: the synthetic timetable of the extraction tests.
ALLOWED_PDFS = {"backend/tests/data/pdf_sample.pdf"}

# Files allowed to contain Arabic script: the interface, the exports and their tests, the
# documentation of the Arabic terms. A new file there is reviewed and added by hand.
ALLOWED_ARABIC = {
    "backend/app/excel/layout.py",
    "backend/app/excel/values.py",
    "backend/app/export/labels.py",
    "backend/app/export/templates/qr_codes.html.j2",
    "backend/nlp/lexicon.py",
    "backend/tests/export_helpers.py",
    "backend/tests/test_excel_reader.py",
    "backend/tests/test_excel_values.py",
    "backend/tests/test_export.py",
    "backend/tests/test_export_pdf.py",
    "backend/tests/test_export_qr.py",
    "backend/tests/test_nlp_names.py",
    "backend/tests/test_nlp_normalize.py",
    "backend/tests/test_nlp_rules.py",
    "dev-stop.ps1",
    "data/nlp/eval.jsonl",
    "dev.ps1",
    "docs/decisions.md",
    "docs/design.md",
    "frontend/e2e/export.spec.ts",
    "frontend/e2e/helpers/fill-template.py",
    "frontend/messages/ar.json",
    "frontend/messages/fr.json",
    "frontend/src/components/timetable/timetable-grid.tsx",
    "frontend/src/i18n/messages.test.ts",
}

# Room labels made of a kind and a number ("Salle 09", "Amphi 02", "Labo") name no one and
# appear legitimately in the code and the tests: they are pseudonymised in every output but
# not looked for. Any other room label is.
GENERIC_ROOM = re.compile(r"^(amphi|salle|tp|bib|labo)( \d+)?$")

ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

# The acronym of the institution studied in phase B, assembled here so that this file does
# not hold it. Since the commit that gave everything neutral names (RENAMED), it is in no
# tracked file, no path and no commit message. Only letters count as neighbours: the word
# before "_extract" or "-q" is caught, a random hash in a lock file (letters around) is not.
ACRONYM = re.compile(r"(?<![a-z])" + "".join(("i", "s", "g")) + r"(?![a-z])", re.IGNORECASE)
RENAMED = "3c220b361c10374451d48bb74f557c10df2ab5d5"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(REPO), *args], capture_output=True, check=True, encoding="utf-8"
    ).stdout


@cache
def _tracked() -> tuple[str, ...]:
    if shutil.which("git") is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout (test container)")
    return tuple(p for p in _git("ls-files", "-z").split("\0") if p)


def _text(path: str) -> str | None:
    try:
        return (REPO / path).read_text("utf-8")
    except UnicodeDecodeError, FileNotFoundError:
        return None


def _fold(text: str) -> str:
    """Compatibility forms (Arabic presentation forms), case and spacing folded."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def test_private_folder_is_ignored() -> None:
    _tracked()
    check = ["git", "-C", str(REPO), "check-ignore", "-q", "private/school/pseudonyms.json"]
    assert subprocess.run(check).returncode == 0


def test_no_private_file_is_tracked() -> None:
    assert [p for p in _tracked() if p.startswith("private/")] == []


def test_only_the_synthetic_pdf_is_tracked() -> None:
    assert {p for p in _tracked() if p.lower().endswith(".pdf")} <= ALLOWED_PDFS


def test_no_acronym_of_the_institution_in_tracked_files_or_paths() -> None:
    found = {p for p in _tracked() if ACRONYM.search(p) or ((t := _text(p)) and ACRONYM.search(t))}
    assert found == set(), f"the acronym of the studied institution in: {sorted(found)}"


def test_no_acronym_of_the_institution_in_commit_messages_since_the_rename() -> None:
    _tracked()
    here = ["git", "-C", str(REPO), "cat-file", "-e", f"{RENAMED}^{{commit}}"]
    if subprocess.run(here, capture_output=True).returncode != 0:
        pytest.skip("shallow checkout: the rename commit is not here")
    log = _git("log", "--format=%h %B%x00", f"{RENAMED}^..HEAD").split("\0")
    found = [m.split()[0] for m in log if m.strip() and ACRONYM.search(m)]
    assert found == [], f"the acronym of the studied institution in commits: {found}"


def test_arabic_script_only_in_known_files() -> None:
    found = {p for p in _tracked() if (text := _text(p)) is not None and ARABIC.search(text)}
    assert found <= ALLOWED_ARABIC, f"Arabic script in new files: {sorted(found - ALLOWED_ARABIC)}"


@pytest.mark.skipif(not PSEUDONYMS.exists(), reason="no table of pseudonyms on this machine")
def test_no_real_name_in_tracked_files_or_commits() -> None:
    table = json.loads(PSEUDONYMS.read_text("utf-8"))
    names = {_fold(real) for real in table.get("teachers", {})}
    names |= {
        room for real in table.get("rooms", {}) if not GENERIC_ROOM.match(room := _fold(real))
    }
    # A name read from a PDF is in visual order; typed by hand, in logical order.
    needles = {n for name in names for n in (name, name[::-1]) if len(n) >= 4}
    assert needles, "empty table of pseudonyms"

    texts = {p: _fold(t) for p in _tracked() if (t := _text(p)) is not None}
    texts["(commit messages)"] = _fold(_git("log", "--all", "--format=%B"))
    leaks = sorted({p for p, text in texts.items() for n in needles if n in text})
    assert leaks == [], f"real names found in: {leaks}"
