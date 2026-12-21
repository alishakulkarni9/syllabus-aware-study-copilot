"""LLM providers behind one interface, and a router that falls back between them.

This is the THIN version for the first end-to-end slice: try each provider in order
and log which one answered. Retries with backoff, circuit breakers, caching and
per-user rate limits are added in the "full router" step (DESIGN.md §11).
"""

import logging
import time
from dataclasses import dataclass
from typing import Protocol

import requests

from shared.config import Settings

logger = logging.getLogger(__name__)

Message = dict[str, str]  # {"role": "system" | "user" | "assistant", "content": "..."}


class ProviderError(Exception):
    """A provider failed. `retryable` = might work if tried again (timeout, 429, 5xx)."""

    def __init__(self, provider: str, reason: str, retryable: bool) -> None:
        super().__init__(f"{provider}: {reason}")
        self.provider = provider
        self.reason = reason
        self.retryable = retryable


class AllProvidersFailed(Exception):
    """Every provider in the chain failed: the caller should degrade gracefully."""


class LLMProvider(Protocol):
    name: str

    def complete(self, messages: list[Message]) -> str: ...


class OpenAICompatibleProvider:
    """Any provider that speaks the OpenAI chat-completions format (Groq does).

    Plain HTTP via `requests` rather than a vendor SDK: one small class works for
    several providers, and you can see exactly what goes over the wire.
    """

    def __init__(
        self, name: str, base_url: str, api_key: str, model: str, timeout_seconds: float
    ) -> None:
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._model = model
        self._timeout_seconds = timeout_seconds

    def complete(self, messages: list[Message]) -> str:
        try:
            response = requests.post(
                self._url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "messages": messages, "temperature": 0.2},
                # (connect, read): fail fast if the server is unreachable, but give
                # a slow answer time to arrive.
                timeout=(3, self._timeout_seconds),
            )
        except requests.Timeout as error:
            raise ProviderError(self.name, "timeout", retryable=True) from error
        except requests.RequestException as error:
            raise ProviderError(self.name, "network error", retryable=True) from error

        status = response.status_code
        if status == 429 or status >= 500:
            # 429 = rate limited (free-tier quota), 5xx = their server's problem.
            raise ProviderError(self.name, f"HTTP {status}", retryable=True)
        if status != 200:
            # e.g. 400 (bad request) or 401 (bad key): retrying won't help.
            raise ProviderError(self.name, f"HTTP {status}", retryable=False)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ProviderError(self.name, "malformed response", retryable=True) from error
        if not content or not content.strip():
            raise ProviderError(self.name, "empty answer", retryable=True)
        return content.strip()


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    fallback_used: bool  # True if the first provider in the chain didn't serve it


class LLMRouter:
    def __init__(self, providers: list[LLMProvider]) -> None:
        self.providers = providers

    def complete(self, messages: list[Message]) -> LLMResult:
        for position, provider in enumerate(self.providers):
            started = time.perf_counter()
            fields = {"provider": provider.name, "position": position}
            try:
                text = provider.complete(messages)
            except ProviderError as error:
                logger.warning(
                    "llm_call_failed",
                    extra={
                        **fields,
                        "reason": error.reason,
                        "retryable": error.retryable,
                        "latency_ms": _ms_since(started),
                    },
                )
                continue  # fall back to the next provider
            logger.info(
                "llm_call_ok",
                extra={**fields, "fallback": position > 0, "latency_ms": _ms_since(started)},
            )
            return LLMResult(text=text, provider=provider.name, fallback_used=position > 0)
        raise AllProvidersFailed()


def build_router(settings: Settings) -> LLMRouter:
    """Build the provider chain from config, so providers can be reordered without code changes."""
    providers: list[LLMProvider] = []
    for name in (part.strip() for part in settings.llm_chain_interactive.split(",")):
        if name == "groq":
            # `GROQ_API_KEY=` (empty, as in .env.example) counts as no key, not as "".
            if settings.groq_api_key is None or not settings.groq_api_key.get_secret_value():
                logger.warning("llm_provider_skipped", extra={"provider": name, "why": "no key"})
                continue
            providers.append(
                OpenAICompatibleProvider(
                    name="groq",
                    base_url="https://api.groq.com/openai/v1",
                    api_key=settings.groq_api_key.get_secret_value(),
                    model=settings.groq_model,
                    timeout_seconds=settings.llm_timeout_seconds,
                )
            )
        elif name:
            logger.warning("llm_provider_skipped", extra={"provider": name, "why": "unknown"})
    return LLMRouter(providers)


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
