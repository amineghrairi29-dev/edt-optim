"""Each task is sent to a queue that some worker listens on, and to the right one.

A solve sent to a queue no worker reads stays "queued" for ever, without any error.
"""

import re
from pathlib import Path

import pytest

import worker.tasks  # noqa: F401  (registers the tasks, as the worker does at start)
from worker.celery_app import app

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


def _queue_of(task: str) -> str:
    return str(app.amqp.router.route({}, task)["queue"].name)


def _compose_queues() -> dict[str, str]:
    """QUEUES of each compose service (two-space indented service names), without YAML."""
    queues: dict[str, str] = {}
    service = ""
    for line in COMPOSE.read_text(encoding="utf-8").splitlines():
        if name := re.fullmatch(r"  ([\w-]+):\s*", line):
            service = name[1]
        elif value := re.fullmatch(r"\s+QUEUES:\s*(\S+)\s*", line):
            queues[service] = value[1]
    return queues


def test_the_tasks_are_registered() -> None:
    assert {"edt_optim.solve", "edt_optim.export", "edt_optim.nlp"} <= set(app.tasks)


def test_a_solve_goes_to_the_default_queue_read_by_a_plain_worker() -> None:
    """`celery -A worker.celery_app worker` without -Q reads the default queue."""
    assert _queue_of("edt_optim.solve") == app.conf.task_default_queue == "celery"


def test_an_export_goes_to_the_export_queue() -> None:
    assert _queue_of("edt_optim.export") == "export"


def test_a_sentence_goes_to_the_nlp_queue() -> None:
    assert _queue_of("edt_optim.nlp") == "nlp"


def test_the_containers_read_the_queues_their_tasks_are_sent_to() -> None:
    """The exporter reads exports only: it never takes a solve, the solve worker does, with
    the sentences for a language model."""
    if not COMPOSE.exists():  # the backend-test image holds backend/ only
        pytest.skip("docker-compose.yml is not in this tree")
    queues = _compose_queues()

    assert queues["exporter"] == _queue_of("edt_optim.export")
    assert queues["worker"].split(",") == [_queue_of("edt_optim.solve"), _queue_of("edt_optim.nlp")]
