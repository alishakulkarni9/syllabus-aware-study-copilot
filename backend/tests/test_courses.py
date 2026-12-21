import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from api.main import create_app
from api.uploads import MAX_FILE_BYTES, UploadRejected, check_pdf, safe_filename
from shared.config import Settings
from shared.models import Course, DocumentFile, Job, User


def fake_pdf() -> bytes:
    # Unique bytes every call, so tests never collide through duplicate detection.
    return b"%PDF-1.4\n" + uuid.uuid4().bytes


# ---------- Unit tests (no database needed) ----------


def test_check_pdf_returns_sha256():
    assert len(check_pdf("a.pdf", fake_pdf())) == 64


@pytest.mark.parametrize(
    "content",
    [b"", b"just some text", b"%PDF-" + b"0" * MAX_FILE_BYTES],
    ids=["empty", "not-a-pdf", "too-big"],
)
def test_check_pdf_rejects_bad_files(content: bytes):
    with pytest.raises(UploadRejected):
        check_pdf("a.pdf", content)


@pytest.mark.parametrize(
    ("given", "expected"),
    [("notes.pdf", "notes.pdf"), ("C:\\Users\\me\\notes.pdf", "notes.pdf"), (None, "upload.pdf")],
)
def test_safe_filename_strips_folders(given, expected):
    assert safe_filename(given) == expected


def test_dev_user_is_refused_in_production():
    settings = Settings(
        app_env="production",
        database_url="postgresql://user:pass@127.0.0.1:1/db",
        redis_url="redis://127.0.0.1:1/0",
    )
    response = TestClient(create_app(settings)).post("/courses", json={"name": "OS"})
    assert response.status_code == 401


# ---------- Integration tests (need Docker's Postgres + Redis) ----------


def _create_course(client: TestClient) -> str:
    response = client.post("/courses", json={"name": "Operating Systems"})
    assert response.status_code == 201
    return response.json()["id"]


def _upload(client: TestClient, course_id: str, *files: bytes, kind: str = "notes"):
    multipart = [
        ("files", (f"file{i}.pdf", content, "application/pdf")) for i, content in enumerate(files)
    ]
    return client.post(f"/courses/{course_id}/documents", files=multipart, data={"kind": kind})


def test_get_one_course(live_client: TestClient):
    course_id = _create_course(live_client)

    response = live_client.get(f"/courses/{course_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "Operating Systems"


def test_upload_saves_document_file_and_job(live_client: TestClient, live_app: FastAPI):
    course_id = _create_course(live_client)

    response = _upload(live_client, course_id, fake_pdf())

    assert response.status_code == 202
    [document] = response.json()
    assert document["status"] == "queued"
    assert document["duplicate"] is False
    with live_app.state.session_factory() as session:
        document_id = uuid.UUID(document["id"])
        assert session.get(DocumentFile, document_id) is not None
        job = session.scalars(
            select(Job).where(Job.payload["document_id"].astext == document["id"])
        ).one()
        assert job.type == "process_document"
        assert job.status == "queued"


def test_same_file_twice_is_not_duplicated(live_client: TestClient):
    course_id = _create_course(live_client)
    content = fake_pdf()

    first = _upload(live_client, course_id, content).json()[0]
    second = _upload(live_client, course_id, content).json()[0]
    in_one_request = _upload(live_client, course_id, content, content).json()

    assert second["id"] == first["id"]
    assert second["duplicate"] is True
    assert {doc["id"] for doc in in_one_request} == {first["id"]}
    assert len(live_client.get(f"/courses/{course_id}/documents").json()) == 1


def test_one_bad_file_rejects_the_whole_upload(live_client: TestClient):
    course_id = _create_course(live_client)

    response = _upload(live_client, course_id, fake_pdf(), b"not a pdf")

    assert response.status_code == 422
    assert live_client.get(f"/courses/{course_id}/documents").json() == []


def test_another_users_course_is_invisible(live_client: TestClient, live_app: FastAPI):
    # Data isolation: a course owned by someone else must look like it doesn't exist.
    with live_app.state.session_factory() as session:
        other_user = User(email=f"other-{uuid.uuid4()}@example.com")
        session.add(other_user)
        session.flush()
        other_course = Course(user_id=other_user.id, name="Not yours")
        session.add(other_course)
        session.commit()
        other_course_id = str(other_course.id)

    assert live_client.get(f"/courses/{other_course_id}").status_code == 404
    assert live_client.get(f"/courses/{other_course_id}/documents").status_code == 404
    assert _upload(live_client, other_course_id, fake_pdf()).status_code == 404
    assert other_course_id not in {c["id"] for c in live_client.get("/courses").json()}
