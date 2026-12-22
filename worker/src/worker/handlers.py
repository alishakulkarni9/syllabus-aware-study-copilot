"""Which function runs each job type, and what to do when a job type gives up.

To add a job type: write its `run` and `give_up` functions, then add one entry below.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from shared.ingest import Embedder, mark_document_failed, process_document
from shared.llm import LLMRouter
from shared.qa import mark_set_failed, qa_step


@dataclass(frozen=True)
class Handler:
    run: Callable[[Session, dict], None]
    # Called once the job is dead, so the student sees a clear failure instead of
    # something stuck in "processing" forever.
    give_up: Callable[[Session, dict, str], None]


def build_handlers(embedder: Embedder, bulk_router: LLMRouter) -> dict[str, Handler]:
    def run_process_document(session: Session, payload: dict) -> None:
        process_document(session, uuid.UUID(payload["document_id"]), embedder)

    def give_up_process_document(session: Session, payload: dict, message: str) -> None:
        mark_document_failed(session, uuid.UUID(payload["document_id"]), message)

    def run_qa_step(session: Session, payload: dict) -> None:
        qa_step(session, uuid.UUID(payload["set_id"]), bulk_router, embedder)

    def give_up_qa_step(session: Session, payload: dict, message: str) -> None:
        mark_set_failed(session, uuid.UUID(payload["set_id"]))

    return {
        "process_document": Handler(run=run_process_document, give_up=give_up_process_document),
        "qa_step": Handler(run=run_qa_step, give_up=give_up_qa_step),
    }
