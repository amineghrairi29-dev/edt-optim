"""HTTP side of the public pages: their headers and the access log without the token."""

import logging
import re
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

PREFIX = "/public/"
HEADERS = {
    # Not in search engines; the token (in the URL) never leaves in a Referer.
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "frame-ancestors 'none'",
}
_TOKEN = re.compile(r"(/public/)[^/?\s]+")


def install_public_headers(app: FastAPI) -> None:
    """On every answer under /public/, errors and 304 included."""

    @app.middleware("http")
    async def public_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.url.path.startswith(PREFIX):
            response.headers.update(HEADERS)
        return response


def redact(text: str) -> str:
    return _TOKEN.sub(r"\1***", text)


class RedactToken(logging.Filter):
    """uvicorn's access log: ``(client, method, path, http_version, status)``."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            args = list(record.args)
            if isinstance(args[2], str):
                args[2] = redact(args[2])
                record.args = tuple(args)
        return True


def redact_access_log() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactToken) for f in logger.filters):
        logger.addFilter(RedactToken())
