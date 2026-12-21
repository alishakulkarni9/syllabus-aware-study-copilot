"""Prompt building, the normal answer path, and graceful degradation."""

import uuid

import pytest

from shared.answering import answer_question, build_messages, clean_citations, snippet
from shared.llm import LLMRouter, ProviderError
from shared.retrieval import Source
from shared.testing import FakeProvider


def _source(page: int, text: str) -> Source:
    return Source(chunk_id=page, document_id=uuid.uuid4(), filename="os.pdf", page=page, text=text)


SOURCES = [_source(3, "A semaphore is a counter."), _source(7, "Deadlock needs four conditions.")]


def test_messages_number_the_sources_for_citations():
    system, user = build_messages("What is a semaphore?", SOURCES)

    assert system["role"] == "system"
    assert "[1] (os.pdf, page 3)\nA semaphore is a counter." in user["content"]
    assert "[2] (os.pdf, page 7)" in user["content"]
    assert user["content"].endswith("Question: What is a semaphore?")


def test_messages_say_when_nothing_was_found():
    _, user = build_messages("What is a monad?", [])
    assert "no relevant passages" in user["content"]


def test_answer_comes_from_the_llm():
    answer = answer_question("q", SOURCES, LLMRouter([FakeProvider("fake", reply="It counts [1]")]))

    assert (answer.text, answer.provider, answer.degraded) == ("It counts [1]", "fake", False)
    assert answer.sources == SOURCES


def test_answer_degrades_to_passages_when_every_llm_fails():
    down = FakeProvider("fake", error=ProviderError("fake", "HTTP 503", retryable=True))

    answer = answer_question("q", SOURCES, LLMRouter([down]))

    assert answer.degraded is True
    assert answer.provider is None
    assert "[1] os.pdf, page 3:\nA semaphore is a counter." in answer.text


def test_degraded_answer_without_sources_asks_to_retry():
    answer = answer_question("q", [], LLMRouter([]))
    assert answer.degraded is True
    assert "try again" in answer.text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Equity grows 【1】.", "Equity grows [1]."),  # gpt-oss style brackets
        ("See [ 2 ] and [1, 2].", "See [2] and [1][2]."),
        ("Made up [7] ref.", "Made up  ref."),  # only 2 sources: [7] points at nothing
        ("[0] is not a source", " is not a source"),
        ("A [link](https://x.y) stays", "A [link](https://x.y) stays"),
    ],
)
def test_clean_citations(raw: str, expected: str):
    assert clean_citations(raw, source_count=2) == expected


def test_answer_citations_are_cleaned():
    reply = "It counts 【1】 and more [9]."
    answer = answer_question("q", SOURCES, LLMRouter([FakeProvider("fake", reply=reply)]))
    assert answer.text == "It counts [1] and more ."


def test_snippet_cuts_at_a_word_boundary():
    assert snippet("short") == "short"
    assert snippet("alpha beta gamma", limit=12) == "alpha beta…"
