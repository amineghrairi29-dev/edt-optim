"""Worker heartbeats in Redis, and how the API reads them."""

import os
import time
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
import redis

from app.config import get_settings
from app.worker_presence import (
    EXPORT_QUEUE,
    SOLVE_QUEUE,
    Heartbeat,
    PresenceCache,
    announce,
    has_consumer,
    index_key,
    presence_key,
    withdraw,
)
from worker import celery_app

pytestmark = pytest.mark.redis


@pytest.fixture
def client() -> Iterator[redis.Redis]:
    client = redis.Redis.from_url(get_settings().redis_url_test, decode_responses=True)
    try:
        client.ping()
    except redis.ConnectionError:
        client.close()
        if os.environ.get("REQUIRE_REDIS"):
            raise
        pytest.skip("Redis is not running")
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


def test_no_heartbeat_means_no_consumer(client: redis.Redis) -> None:
    assert not has_consumer(client, SOLVE_QUEUE)


def test_a_worker_is_seen_on_the_queues_it_announced_only(client: redis.Redis) -> None:
    announce(client, [EXPORT_QUEUE], "exporter@box", ttl_s=30)

    assert has_consumer(client, EXPORT_QUEUE)
    assert not has_consumer(client, SOLVE_QUEUE)


def test_a_withdrawn_worker_is_gone(client: redis.Redis) -> None:
    announce(client, [SOLVE_QUEUE], "w1", ttl_s=30)
    withdraw(client, [SOLVE_QUEUE], "w1")

    assert not has_consumer(client, SOLVE_QUEUE)


def test_a_silent_worker_expires_and_leaves_the_index(client: redis.Redis) -> None:
    """Killed without a word: its key expires (Redis's clock), the index is cleaned."""
    announce(client, [SOLVE_QUEUE], "killed", ttl_s=30)
    client.delete(presence_key(SOLVE_QUEUE, "killed"))  # as the TTL would

    assert not has_consumer(client, SOLVE_QUEUE)
    assert client.smembers(index_key(SOLVE_QUEUE)) == set()


def test_one_live_worker_among_dead_ones_is_enough(client: redis.Redis) -> None:
    announce(client, [SOLVE_QUEUE], "dead", ttl_s=30)
    announce(client, [SOLVE_QUEUE], "alive", ttl_s=30)
    client.delete(presence_key(SOLVE_QUEUE, "dead"))

    assert has_consumer(client, SOLVE_QUEUE)


def test_the_cache_asks_redis_once_per_period(client: redis.Redis) -> None:
    now = [100.0]
    cache = PresenceCache(ttl_s=5, clock=lambda: now[0])

    assert not cache.has_consumer(client, SOLVE_QUEUE)
    announce(client, [SOLVE_QUEUE], "w1", ttl_s=30)
    now[0] += 4.9
    assert not cache.has_consumer(client, SOLVE_QUEUE)  # still the remembered answer
    now[0] += 0.2
    assert cache.has_consumer(client, SOLVE_QUEUE)


def test_a_heartbeat_announces_until_stopped(client: redis.Redis) -> None:
    heartbeat = Heartbeat(client, [SOLVE_QUEUE], "w1", interval_s=0.05, ttl_s=1)

    heartbeat.start()
    try:
        time.sleep(0.2)
        assert has_consumer(client, SOLVE_QUEUE)
        assert 0 < client.pttl(presence_key(SOLVE_QUEUE, "w1")) <= 1000
    finally:
        heartbeat.stop()

    assert not has_consumer(client, SOLVE_QUEUE)


def test_the_celery_worker_announces_the_queues_it_reads(
    client: redis.Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """worker_ready and worker_shutdown, with the consumer Celery passes as sender."""
    monkeypatch.setattr(celery_app, "redis_client", lambda url: client)
    consumer = SimpleNamespace(
        hostname="celery@test",
        task_consumer=SimpleNamespace(queues=[SimpleNamespace(name=SOLVE_QUEUE)]),
    )

    celery_app.start_heartbeat(sender=consumer)
    try:
        deadline = time.monotonic() + 2
        while not has_consumer(client, SOLVE_QUEUE) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert has_consumer(client, SOLVE_QUEUE)
        assert not has_consumer(client, EXPORT_QUEUE)
    finally:
        celery_app.stop_heartbeat()

    assert not has_consumer(client, SOLVE_QUEUE)
