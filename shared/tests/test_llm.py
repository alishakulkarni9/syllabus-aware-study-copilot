"""The LLM router's fallback logic and how a provider maps HTTP results to errors.

No network: `requests.post` is replaced with a fake, so these run anywhere, instantly.
"""

import pytest
import requests

from shared import llm
from shared.config import Settings
from shared.llm import (
    AllProvidersFailed,
    LLMRouter,
    OpenAICompatibleProvider,
    ProviderError,
    build_router,
)
from shared.testing import FakeProvider

MESSAGES = [{"role": "user", "content": "What is a semaphore?"}]


# ---------- Router ----------


def test_first_provider_answers_and_the_rest_are_not_called():
    first, second = FakeProvider("first", reply="A"), FakeProvider("second", reply="B")

    result = LLMRouter([first, second]).complete(MESSAGES)

    assert (result.text, result.provider, result.fallback_used) == ("A", "first", False)
    assert second.calls == []


def test_router_falls_back_when_a_provider_fails():
    failing = FakeProvider("first", error=ProviderError("first", "HTTP 429", retryable=True))
    backup = FakeProvider("second", reply="B")

    result = LLMRouter([failing, backup]).complete(MESSAGES)

    assert (result.text, result.provider, result.fallback_used) == ("B", "second", True)
    assert len(failing.calls) == 1


TIMES_OUT = FakeProvider("x", error=ProviderError("x", "timeout", retryable=True))


@pytest.mark.parametrize("providers", [[], [TIMES_OUT]])
def test_router_raises_when_no_provider_can_answer(providers):
    with pytest.raises(AllProvidersFailed):
        LLMRouter(providers).complete(MESSAGES)


# ---------- OpenAI-compatible provider ----------


class FakeResponse:
    def __init__(self, status_code: int, body: object = None) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> object:
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


def _answer(content: str | None) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def _provider() -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider("groq", "https://example.invalid/v1", "key", "model", 5)


def _fake_post(result: object):
    def fake_post(*args, **kwargs):
        if isinstance(result, Exception):
            raise result
        return result

    return fake_post


def test_provider_returns_the_answer_text(monkeypatch):
    monkeypatch.setattr(llm.requests, "post", _fake_post(FakeResponse(200, _answer(" Hi "))))
    assert _provider().complete(MESSAGES) == "Hi"


@pytest.mark.parametrize(
    ("result", "reason", "retryable"),
    [
        (FakeResponse(429), "HTTP 429", True),  # rate limited
        (FakeResponse(503), "HTTP 503", True),  # their outage
        (FakeResponse(401), "HTTP 401", False),  # bad key: retrying won't help
        (FakeResponse(400), "HTTP 400", False),  # e.g. unknown model name
        (requests.Timeout(), "timeout", True),
        (requests.ConnectionError(), "network error", True),
        (FakeResponse(200), "malformed response", True),  # 200 but not JSON
        (FakeResponse(200, {"choices": []}), "malformed response", True),
        (FakeResponse(200, _answer("   ")), "empty answer", True),
    ],
)
def test_provider_maps_failures_to_provider_errors(monkeypatch, result, reason, retryable):
    monkeypatch.setattr(llm.requests, "post", _fake_post(result))

    with pytest.raises(ProviderError) as caught:
        _provider().complete(MESSAGES)

    assert (caught.value.reason, caught.value.retryable) == (reason, retryable)


# ---------- Building the chain from config ----------


def _settings(**overrides) -> Settings:
    # Explicit values win over .env, so a real key on this machine can't leak in.
    return Settings(
        database_url="postgresql://u:p@127.0.0.1:1/db",
        redis_url="redis://127.0.0.1:1/0",
        **overrides,
    )


@pytest.mark.parametrize("key", [None, ""])
def test_build_router_skips_groq_without_a_key(key):
    assert build_router(_settings(groq_api_key=key)).providers == []


def test_build_router_skips_unknown_names_and_keeps_order():
    router = build_router(
        _settings(groq_api_key="test-key", llm_chain_interactive="nonsense, groq")
    )
    assert [provider.name for provider in router.providers] == ["groq"]
