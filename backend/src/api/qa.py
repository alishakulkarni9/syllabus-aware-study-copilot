"""Q&A sets: start one, follow its progress, read it, resume it. The work itself
happens in the worker (shared/qa.py)."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.courses import get_owned_course
from api.deps import CurrentUser, DbSession
from api.rate_limit import enforce_daily_qa_limit
from shared.models import Document, QaItem, QaSet, User
from shared.qa import MAX_QUESTIONS, start_set

router = APIRouter(prefix="/courses", tags=["qa"])


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    marks: int = Field(ge=1, le=20)


class QaSetIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    mode: Literal["questions", "generate"]
    # mode "questions":
    questions: list[QuestionIn] = Field(default=[], max_length=MAX_QUESTIONS)
    # mode "generate":
    marks: int | None = Field(default=None, ge=1, le=20)
    count: int | None = Field(default=None, ge=1, le=MAX_QUESTIONS)
    document_ids: list[uuid.UUID] | None = None  # None = all notes

    @model_validator(mode="after")
    def check_mode(self) -> "QaSetIn":
        if self.mode == "questions" and not self.questions:
            raise ValueError("add at least one question")
        if self.mode == "generate" and (self.marks is None or self.count is None):
            raise ValueError("choose the marks and how many questions to write")
        return self


class QaSetSummary(BaseModel):
    id: uuid.UUID
    title: str
    mode: str
    status: str  # queued | running | done | failed
    error: str | None
    total: int  # 0 while a "generate" set is still writing its questions
    answered: int
    created_at: datetime


class QaItemOut(BaseModel):
    id: uuid.UUID
    question: str
    marks: int
    answer: str | None  # None = not answered yet
    from_notes: bool | None
    sources: list[dict] | None


class QaSetOut(QaSetSummary):
    items: list[QaItemOut]


@router.post("/{course_id}/qa", status_code=201)
def create_qa_set(
    course_id: uuid.UUID, body: QaSetIn, request: Request, user: CurrentUser, session: DbSession
) -> QaSetOut:
    course = get_owned_course(session, user, course_id)
    ready_notes = set(
        session.scalars(
            select(Document.id).where(
                Document.course_id == course.id,
                Document.user_id == user.id,
                Document.kind == "notes",
                Document.status == "ready",
            )
        )
    )
    if not ready_notes:
        raise HTTPException(422, "upload some notes first and wait until they're Ready")
    if body.document_ids is not None and not set(body.document_ids) <= ready_notes:
        raise HTTPException(422, "some of the chosen notes aren't in this course or aren't ready")
    enforce_daily_qa_limit(request, user)  # after validation: mistakes don't cost quota

    qa_set = QaSet(
        user_id=user.id,
        course_id=course.id,
        title=body.title.strip(),
        mode=body.mode,
        marks=body.marks if body.mode == "generate" else None,
        requested_count=body.count if body.mode == "generate" else None,
        document_ids=[str(d) for d in body.document_ids] if body.document_ids else None,
    )
    session.add(qa_set)
    session.flush()
    if body.mode == "questions":
        session.add_all(
            QaItem(
                user_id=user.id,
                set_id=qa_set.id,
                position=position,
                question=q.question.strip(),
                marks=q.marks,
            )
            for position, q in enumerate(body.questions)
        )
    start_set(session, qa_set)  # the set and its first job are saved together
    session.commit()
    return _set_out(session, qa_set)


@router.get("/{course_id}/qa")
def list_qa_sets(course_id: uuid.UUID, user: CurrentUser, session: DbSession) -> list[QaSetSummary]:
    """Newest first. The frontend polls this while a set is queued or running."""
    course = get_owned_course(session, user, course_id)
    sets = session.scalars(
        select(QaSet)
        .where(QaSet.course_id == course.id, QaSet.user_id == user.id)
        .order_by(QaSet.created_at.desc())
    ).all()
    counts = _counts(session, [s.id for s in sets])
    return [_summary(s, *counts.get(s.id, (0, 0))) for s in sets]


@router.get("/{course_id}/qa/{set_id}")
def get_qa_set(
    course_id: uuid.UUID, set_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> QaSetOut:
    return _set_out(session, _owned_set(session, user, course_id, set_id))


@router.post("/{course_id}/qa/{set_id}/resume")
def resume_qa_set(
    course_id: uuid.UUID, set_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> QaSetOut:
    """Continue a paused (failed) set from its first unanswered question."""
    qa_set = _owned_set(session, user, course_id, set_id)
    if qa_set.status == "failed":
        qa_set.status = "queued"
        qa_set.error = None
        start_set(session, qa_set)
        session.commit()
    return _set_out(session, qa_set)  # resuming a set that isn't paused changes nothing


def _owned_set(session: Session, user: User, course_id: uuid.UUID, set_id: uuid.UUID) -> QaSet:
    qa_set = session.scalars(
        select(QaSet).where(
            QaSet.id == set_id, QaSet.course_id == course_id, QaSet.user_id == user.id
        )
    ).one_or_none()
    if qa_set is None:
        raise HTTPException(status_code=404, detail="Q&A set not found")
    return qa_set


def _counts(session: Session, set_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    """(total, answered) per set, in one query."""
    if not set_ids:
        return {}
    rows = session.execute(
        select(QaItem.set_id, func.count(), func.count(QaItem.answer))
        .where(QaItem.set_id.in_(set_ids))
        .group_by(QaItem.set_id)
    )
    return {set_id: (total, answered) for set_id, total, answered in rows}


def _summary(qa_set: QaSet, total: int, answered: int) -> QaSetSummary:
    return QaSetSummary(
        id=qa_set.id,
        title=qa_set.title,
        mode=qa_set.mode,
        status=qa_set.status,
        error=qa_set.error,
        total=total,
        answered=answered,
        created_at=qa_set.created_at,
    )


def _set_out(session: Session, qa_set: QaSet) -> QaSetOut:
    items = session.scalars(
        select(QaItem).where(QaItem.set_id == qa_set.id).order_by(QaItem.position)
    ).all()
    session.refresh(qa_set)  # created_at comes from the database
    summary = _summary(qa_set, len(items), sum(1 for i in items if i.answer is not None))
    return QaSetOut(
        **summary.model_dump(),
        items=[
            QaItemOut(
                id=i.id,
                question=i.question,
                marks=i.marks,
                answer=i.answer,
                from_notes=i.from_notes,
                sources=i.sources,
            )
            for i in items
        ],
    )
