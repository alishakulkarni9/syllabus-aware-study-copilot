"""Syllabus: validating the shape, LLM extraction, and mapping topics to notes."""

import json
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from shared.ingest import mark_document_failed, process_document
from shared.llm import LLMRouter
from shared.models import Course, Job, Topic, TopicChunk, Unit
from shared.syllabus import SyllabusIn, extract_syllabus, map_topics, replace_syllabus
from shared.testing import FakeEmbedder, FakeProvider, create_course, create_document, make_pdf

# ---------- The shape (no database) ----------


def test_syllabus_shape_is_forgiving_with_formatting():
    syllabus = SyllabusIn.model_validate(
        {
            "units": [
                {
                    "title": "  Unit 1:   Basics ",
                    "hours": "10 hours",
                    "marks": "N/A",
                    "topics": ["Paging", "  ", "Segmentation"],
                }
            ]
        }
    )
    [unit] = syllabus.units
    assert (unit.title, unit.hours, unit.marks) == ("Unit 1: Basics", 10, None)
    assert unit.topics == ["Paging", "Segmentation"]  # the blank topic is dropped


@pytest.mark.parametrize(
    "bad",
    [
        {"units": []},  # no units at all
        {"units": [{"title": "   ", "topics": ["x"]}]},  # empty title
        {"units": [{"title": "U1", "hours": -3}]},
        {"chapters": [{"title": "U1"}]},  # wrong key
    ],
)
def test_syllabus_shape_rejects_real_problems(bad: dict):
    with pytest.raises(ValidationError):
        SyllabusIn.model_validate(bad)


# ---------- Extraction (needs Postgres) ----------

DRAFT = {
    "units": [
        {"title": "Unit 1: Processes", "hours": 8, "marks": None, "topics": ["Semaphores"]},
        {"title": "Unit 2: Memory", "hours": None, "marks": 20, "topics": ["Paging", "TLB"]},
    ]
}


def _course_with_text(session, status: str) -> tuple[Course, uuid.UUID]:
    """A course whose document has chunks (standing in for a processed syllabus)."""
    document = create_document(session, make_pdf(["Unit 1 Processes: semaphores"]))
    process_document(session, document.id, FakeEmbedder())
    course = session.get_one(Course, document.course_id)
    course.syllabus_status = status
    session.commit()
    return course, document.id


def _units(session, course_id) -> list[tuple[str, list[str]]]:
    units = session.scalars(
        select(Unit).where(Unit.course_id == course_id).order_by(Unit.position)
    ).all()
    return [
        (
            unit.title,
            session.scalars(
                select(Topic.title).where(Topic.unit_id == unit.id).order_by(Topic.position)
            ).all(),
        )
        for unit in units
    ]


def test_extraction_saves_a_draft_for_review(session_factory):
    provider = FakeProvider("fake", reply=json.dumps(DRAFT))
    with session_factory() as session:
        course, document_id = _course_with_text(session, "extracting")

        extract_syllabus(session, course.id, document_id, LLMRouter([provider]))

        session.refresh(course)
        assert course.syllabus_status == "needs_review"
        assert _units(session, course.id) == [
            ("Unit 1: Processes", ["Semaphores"]),
            ("Unit 2: Memory", ["Paging", "TLB"]),
        ]
    assert provider.json_mode_calls == [True]
    assert "semaphores" in provider.calls[0][1]["content"]  # the syllabus text was sent


def test_extraction_never_overwrites_the_students_own_topics(session_factory):
    # The student typed topics by hand while the LLM was still working.
    provider = FakeProvider("fake", reply=json.dumps(DRAFT))
    with session_factory() as session:
        course, document_id = _course_with_text(session, "mapping")

        extract_syllabus(session, course.id, document_id, LLMRouter([provider]))

        assert _units(session, course.id) == []
    assert provider.calls == []  # it didn't even call the LLM


def test_a_failed_syllabus_upload_marks_the_syllabus_failed(session_factory):
    with session_factory() as session:
        document = create_document(session, b"%PDF-broken", kind="syllabus")
        course = session.get_one(Course, document.course_id)
        course.syllabus_status = "extracting"
        session.commit()

        mark_document_failed(session, document.id, "the file couldn't be read as a PDF")

        session.refresh(course)
        assert course.syllabus_status == "failed"
        assert course.syllabus_error == "the file couldn't be read as a PDF"


# ---------- Mapping topics to notes (needs Postgres) ----------


class TopicEmbedder:
    """All notes get the same vector; a topic mentioning "semaphore" points the same way
    (similarity 1), every other topic points at right angles to it (similarity 0)."""

    def embed_query(self, text: str) -> list[float]:
        if "semaphore" in text.lower():
            return FakeEmbedder().embed_query(text)
        return [1.0 if i % 2 == 0 else -1.0 for i in range(384)]


def test_map_topics_finds_covered_and_uncovered_topics(session_factory):
    with session_factory() as session:
        course = create_course(session)
        notes = create_document(
            session, make_pdf(["A semaphore guards a resource. Paging uses frames."]), course
        )
        process_document(session, notes.id, FakeEmbedder())
        syllabus = SyllabusIn.model_validate(
            {
                "units": [
                    {
                        "title": "Unit 1",
                        # by meaning / by words (all of them appear) / not in the notes
                        "topics": ["Semaphore basics", "Paging frames", "Quantum computing"],
                    }
                ]
            }
        )
        replace_syllabus(session, course, syllabus)
        course.syllabus_status = "mapping"
        session.commit()

        map_topics(session, course.id, TopicEmbedder(), threshold=0.7)

        covered = set(
            session.scalars(
                select(Topic.title)
                .join(TopicChunk, TopicChunk.topic_id == Topic.id)
                .where(Topic.course_id == course.id)
            )
        )
        session.refresh(course)
        assert covered == {"Semaphore basics", "Paging frames"}
        assert course.syllabus_status == "confirmed"


def test_new_notes_after_confirming_trigger_remapping(session_factory):
    with session_factory() as session:
        course = create_course(session)
        course.syllabus_status = "confirmed"
        session.commit()
        notes = create_document(session, make_pdf(["New notes"]), course)

        process_document(session, notes.id, FakeEmbedder())

        session.refresh(course)
        assert course.syllabus_status == "mapping"
        job = session.scalars(
            select(Job).where(Job.payload["course_id"].astext == str(course.id))
        ).one()
        assert job.type == "map_topics"
        session.delete(job)  # don't leave it for a real worker to pick up
        session.commit()
