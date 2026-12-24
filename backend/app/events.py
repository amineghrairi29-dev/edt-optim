"""Solve progress in Redis, shared by the worker (writer) and the API (SSE reader).

One Redis stream per run, ``solve:{id}:events``. Each entry has two fields: ``event``
(``status``, ``progress`` or ``final``) and ``data`` (JSON). Entry ids are the SSE ids,
so a client reconnecting with ``Last-Event-ID`` resumes exactly where it stopped.
``solve:{id}:progress`` keeps the last progress for clients that connect later, and
``solve:{id}:cancel`` is the cancellation flag read by the worker.

Assignments in progress events are compact arrays, in this order:
``[lesson_id, session_index, day, start_period, room_id | null, week | null]`` (room null
during the slot phase, week null for a session held every week). About 6 KB per event on
an M instance (~190 sessions).
"""

import json
import uuid
from enum import StrEnum
from typing import Any, Protocol

import redis

from solver.render import gap_pct
from solver.result import Progress

STREAM_MAXLEN = 1000
TTL_S = 24 * 3600  # keys of a run still in progress
FINAL_TTL_S = 3600  # kept one hour after the final event, for late readers


class EventType(StrEnum):
    STATUS = "status"  # the run started
    PROGRESS = "progress"  # an improving solution
    FINAL = "final"  # the run ended: nothing comes after


def stream_key(run_id: uuid.UUID) -> str:
    return f"solve:{run_id}:events"


def progress_key(run_id: uuid.UUID) -> str:
    return f"solve:{run_id}:progress"


def cancel_key(run_id: uuid.UUID) -> str:
    return f"solve:{run_id}:cancel"


def progress_data(progress: Progress) -> dict[str, Any]:
    data: dict[str, Any] = {
        "mode": progress.mode.value,
        "elapsed_s": round(progress.elapsed_s, 3),
        "objective_value": progress.objective_value,
        "best_bound": progress.best_bound,
        "gap_pct": round(gap_pct(progress.objective_value, progress.best_bound), 2),
        "solution_count": progress.solution_count,
    }
    if progress.assignments is not None:
        data["assignments"] = [
            [a.lesson_id, a.session_index, a.day.value, a.start_period, a.room_id, a.week]
            for a in progress.assignments
        ]
    return data


class EventSink(Protocol):
    def publish(self, event: EventType, data: dict[str, Any]) -> None: ...


class RedisEvents:
    """Publishes the events of one run."""

    def __init__(self, client: redis.Redis, run_id: uuid.UUID) -> None:
        self._client = client
        self._run_id = run_id

    def publish(self, event: EventType, data: dict[str, Any]) -> None:
        payload = json.dumps(data, separators=(",", ":"))
        ttl = FINAL_TTL_S if event is EventType.FINAL else TTL_S
        stream = stream_key(self._run_id)
        pipe = self._client.pipeline()
        pipe.xadd(stream, {"event": event.value, "data": payload}, maxlen=STREAM_MAXLEN)
        pipe.expire(stream, ttl)
        if event is EventType.PROGRESS:
            pipe.set(progress_key(self._run_id), payload, ex=ttl)
        else:
            pipe.expire(progress_key(self._run_id), ttl)
        pipe.execute()


def request_cancel(client: redis.Redis, run_id: uuid.UUID) -> None:
    client.set(cancel_key(run_id), "1", ex=TTL_S)


def cancel_requested(client: redis.Redis, run_id: uuid.UUID) -> bool:
    return bool(client.exists(cancel_key(run_id)))


def redis_client(url: str) -> redis.Redis:
    return redis.Redis.from_url(url, decode_responses=True)
