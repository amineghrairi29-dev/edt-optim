"""Limit on failed logins, counted in Redis (fixed windows).

Two counters: per (email, IP) — guessing one account — and per IP — trying many accounts.
Only failures count; a success clears the (email, IP) counter. The email is hashed in the
key: Redis never holds an address.

The IP is ``request.client.host``. Behind a proxy it is right only if uvicorn trusts that
proxy's X-Forwarded-For (``--forwarded-allow-ips``); otherwise every user shares the
proxy's address and they lock each other out (see docs/decisions.md, step 10).
"""

import hashlib
from dataclasses import dataclass

import redis

from app.config import get_settings


@dataclass(frozen=True)
class Limit:
    blocked: bool
    retry_after_s: int


def _keys(email: str, ip: str) -> tuple[str, str]:
    digest = hashlib.sha256(email.encode()).hexdigest()[:32]
    return f"login:fail:{digest}:{ip}", f"login:fail-ip:{ip}"


def check(client: redis.Redis, email: str, ip: str) -> Limit:
    settings = get_settings()
    account_key, ip_key = _keys(email, ip)
    account, per_ip = client.mget([account_key, ip_key])
    over = []
    if account is not None and int(account) >= settings.login_max_failures:
        over.append(account_key)
    if per_ip is not None and int(per_ip) >= settings.login_max_failures_per_ip:
        over.append(ip_key)
    if not over:
        return Limit(False, 0)
    ttl = max(int(client.ttl(key)) for key in over)
    return Limit(True, ttl if ttl > 0 else settings.login_window_s)


def record_failure(client: redis.Redis, email: str, ip: str) -> None:
    window = get_settings().login_window_s
    pipe = client.pipeline()
    for key in _keys(email, ip):
        pipe.incr(key)
        pipe.expire(key, window, nx=True)  # the window starts at the first failure
    pipe.execute()


def record_success(client: redis.Redis, email: str, ip: str) -> None:
    client.delete(_keys(email, ip)[0])
