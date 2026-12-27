"""The models behind an API: Ollama (local, on the establishment's machine) and Groq (online,
only when the establishment turns it on).

Both get the same messages and the JSON schema of the answer (structured output) at
temperature 0. What leaves for an online provider is masked first (``model.mask``): ids, the
words of the lexicon and numbers only. Failures are raised as ``ProviderError``; the caller
shows a short message and the admin can still use the form.

Configuration by environment (the API's settings read the same names):
NLP_OLLAMA_URL (http://localhost:11434), NLP_OLLAMA_MODEL (qwen3.5:4b: it fits in 6 GB of video
memory and, after the rules, reads as well as qwen3.5:9b; docs/benchmarks.md),
GROQ_API_KEY, NLP_GROQ_MODEL (openai/gpt-oss-20b).
Groq's terms are noted in docs/decisions.md.
"""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from nlp.model import Message
from nlp.models import Provider

OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "qwen3.5:4b"
GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = "openai/gpt-oss-20b"

ErrorCode = Literal["unreachable", "rate_limited", "refused", "bad_response"]


class ProviderError(Exception):
    def __init__(self, provider: Provider, code: ErrorCode, detail: str) -> None:
        super().__init__(f"{provider}: {code}: {detail}")
        self.provider = provider
        self.code = code


def _post(
    provider: Provider,
    url: str,
    body: Mapping[str, Any],
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> Any:
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(url, json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise ProviderError(provider, "unreachable", type(exc).__name__) from exc
    if response.status_code == 429:
        raise ProviderError(provider, "rate_limited", "too many requests")
    if response.status_code in (401, 403):
        raise ProviderError(provider, "refused", f"HTTP {response.status_code}")
    if response.is_error:
        raise ProviderError(provider, "bad_response", f"HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError(provider, "bad_response", "not JSON") from exc


@dataclass(frozen=True)
class OllamaClient:
    url: str = OLLAMA_URL
    model: str = OLLAMA_MODEL
    timeout: float = 120.0  # a small model on a CPU
    # The answer is a short JSON: a few changes. Far past it, the model is looping.
    max_tokens: int = 1024
    transport: httpx.BaseTransport | None = None  # tests

    @property
    def provider(self) -> Provider:
        return "ollama"

    @property
    def online(self) -> bool:
        return False

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str:
        body = {
            "model": self.model,
            "messages": list(messages),
            "stream": False,
            "format": dict(schema),
            # Reasoning models (qwen3, qwen3.5) think by default: hundreds of tokens before
            # the answer, which then does not come within the limit. The schema is enough.
            "think": False,
            "options": {"temperature": 0, "num_predict": self.max_tokens},
        }
        data = _post(
            "ollama",
            f"{self.url.rstrip('/')}/api/chat",
            body,
            timeout=self.timeout,
            transport=self.transport,
        )
        try:
            content = str(data["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise ProviderError("ollama", "bad_response", "no message") from exc
        if data.get("done_reason") == "length":
            raise ProviderError("ollama", "bad_response", f"cut at {self.max_tokens} tokens")
        return content


@dataclass(frozen=True)
class GroqClient:
    api_key: str
    model: str = GROQ_MODEL
    url: str = GROQ_URL
    timeout: float = 30.0
    transport: httpx.BaseTransport | None = None  # tests

    @property
    def provider(self) -> Provider:
        return "groq"

    @property
    def online(self) -> bool:
        return True

    def complete(self, messages: Sequence[Message], schema: Mapping[str, Any]) -> str:
        body = {
            "model": self.model,
            "messages": list(messages),
            "temperature": 0,
            # Not "strict": the schema has optional fields; the answer is checked anyway.
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "interpretation", "schema": dict(schema)},
            },
        }
        data = _post(
            "groq",
            f"{self.url.rstrip('/')}/chat/completions",
            body,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout,
            transport=self.transport,
        )
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("groq", "bad_response", "no choice") from exc


def ollama_from_env() -> OllamaClient:
    return OllamaClient(
        url=os.environ.get("NLP_OLLAMA_URL", OLLAMA_URL),
        model=os.environ.get("NLP_OLLAMA_MODEL", OLLAMA_MODEL),
    )


def groq_from_env() -> GroqClient | None:
    key = os.environ.get("GROQ_API_KEY", "")
    return (
        GroqClient(api_key=key, model=os.environ.get("NLP_GROQ_MODEL", GROQ_MODEL)) if key else None
    )
