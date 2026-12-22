"""LLM providers behind one interface, and a router that falls back between them.

This is the THIN version for the first end-to-end slice: try each provider in order
and log which one answered. Retries with backoff, circuit breakers, caching and
per-user rate limits are added in the "full router" step (DESIGN.md §11).
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

import requests
from pydantic import BaseModel, ValidationError

from shared.config import Settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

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

    def complete(self, messages: list[Message], json_mode: bool = False) -> str: ...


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

    def complete(self, messages: list[Message], json_mode: bool = False) -> str:
        body: dict = {"model": self._model, "messages": messages, "temperature": 0.2}
        if json_mode:
            # "JSON mode": the provider guarantees syntactically valid JSON (the prompt
            # must mention JSON). The SHAPE is still checked by us (see complete_json).
            body["response_format"] = {"type": "json_object"}
        try:
            response = requests.post(
                self._url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=body,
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
        return self._run(messages, json_mode=False, check=None)

    def complete_json(self, messages: list[Message], schema: type[T]) -> tuple[T, LLMResult]:
        """Like complete(), but the answer must be JSON matching `schema` (a Pydantic model).

        An answer that doesn't match counts as that provider FAILING, so the router
        falls back to the next one. WHY: a model that returns the wrong shape is as
        useless to us as one that times out. Validate at the boundary; never trust it.
        """
        parsed: list[T] = []

        def check(text: str) -> None:
            parsed.append(schema.model_validate_json(_strip_code_fence(text)))

        result = self._run(messages, json_mode=True, check=check)
        return parsed[-1], result

    def _run(
        self, messages: list[Message], json_mode: bool, check: Callable[[str], None] | None
    ) -> LLMResult:
        for position, provider in enumerate(self.providers):
            started = time.perf_counter()
            fields = {"provider": provider.name, "position": position}
            try:
                text = provider.complete(messages, json_mode=json_mode)
                if check is not None:
                    try:
                        check(text)
                    except ValidationError as error:
                        raise ProviderError(
                            provider.name, f"invalid output ({error.error_count()} errors)", True
                        ) from error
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


def build_router(
    settings: Settings, chain: Literal["interactive", "bulk"] = "interactive"
) -> LLMRouter:
    """Build a provider chain from config, so providers can be reordered without code changes."""
    if chain == "interactive":
        names, timeout = settings.llm_chain_interactive, settings.llm_timeout_seconds
    else:
        names, timeout = settings.llm_chain_bulk, settings.llm_bulk_timeout_seconds

    # Every provider we support speaks the OpenAI format; only these details differ.
    known = {
        "groq": ("https://api.groq.com/openai/v1", settings.groq_api_key, settings.groq_model),
        "gemini": (
            "https://generativelanguage.googleapis.com/v1beta/openai",
            settings.gemini_api_key,
            settings.gemini_model,
        ),
    }
    providers: list[LLMProvider] = []
    for name in (part.strip() for part in names.split(",")):
        if not name:
            continue
        if name not in known:
            logger.warning("llm_provider_skipped", extra={"provider": name, "why": "unknown"})
            continue
        base_url, key, model = known[name]
        # An empty `KEY=` (as in .env.example) counts as no key, not as "".
        if key is None or not key.get_secret_value():
            logger.warning("llm_provider_skipped", extra={"provider": name, "why": "no key"})
            continue
        providers.append(
            OpenAICompatibleProvider(name, base_url, key.get_secret_value(), model, timeout)
        )
    return LLMRouter(providers)


def _strip_code_fence(text: str) -> str:
    """Some models wrap JSON in ```json ... ``` even in JSON mode; accept that."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
