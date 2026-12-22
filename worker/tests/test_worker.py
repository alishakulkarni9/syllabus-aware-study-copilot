"""End-to-end worker tests against Docker's Postgres, with a fake (instant) embedder."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from shared.ingest import process_document
from shared.jobs import PermanentJobError, enqueue
from shared.llm import LLMRouter
from shared.models import Chunk, Document, DocumentFile, Job
from shared.testing import FakeEmbedder, create_document, make_pdf
from worker.handlers import build_handlers
from worker.loop import run_once


def _chunk_count(session: Session, document_id) -> int:
    return session.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.document_id == document_id)
    )


def test_process_document_creates_chunks_and_deletes_the_file(session_factory):
    with session_factory() as session:
        document = create_document(session, make_pdf(["Deadlocks.", "Paging.", "Threads."]))

        process_document(session, document.id, FakeEmbedder())

        session.refresh(document)
        assert (document.status, document.page_count) == ("ready", 3)
        assert _chunk_count(session, document.id) == 3
        assert session.get(DocumentFile, document.id) is None  # D7: original not kept


def test_processing_twice_does_not_duplicate_chunks(session_factory):
    with session_factory() as session:
        document = create_document(session, make_pdf(["Only page."]))
        # Simulate an interrupted first attempt that left chunks behind but kept the file.
        process_document(session, document.id, FakeEmbedder())
        session.add(DocumentFile(document_id=document.id, content=make_pdf(["Only page."])))
        session.commit()

        process_document(session, document.id, FakeEmbedder())

        assert _chunk_count(session, document.id) == 1


def test_pdf_without_text_is_a_permanent_error(session_factory):
    with session_factory() as session:
        document = create_document(session, make_pdf([""]))  # like a scanned page
        with pytest.raises(PermanentJobError):
            process_document(session, document.id, FakeEmbedder())


def _queue_document(session_factory: sessionmaker[Session], pdf: bytes):
    """Queue a document under a UNIQUE job type, and return handlers for only that type.

    WHY: the dev database may hold real `process_document` jobs (e.g. a PDF you
    uploaded through /docs). A test must never claim those and store fake vectors.
    """
    job_type = f"test-process-{uuid.uuid4()}"
    with session_factory() as session:
        document = create_document(session, pdf)
        job = enqueue(session, job_type, {"document_id": str(document.id)})
        session.commit()
        ids = (document.id, job.id)
    all_handlers = build_handlers(FakeEmbedder(), LLMRouter([]), topic_match_threshold=0.7)
    handlers = {job_type: all_handlers["process_document"]}
    return *ids, handlers


def test_run_once_processes_a_queued_document(session_factory):
    document_id, job_id, handlers = _queue_document(session_factory, make_pdf(["Some notes."]))

    assert run_once(session_factory, handlers) is True
    assert run_once(session_factory, handlers) is False  # queue now empty for this type

    with session_factory() as session:
        assert session.get_one(Job, job_id).status == "done"
        assert session.get_one(Document, document_id).status == "ready"


def test_corrupt_pdf_ends_failed_with_a_friendly_message(session_factory):
    document_id, job_id, handlers = _queue_document(session_factory, b"%PDF-1.4\nnot really a pdf")

    run_once(session_factory, handlers)

    with session_factory() as session:
        assert session.get_one(Job, job_id).status == "dead"  # no pointless retries
        document = session.get_one(Document, document_id)
        assert document.status == "failed"
        assert document.error == "the file couldn't be read as a PDF"
