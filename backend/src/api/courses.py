"""Courses and document uploads.

Every query filters by the current user's id (multi-tenancy, DESIGN.md §10). Another
user's course returns 404, not 403, so the API doesn't even reveal that it exists.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import CurrentUser, DbSession
from api.uploads import (
    MAX_FILE_BYTES,
    MAX_FILES_PER_UPLOAD,
    UploadRejected,
    check_pdf,
    safe_filename,
)
from shared.jobs import enqueue
from shared.models import Course, Document, DocumentFile, User

router = APIRouter(prefix="/courses", tags=["courses"])

DocumentKind = Literal["syllabus", "notes", "past_paper", "question_set"]


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    exam_date: date | None = None
    daily_minutes: int = Field(default=60, ge=15, le=720)


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # build from a SQLAlchemy object

    id: uuid.UUID
    name: str
    exam_date: date | None
    daily_minutes: int


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    kind: str
    status: str
    page_count: int | None
    error: str | None


class UploadedDocument(DocumentOut):
    duplicate: bool  # True if this exact file was already in the course


def get_owned_course(session: Session, user: User, course_id: uuid.UUID) -> Course:
    course = session.scalars(
        select(Course).where(Course.id == course_id, Course.user_id == user.id)
    ).one_or_none()
    if course is None:
        raise HTTPException(status_code=404, detail="course not found")
    return course


@router.post("", status_code=201)
def create_course(body: CourseIn, user: CurrentUser, session: DbSession) -> CourseOut:
    course = Course(user_id=user.id, **body.model_dump())
    session.add(course)
    session.commit()
    return CourseOut.model_validate(course)


@router.get("")
def list_courses(user: CurrentUser, session: DbSession) -> list[CourseOut]:
    courses = session.scalars(
        select(Course).where(Course.user_id == user.id).order_by(Course.created_at)
    )
    return [CourseOut.model_validate(course) for course in courses]


@router.get("/{course_id}")
def get_course(course_id: uuid.UUID, user: CurrentUser, session: DbSession) -> CourseOut:
    return CourseOut.model_validate(get_owned_course(session, user, course_id))


@router.post("/{course_id}/documents", status_code=202)
def upload_documents(
    course_id: uuid.UUID,
    files: Annotated[list[UploadFile], File()],
    kind: Annotated[DocumentKind, Form()],
    user: CurrentUser,
    session: DbSession,
) -> list[UploadedDocument]:
    """Accept 1–5 PDFs and queue them for processing. Returns 202: work happens later."""
    course = get_owned_course(session, user, course_id)
    if not 1 <= len(files) <= MAX_FILES_PER_UPLOAD:
        raise HTTPException(422, f"upload 1 to {MAX_FILES_PER_UPLOAD} files at a time")

    # Step 1: validate EVERY file before saving anything, so one bad file rejects the
    # whole upload instead of leaving it half-saved.
    checked: list[tuple[str, bytes, str]] = []
    for upload in files:
        filename = safe_filename(upload.filename)
        content = upload.file.read(MAX_FILE_BYTES + 1)  # +1 byte detects "too big"
        try:
            checked.append((filename, content, check_pdf(filename, content)))
        except UploadRejected as error:
            raise HTTPException(status_code=422, detail=str(error)) from None

    # Step 2: save new documents, their bytes and their jobs in ONE transaction.
    results: list[UploadedDocument] = []
    added: dict[str, Document] = {}  # sha256 -> document added in this request
    queued_any = False
    for filename, content, sha256 in checked:
        # Idempotency: the same file again (earlier, or twice in this upload) returns
        # the existing document instead of creating a duplicate.
        existing = (
            added.get(sha256)
            or session.scalars(
                select(Document).where(Document.course_id == course.id, Document.sha256 == sha256)
            ).one_or_none()
        )
        if existing is not None:
            if existing.status == "failed":
                # Uploading a failed document again means "try again": without this,
                # duplicate detection would return the failed document forever.
                existing.status = "queued"
                existing.error = None
                session.merge(DocumentFile(document_id=existing.id, content=content))
                enqueue(session, "process_document", {"document_id": str(existing.id)})
                queued_any = True
            results.append(_uploaded(existing, duplicate=True))
            continue

        document = Document(
            user_id=user.id,
            course_id=course.id,
            kind=kind,
            filename=filename,
            mime_type="application/pdf",
            sha256=sha256,
            status="queued",
        )
        session.add(document)
        session.flush()  # sends the INSERT now, so document.id is known for the next rows
        session.add(DocumentFile(document_id=document.id, content=content))
        enqueue(session, "process_document", {"document_id": str(document.id)})
        added[sha256] = document
        queued_any = True
        results.append(_uploaded(document, duplicate=False))

    if kind == "syllabus" and queued_any:
        # Show "reading your syllabus…" straight away, not only once the worker starts.
        course.syllabus_status = "extracting"
        course.syllabus_error = None
    session.commit()
    return results


@router.get("/{course_id}/documents")
def list_documents(
    course_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> list[DocumentOut]:
    """The frontend polls this to see when documents become `ready` (or `failed`)."""
    course = get_owned_course(session, user, course_id)
    documents = session.scalars(
        select(Document)
        .where(Document.course_id == course.id, Document.user_id == user.id)
        .order_by(Document.created_at)
    )
    return [DocumentOut.model_validate(document) for document in documents]


def _uploaded(document: Document, duplicate: bool) -> UploadedDocument:
    return UploadedDocument(
        **DocumentOut.model_validate(document).model_dump(), duplicate=duplicate
    )
