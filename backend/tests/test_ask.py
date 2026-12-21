"""POST /courses/{id}/ask end to end, with a fake embedder and fake LLM (no network)."""

import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from shared.ingest import process_document
from shared.llm import LLMRouter, ProviderError
from shared.models import Course
from shared.testing import FakeEmbedder, FakeProvider, create_course, create_document, make_pdf


def _course_with_notes(client: TestClient, app: FastAPI) -> str:
    """A course of the dev user with one processed PDF (chunks + embeddings stored)."""
    course_id = client.post("/courses", json={"name": "Operating Systems"}).json()["id"]
    with app.state.session_factory() as session:
        course = session.get(Course, uuid.UUID(course_id))
        pdf = make_pdf([f"A semaphore is a counter. {uuid.uuid4()}"])  # unique → no dedup
        document = create_document(session, pdf, course=course)
        process_document(session, document.id, FakeEmbedder())
    return course_id


def _use_fakes(app: FastAPI, provider: FakeProvider) -> None:
    app.state.embedder = FakeEmbedder()  # skips loading the real model
    app.state.llm_router = LLMRouter([provider])


def test_ask_returns_a_cited_answer(live_client: TestClient, live_app: FastAPI):
    provider = FakeProvider("fake", reply="It is a counter [1].")
    _use_fakes(live_app, provider)
    course_id = _course_with_notes(live_client, live_app)

    response = live_client.post(f"/courses/{course_id}/ask", json={"question": "semaphore?"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "It is a counter [1]."
    assert (body["provider"], body["degraded"]) == ("fake", False)
    assert body["sources"][0]["number"] == 1
    assert "semaphore" in body["sources"][0]["snippet"]
    assert "A semaphore is a counter." in provider.calls[0][1]["content"]  # notes reached the LLM


def test_ask_degrades_when_the_llm_is_down(live_client: TestClient, live_app: FastAPI):
    _use_fakes(live_app, FakeProvider("fake", error=ProviderError("fake", "HTTP 429", True)))
    course_id = _course_with_notes(live_client, live_app)

    body = live_client.post(f"/courses/{course_id}/ask", json={"question": "semaphore?"}).json()

    assert (body["provider"], body["degraded"]) == (None, True)
    assert "most relevant passages" in body["answer"]
    assert body["sources"]


def test_cannot_ask_about_another_users_course(live_client: TestClient, live_app: FastAPI):
    _use_fakes(live_app, FakeProvider("fake"))
    with live_app.state.session_factory() as session:
        other_course_id = create_course(session).id

    response = live_client.post(f"/courses/{other_course_id}/ask", json={"question": "hi"})

    assert response.status_code == 404


def test_daily_limit_returns_429(live_client: TestClient, live_app: FastAPI):
    _use_fakes(live_app, FakeProvider("fake"))
    course_id = live_client.post("/courses", json={"name": "OS"}).json()["id"]
    settings = live_app.state.settings
    live_app.state.settings = settings.model_copy(update={"ask_daily_limit": 0})

    response = live_client.post(f"/courses/{course_id}/ask", json={"question": "hi"})

    assert response.status_code == 429
    assert "daily limit" in response.json()["detail"]


def test_empty_question_is_rejected(live_client: TestClient, live_app: FastAPI):
    course_id = live_client.post("/courses", json={"name": "OS"}).json()["id"]
    assert live_client.post(f"/courses/{course_id}/ask", json={"question": ""}).status_code == 422
