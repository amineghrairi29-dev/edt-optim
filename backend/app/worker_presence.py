"""Which Celery queues have a live worker, from heartbeats the workers write to Redis.

A worker writes ``worker:{queue}:{hostname}`` (with a TTL) for each queue it reads, every
``HEARTBEAT_INTERVAL_S``, from a thread, and lists its hostname in ``workers:{queue}``. The key
expires by itself when the worker dies without a word: Redis's clock decides, not ours.

Why not ``celery inspect ping``: a worker with the solo pool (Windows) does not answer while
it solves, so the API would report "no worker" exactly during a solve; and each ping is a
broadcast that waits for its replies (about a second).
"""

import logging
import threading
import time
from collections.abc import Callable, Iterable

import redis

log = logging.getLogger(__name__)

SOLVE_QUEUE = "celery"  # Celery's default queue: a worker started without -Q reads it
EXPORT_QUEUE = "export"
NLP_QUEUE = "nlp"  # sentences read by a language model (phase D)
HEARTBEAT_INTERVAL_S = 10.0
HEARTBEAT_TTL_S = 30  # three beats missed: the worker is gone
CACHE_S = 5.0  # the API asks Redis at most this often per queue


def presence_key(queue: str, hostname: str) -> str:
    return f"worker:{queue}:{hostname}"


def index_key(queue: str) -> str:
    return f"workers:{queue}"


def announce(client: redis.Redis, queues: Iterable[str], hostname: str, ttl_s: int) -> None:
    pipe = client.pipeline()
    for queue in queues:
        pipe.set(presence_key(queue, hostname), "1", ex=ttl_s)
        pipe.sadd(index_key(queue), hostname)
    pipe.execute()


def withdraw(client: redis.Redis, queues: Iterable[str], hostname: str) -> None:
    pipe = client.pipeline()
    for queue in queues:
        pipe.delete(presence_key(queue, hostname))
        pipe.srem(index_key(queue), hostname)
    pipe.execute()


def has_consumer(client: redis.Redis, queue: str) -> bool:
    """A worker reading ``queue`` sent a heartbeat less than ``HEARTBEAT_TTL_S`` ago."""
    hostnames = client.smembers(index_key(queue))
    alive = False
    for raw in hostnames:
        hostname = raw.decode() if isinstance(raw, bytes) else str(raw)
        if client.exists(presence_key(queue, hostname)):
            alive = True
        else:  # expired: the worker died without withdrawing
            client.srem(index_key(queue), hostname)
    return alive


class PresenceCache:
    """``has_consumer`` remembered for ``ttl_s``: the API does not ask Redis per request."""

    def __init__(self, ttl_s: float = CACHE_S, clock: Callable[[], float] = time.monotonic):
        self.ttl_s = ttl_s
        self.clock = clock
        self._known: dict[str, tuple[float, bool]] = {}
        self._lock = threading.Lock()

    def has_consumer(self, client: redis.Redis, queue: str) -> bool:
        now = self.clock()
        with self._lock:
            known = self._known.get(queue)
        if known is not None and now < known[0]:
            return known[1]
        alive = has_consumer(client, queue)
        with self._lock:
            self._known[queue] = (now + self.ttl_s, alive)
        return alive

    def clear(self) -> None:
        with self._lock:
            self._known.clear()


presence_cache = PresenceCache()


class Heartbeat:
    """Announces a worker's queues from a daemon thread until ``stop``.

    A thread and not a Celery timer: the solo pool runs a solve on the main thread, which
    would hold the timer back for the whole solve. CP-SAT releases the GIL while it searches.
    """

    def __init__(
        self,
        client: redis.Redis,
        queues: Iterable[str],
        hostname: str,
        interval_s: float = HEARTBEAT_INTERVAL_S,
        ttl_s: int = HEARTBEAT_TTL_S,
    ) -> None:
        self.client = client
        self.queues = tuple(queues)
        self.hostname = hostname
        self.interval_s = interval_s
        self.ttl_s = ttl_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="heartbeat", daemon=True)

    def beat(self) -> None:
        announce(self.client, self.queues, self.hostname, self.ttl_s)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.beat()
            except redis.RedisError as error:  # Redis restarting: try again next beat
                log.warning("worker heartbeat failed: %s", error)
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=self.interval_s + 1)
        try:
            withdraw(self.client, self.queues, self.hostname)
        except redis.RedisError as error:
            log.warning("worker withdrawal failed: %s", error)
