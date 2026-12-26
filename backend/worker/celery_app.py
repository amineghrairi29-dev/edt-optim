"""Celery application. Redis is the broker; results go to PostgreSQL (solves) or Redis
(exports), not to Celery.

Three queues:
- "celery" (default): solves.
    celery -A worker.celery_app worker --pool=solo --loglevel=info        (Windows)
    celery -A worker.celery_app worker --concurrency=1 --loglevel=info    (Linux, prefork)
- "nlp": sentences read by a language model (phase D). Seconds each, but a solo worker
  takes them after the solve it runs: start the worker with -Q celery,nlp, or a second one
  with -Q nlp.
- "export": PDF and Excel exports. WeasyPrint needs Pango: on Windows they run in the
  exporter container (docker compose), on Linux any worker started with -Q export.

Each worker announces the queues it reads in Redis (app.worker_presence): the API tells a
run waiting for a busy worker from a run that no worker will ever take.
"""

from typing import Any

from celery import Celery
from celery.signals import worker_ready, worker_shutdown

from app.config import get_settings
from app.events import redis_client
from app.worker_presence import EXPORT_QUEUE, NLP_QUEUE, Heartbeat

settings = get_settings()

app = Celery("edt_optim", broker=settings.redis_url, include=["worker.tasks"])
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    # A solve is long: acknowledge it only once done, and take one at a time.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=settings.worker_concurrency,
    # Longer than the longest solve (time limit + margin), or Redis redelivers it.
    broker_transport_options={"visibility_timeout": 2 * 3600},
    broker_connection_retry_on_startup=True,
    task_routes={
        "edt_optim.export": {"queue": EXPORT_QUEUE},
        "edt_optim.nlp": {"queue": NLP_QUEUE},
    },
)

_heartbeats: list[Heartbeat] = []


@worker_ready.connect
def start_heartbeat(sender: Any, **_: Any) -> None:
    """``sender`` is the worker's consumer: its task consumer lists the queues it reads."""
    queues = sorted(queue.name for queue in sender.task_consumer.queues)
    heartbeat = Heartbeat(redis_client(settings.redis_url), queues, sender.hostname)
    heartbeat.start()
    _heartbeats.append(heartbeat)


@worker_shutdown.connect
def stop_heartbeat(**_: Any) -> None:
    while _heartbeats:
        _heartbeats.pop().stop()
