"""The Q&A endpoints, against Docker's Postgres (the job itself is tested in shared/)."""

import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from shared.ingest import process_document
from shared.models import Course, Job, QaSet
from shared.testing import FakeEmbedder, create_course, create_document, make_pdf


def _course_with_notes(client: TestClient, app: FastAPI) -> tuple[str, str]:
    course_id = client.post("/courses", json={"name": "Stock Market"}).json()["id"]
    with app.state.session_factory() as session:
        course = session.get_one(Course, uuid.UUID(course_id))
        notes = create_document(session, make_pdf([f"IPO basics {uuid.uuid4()}"]), course)
        process_document(session, notes.id, FakeEmbedder())
        return course_id, str(notes.id)


QUESTIONS = {
    "title": "Unit 1 revision",
    "mode": "questions",
    "questions": [
        {"question": "What is an IPO?", "marks": 5},
        {"question": "Define SEBI.", "marks": 2},
    ],
}


def test_create_a_questions_set(live_client: TestClient, live_app: FastAPI):
    course_id, _ = _course_with_notes(live_client, live_app)

    response = live_client.post(f"/courses/{course_id}/qa", json=QUESTIONS)

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["total"], body["answered"]) == ("queued", 2, 0)
    assert [(i["question"], i["marks"], i["answer"]) for i in body["items"]] == [
        ("What is an IPO?", 5, None),
        ("Define SEBI.", 2, None),
    ]
    with live_app.state.session_factory() as session:
        job = session.scalars(select(Job).where(Job.payload["set_id"].astext == body["id"])).one()
        assert job.type == "qa_step"


def test_create_a_generate_set_for_chosen_notes(live_client: TestClient, live_app: FastAPI):
    course_id, notes_id = _course_with_notes(live_client, live_app)
    body = {
        "title": "10 markers",
        "mode": "generate",
        "marks": 10,
        "count": 5,
        "document_ids": [notes_id],
    }

    response = live_client.post(f"/courses/{course_id}/qa", json=body)

    assert response.status_code == 201
    assert (response.json()["total"], response.json()["mode"]) == (0, "generate")


def test_bad_requests_are_rejected(live_client: TestClient, live_app: FastAPI):
    course_id, _ = _course_with_notes(live_client, live_app)
    url = f"/courses/{course_id}/qa"

    no_questions = live_client.post(url, json={"title": "T", "mode": "questions"})
    no_marks = live_client.post(url, json={"title": "T", "mode": "generate", "count": 3})
    foreign_notes = live_client.post(
        url,
        json={
            "title": "T",
            "mode": "generate",
            "marks": 5,
            "count": 3,
            "document_ids": [str(uuid.uuid4())],
        },
    )

    assert [r.status_code for r in (no_questions, no_marks, foreign_notes)] == [422, 422, 422]


def test_a_course_without_notes_cant_start_a_set(live_client: TestClient):
    course_id = live_client.post("/courses", json={"name": "Empty"}).json()["id"]

    response = live_client.post(f"/courses/{course_id}/qa", json=QUESTIONS)

    assert response.status_code == 422
    assert "upload some notes first" in response.json()["detail"]


def test_list_and_resume(live_client: TestClient, live_app: FastAPI):
    course_id, _ = _course_with_notes(live_client, live_app)
    set_id = live_client.post(f"/courses/{course_id}/qa", json=QUESTIONS).json()["id"]
    with live_app.state.session_factory() as session:
        qa_set = session.get_one(QaSet, uuid.UUID(set_id))
        qa_set.status, qa_set.error = "failed", "Paused"
        session.commit()

    listed = live_client.get(f"/courses/{course_id}/qa").json()
    resumed = live_client.post(f"/courses/{course_id}/qa/{set_id}/resume").json()

    assert [(s["id"], s["status"], s["total"]) for s in listed] == [(set_id, "failed", 2)]
    assert (resumed["status"], resumed["error"]) == ("queued", None)


def test_daily_limit_returns_429(live_client: TestClient, live_app: FastAPI):
    course_id, _ = _course_with_notes(live_client, live_app)
    settings = live_app.state.settings
    live_app.state.settings = settings.model_copy(update={"qa_daily_limit": 0})

    response = live_client.post(f"/courses/{course_id}/qa", json=QUESTIONS)

    assert response.status_code == 429


def test_another_users_set_is_invisible(live_client: TestClient, live_app: FastAPI):
    with live_app.state.session_factory() as session:
        other = create_course(session)
        qa_set = QaSet(
            user_id=other.user_id, course_id=other.id, title="Not yours", mode="questions"
        )
        session.add(qa_set)
        session.commit()
        other_course_id, set_id = other.id, qa_set.id

    assert live_client.get(f"/courses/{other_course_id}/qa").status_code == 404
    assert live_client.get(f"/courses/{other_course_id}/qa/{set_id}").status_code == 404
