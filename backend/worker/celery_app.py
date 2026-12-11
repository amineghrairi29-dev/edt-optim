"""Celery application. Redis is the broker; results go to PostgreSQL, not to Celery.

celery -A worker.celery_app worker --pool=solo --loglevel=info        (Windows)
celery -A worker.celery_app worker --concurrency=1 --loglevel=info    (Linux, prefork)
"""

from celery import Celery

from app.config import get_settings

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
)
