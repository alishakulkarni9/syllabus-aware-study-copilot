"""Which function runs each job type, and what to do when a job type gives up.

To add a job type: write its `run` and `give_up` functions, then add one entry below.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from shared.ingest import Embedder, mark_document_failed, process_document
from shared.llm import LLMRouter
from shared.syllabus import extract_syllabus, map_topics, mark_syllabus_failed

# Shown when automatic extraction gives up. The way forward is always open: the
# review editor lets the student type the units and topics themselves.
SYLLABUS_FAILED = (
    "We couldn't read the topics from your syllabus automatically. "
    "You can type them in yourself, or try uploading it again later."
)


@dataclass(frozen=True)
class Handler:
    run: Callable[[Session, dict], None]
    # Called once the job is dead, so the student sees a clear failure instead of
    # something stuck in "processing" forever.
    give_up: Callable[[Session, dict, str], None]


def build_handlers(
    embedder: Embedder, bulk_router: LLMRouter, topic_match_threshold: float
) -> dict[str, Handler]:
    def run_process_document(session: Session, payload: dict) -> None:
        process_document(session, uuid.UUID(payload["document_id"]), embedder)

    def give_up_process_document(session: Session, payload: dict, message: str) -> None:
        mark_document_failed(session, uuid.UUID(payload["document_id"]), message)

    def run_extract_syllabus(session: Session, payload: dict) -> None:
        extract_syllabus(
            session,
            uuid.UUID(payload["course_id"]),
            uuid.UUID(payload["document_id"]),
            bulk_router,
        )

    def give_up_extract_syllabus(session: Session, payload: dict, message: str) -> None:
        mark_syllabus_failed(session, uuid.UUID(payload["course_id"]), SYLLABUS_FAILED)

    def run_map_topics(session: Session, payload: dict) -> None:
        map_topics(session, uuid.UUID(payload["course_id"]), embedder, topic_match_threshold)

    def give_up_map_topics(session: Session, payload: dict, message: str) -> None:
        pass  # coverage stays as it was; the next notes upload or edit retries it

    return {
        "process_document": Handler(run=run_process_document, give_up=give_up_process_document),
        "extract_syllabus": Handler(run=run_extract_syllabus, give_up=give_up_extract_syllabus),
        "map_topics": Handler(run=run_map_topics, give_up=give_up_map_topics),
    }
