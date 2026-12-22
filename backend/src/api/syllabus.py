"""A course's syllabus: the units and topics, their review, and coverage by the notes.

The pipeline and its statuses are explained in shared/syllabus.py.
"""

import uuid
from collections import defaultdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.courses import get_owned_course
from api.deps import CurrentUser, DbSession
from shared.models import Chunk, Course, Document, Topic, TopicChunk, Unit
from shared.syllabus import SyllabusIn, replace_syllabus, start_mapping

router = APIRouter(prefix="/courses", tags=["syllabus"])


class TopicSource(BaseModel):
    document_id: uuid.UUID
    filename: str
    page: int


class TopicOut(BaseModel):
    id: uuid.UUID
    title: str
    sources: list[TopicSource]  # where the notes cover it; empty = not covered


class UnitOut(BaseModel):
    id: uuid.UUID
    title: str
    hours: int | None
    marks: int | None
    topics: list[TopicOut]


class SyllabusOut(BaseModel):
    status: str  # none | extracting | needs_review | mapping | confirmed | failed
    error: str | None
    units: list[UnitOut]
    covered: int  # topics with at least one matching notes passage
    total: int


@router.get("/{course_id}/syllabus")
def get_syllabus(course_id: uuid.UUID, user: CurrentUser, session: DbSession) -> SyllabusOut:
    """The frontend polls this while the status is `extracting` or `mapping`."""
    return _syllabus_out(session, get_owned_course(session, user, course_id))


@router.put("/{course_id}/syllabus")
def save_syllabus(
    course_id: uuid.UUID, body: SyllabusIn, user: CurrentUser, session: DbSession
) -> SyllabusOut:
    """Save the student's reviewed (or hand-typed) units and topics, then map coverage.

    PUT = "replace the whole syllabus with this one": sending the same body twice
    gives the same result (idempotent), so a retried request is harmless.
    """
    course = get_owned_course(session, user, course_id)
    if not any(unit.topics for unit in body.units):
        raise HTTPException(status_code=422, detail="add at least one topic")
    replace_syllabus(session, course, body)
    course.syllabus_error = None
    # Also stops a still-running LLM extraction from overwriting these edits: it only
    # saves while the status is "extracting".
    start_mapping(session, course)
    session.commit()
    return _syllabus_out(session, course)


def _syllabus_out(session: Session, course: Course) -> SyllabusOut:
    units = session.scalars(
        select(Unit).where(Unit.course_id == course.id).order_by(Unit.position)
    ).all()
    topics = session.scalars(
        select(Topic).where(Topic.course_id == course.id).order_by(Topic.position)
    ).all()

    # Where each topic is covered, best match first. One query for the whole course.
    sources: dict[uuid.UUID, list[TopicSource]] = defaultdict(list)
    rows = session.execute(
        select(TopicChunk.topic_id, Chunk.document_id, Document.filename, Chunk.page)
        .join(Chunk, Chunk.id == TopicChunk.chunk_id)
        .join(Document, Document.id == Chunk.document_id)
        .join(Topic, Topic.id == TopicChunk.topic_id)
        .where(Topic.course_id == course.id, Topic.user_id == course.user_id)
        .order_by(TopicChunk.score.desc())
    )
    for topic_id, document_id, filename, page in rows:
        sources[topic_id].append(TopicSource(document_id=document_id, filename=filename, page=page))

    topics_by_unit: dict[uuid.UUID, list[TopicOut]] = defaultdict(list)
    for topic in topics:
        topics_by_unit[topic.unit_id].append(
            TopicOut(id=topic.id, title=topic.title, sources=sources.get(topic.id, []))
        )
    return SyllabusOut(
        status=course.syllabus_status,
        error=course.syllabus_error,
        units=[
            UnitOut(
                id=unit.id,
                title=unit.title,
                hours=unit.hours,
                marks=unit.marks,
                topics=topics_by_unit.get(unit.id, []),
            )
            for unit in units
        ],
        covered=sum(1 for topic in topics if sources.get(topic.id)),
        total=len(topics),
    )
