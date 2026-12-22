"""GET / PUT /courses/{id}/syllabus, against Docker's Postgres."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from shared.models import Job
from shared.testing import create_course, make_pdf

SYLLABUS = {
    "units": [
        {"title": "Unit 1: Markets", "hours": 6, "topics": ["Primary market", "IPO"]},
        {"title": "Unit 2: Analysis", "marks": 20, "topics": ["Balance sheet"]},
    ]
}


def _course(client: TestClient) -> str:
    return client.post("/courses", json={"name": "Stock Market"}).json()["id"]


def test_a_new_course_has_no_syllabus(live_client: TestClient):
    body = live_client.get(f"/courses/{_course(live_client)}/syllabus").json()

    assert body == {"status": "none", "error": None, "units": [], "covered": 0, "total": 0}


def test_saving_a_syllabus_stores_it_and_queues_mapping(live_client: TestClient, live_app: FastAPI):
    course_id = _course(live_client)

    response = live_client.put(f"/courses/{course_id}/syllabus", json=SYLLABUS)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "mapping"
    assert [unit["title"] for unit in body["units"]] == ["Unit 1: Markets", "Unit 2: Analysis"]
    assert [t["title"] for t in body["units"][0]["topics"]] == ["Primary market", "IPO"]
    assert (body["units"][0]["hours"], body["units"][1]["marks"]) == (6, 20)
    assert body["total"] == 3
    with live_app.state.session_factory() as session:
        job = session.scalars(select(Job).where(Job.payload["course_id"].astext == course_id)).one()
        assert job.type == "map_topics"


def test_saving_twice_replaces_instead_of_duplicating(live_client: TestClient):
    course_id = _course(live_client)

    live_client.put(f"/courses/{course_id}/syllabus", json=SYLLABUS)
    body = live_client.put(f"/courses/{course_id}/syllabus", json=SYLLABUS).json()

    assert body["total"] == 3


def test_a_syllabus_needs_at_least_one_topic(live_client: TestClient):
    course_id = _course(live_client)

    no_units = live_client.put(f"/courses/{course_id}/syllabus", json={"units": []})
    no_topics = live_client.put(
        f"/courses/{course_id}/syllabus", json={"units": [{"title": "U1", "topics": []}]}
    )

    assert (no_units.status_code, no_topics.status_code) == (422, 422)


def test_uploading_a_syllabus_shows_extracting(live_client: TestClient):
    course_id = _course(live_client)

    live_client.post(
        f"/courses/{course_id}/documents",
        files=[("files", ("syllabus.pdf", make_pdf(["Unit 1"]), "application/pdf"))],
        data={"kind": "syllabus"},
    )

    assert live_client.get(f"/courses/{course_id}/syllabus").json()["status"] == "extracting"


def test_another_users_syllabus_is_invisible(live_client: TestClient, live_app: FastAPI):
    with live_app.state.session_factory() as session:
        other_course_id = create_course(session).id

    assert live_client.get(f"/courses/{other_course_id}/syllabus").status_code == 404
    assert live_client.put(f"/courses/{other_course_id}/syllabus", json=SYLLABUS).status_code == 404
