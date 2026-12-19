"""dev.ps1 and dev-stop.ps1 (repository root): what they start, refuse and stop.

Run with Windows PowerShell, or pwsh where it is installed (GitHub's Linux runners).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / "dev.ps1"
DEV_STOP = ROOT / "dev-stop.ps1"
SHELL = shutil.which("powershell") or shutil.which("pwsh")

pytestmark = [
    pytest.mark.skipif(SHELL is None, reason="no PowerShell"),
    pytest.mark.skipif(not DEV.exists(), reason="the scripts are not in this tree"),
]
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="taskkill: Windows only")


def run(script: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, str]:
    assert SHELL is not None
    done = subprocess.run(
        [SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
        capture_output=True,
        env={**os.environ, **(env or {})},
        timeout=60,
    )
    output = (done.stdout + done.stderr).decode("utf-8", errors="replace")
    return done.returncode, output


@pytest.mark.parametrize("script", [DEV, DEV_STOP], ids=["dev", "dev-stop"])
def test_the_script_parses(script: Path) -> None:
    assert SHELL is not None
    check = (
        "$errors = $null; "
        "[void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{script}', [ref]$null, [ref]$errors); $errors.Count"
    )
    done = subprocess.run([SHELL, "-NoProfile", "-Command", check], capture_output=True, text=True)
    assert done.stdout.strip() == "0", done.stdout + done.stderr


def test_dev_opens_the_api_the_solve_worker_and_the_frontend() -> None:
    code, output = run(DEV, "-DryRun")

    assert code == 0, output
    lines = output.splitlines()
    assert lines[0] == "docker compose up -d --wait"
    api, worker, frontend = lines[1:4]
    assert api.startswith("[EDT-Optim - API (8000)]")
    assert api.index("alembic upgrade head") < api.index("uvicorn app.main:app --reload")
    assert worker.startswith("[EDT-Optim - Worker de calcul]")
    # Without -Q: the worker reads the default queue, where solves are sent.
    assert "celery -A worker.celery_app worker --pool=solo" in worker
    assert "-Q" not in worker
    assert frontend.startswith("[EDT-Optim - Frontend (3000)]")
    assert frontend.endswith("npm run dev")


@pytest.mark.skipif(shutil.which("docker") is None, reason="no docker command")
def test_dev_says_when_docker_is_not_running() -> None:
    code, output = run(DEV, env={"DOCKER_HOST": "tcp://127.0.0.1:1"})

    assert code == 1
    assert "Docker Desktop n'est pas lancé" in output
    assert "error during connect" not in output  # our message, not PowerShell's


def test_dev_stop_without_anything_started(tmp_path: Path) -> None:
    code, output = run(DEV_STOP, "-KeepDocker", "-PidFile", str(tmp_path / "pids.json"))

    assert code == 0, output
    assert "Aucune fenêtre ouverte par dev.ps1." in output


def _alive(pid: int) -> bool:
    listed = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
    ).stdout
    return str(pid) in listed


@windows_only
def test_dev_stop_closes_a_window_and_its_children(tmp_path: Path) -> None:
    """A window's process and the child it started (as uvicorn's reloader, or Node)."""
    parent = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "print(child.pid, flush=True)\n"
            "time.sleep(120)\n",
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert parent.stdout is not None
        child = int(parent.stdout.readline())
        pids = tmp_path / "pids.json"
        pids.write_text(json.dumps([{"title": "EDT-Optim - API (8000)", "pid": parent.pid}]))

        code, output = run(DEV_STOP, "-KeepDocker", "-PidFile", str(pids))

        assert code == 0, output
        assert "Fermé : EDT-Optim - API (8000)" in output
        parent.wait(timeout=10)
        assert not _alive(child)
        assert not pids.exists()
    finally:
        parent.kill()
