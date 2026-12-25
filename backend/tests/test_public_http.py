"""The access log never holds a public token."""

import logging

from app.public.http import RedactToken, redact


def test_tokens_are_masked_in_paths() -> None:
    assert redact("/public/abcDEF-123_x/groups/G1?subgroup=A") == "/public/***/groups/G1?subgroup=A"
    assert redact("/public/abc") == "/public/***"
    assert redact("/establishments/e1/versions") == "/establishments/e1/versions"


def test_the_uvicorn_access_record_is_rewritten() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", "/public/s3cr3t-t0ken/groups/G1", "1.1", 200),
        None,
    )
    assert RedactToken().filter(record)
    assert "s3cr3t" not in record.getMessage()
    assert "/public/***/groups/G1" in record.getMessage()
