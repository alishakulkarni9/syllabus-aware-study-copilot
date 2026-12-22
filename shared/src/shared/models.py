"""Database tables for the thin slice (DESIGN.md §9). More tables arrive with their features.

Conventions used everywhere:
- Every user-owned table has `user_id`, and every query filters by it
  (multi-tenancy, DESIGN.md §10).
- Status/kind columns are String + CHECK constraint, not Postgres ENUM types, so adding a
  value later is a one-line migration.
- IDs and timestamps get defaults from the DATABASE (server_default), so rows created
  by any process (API, worker, a manual SQL fix) are consistent.

This file must match the migrations in shared/migrations/versions/.
"""

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sql_text  # renamed: Chunk has a column called "text"
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Must match the embedding model's output size (a 384-dimension model; DESIGN.md D6).
EMBEDDING_DIM = 384


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, server_default=sql_text("gen_random_uuid()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))  # set once auth exists
    created_at: Mapped[datetime] = _created_at()


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    exam_date: Mapped[date | None] = mapped_column(Date)
    daily_minutes: Mapped[int] = mapped_column(Integer, server_default=sql_text("60"))
    created_at: Mapped[datetime] = _created_at()


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('syllabus', 'notes', 'past_paper', 'question_set')", name="documents_kind"
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed')", name="documents_status"
        ),
        # Idempotent uploads: the same file can't be added to the same course twice.
        # (Per course rather than per user, so the same notes can be used in two courses.)
        UniqueConstraint("course_id", "sha256", name="documents_course_sha256"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(50))
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), server_default=sql_text("'queued'"))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()


class DocumentFile(Base):
    """An uploaded file's bytes, kept ONLY until processing succeeds (DESIGN.md D7).

    WHY in the database and not on disk: Render's disk is wiped on every restart, so a
    file saved there could vanish before the worker reads it. Here the bytes are saved
    in the same transaction as the document and its job, so they can't get out of step.
    """

    __tablename__ = "document_files"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_user_course", "user_id", "course_id"),
        # HNSW = an approximate nearest-neighbour index: fast similarity search
        # without comparing the query to every chunk. Cosine distance suits text embeddings.
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # GIN index on the full-text column: the keyword half of hybrid search.
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # user_id and course_id are repeated here on purpose, so searches can filter
    # without joining to documents (DESIGN.md §9).
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int] = mapped_column(Integer)  # 1-based, for citations
    position: Mapped[int] = mapped_column(Integer)  # order of the chunk within the document
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    # Generated by Postgres from `text`, so it can never be out of sync.
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True)
    )


class QaSet(Base):
    """A requested set of exam-style questions and answers (shared/qa.py explains the job).

    mode "questions": the student supplied the questions; we answer them from the notes.
    mode "generate":  we write `requested_count` questions from the notes, then answer them.
    """

    __tablename__ = "qa_sets"
    __table_args__ = (
        CheckConstraint("mode IN ('questions', 'generate')", name="qa_sets_mode"),
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="qa_sets_status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), server_default=sql_text("'queued'"))
    # Only for mode "generate": marks per question, how many, and from which notes
    # (a list of document ids; NULL = all of the course's notes).
    marks: Mapped[int | None] = mapped_column(Integer)
    requested_count: Mapped[int | None] = mapped_column(Integer)
    document_ids: Mapped[list | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()


class QaItem(Base):
    """One question in a set. `answer` stays NULL until a batch answers it, so the job
    can always see what's left to do (that's what makes it resumable)."""

    __tablename__ = "qa_items"
    __table_args__ = (Index("ix_qa_items_set_position", "set_id", "position"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("qa_sets.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    marks: Mapped[int] = mapped_column(Integer)
    answer: Mapped[str | None] = mapped_column(Text)
    # True = answered from the notes; False = labelled "Not from your notes".
    from_notes: Mapped[bool | None] = mapped_column(Boolean)
    # The passages the answer cites, in citation order: [{document_id, filename, page}].
    sources: Mapped[list | None] = mapped_column(JSONB)


class Job(Base):
    """A background job. The `jobs` table IS the queue (DESIGN.md D5)."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed', 'dead')", name="jobs_status"
        ),
        # The worker's main query: "queued jobs whose run_after has passed".
        Index("ix_jobs_status_run_after", "status", "run_after"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), server_default=sql_text("'queued'"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, server_default=sql_text("3"))
    # Retries with backoff set run_after in the future.
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # A lease: if the worker dies mid-job, the lock expires and the job can be picked up again.
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
