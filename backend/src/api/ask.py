"""Ask a question about a course's notes: hybrid search → LLM → cited answer.

Stateless for now (no chat history saved). Chats and streaming arrive with the frontend.
"""

import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from api.courses import get_owned_course
from api.deps import CurrentUser, DbSession, EmbedderDep
from api.rate_limit import enforce_daily_ask_limit
from shared.answering import answer_question, snippet
from shared.retrieval import hybrid_search

router = APIRouter(tags=["ask"])


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class SourceOut(BaseModel):
    number: int  # matches the [n] citations in the answer
    document_id: uuid.UUID
    filename: str
    page: int
    snippet: str


class AskOut(BaseModel):
    answer: str
    sources: list[SourceOut]
    provider: str | None
    degraded: bool


@router.post("/courses/{course_id}/ask")
def ask(
    course_id: uuid.UUID,
    body: AskIn,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    embedder: EmbedderDep,
) -> AskOut:
    course = get_owned_course(session, user, course_id)
    enforce_daily_ask_limit(request, user)  # after the 404 check: bad ids don't cost quota
    sources = hybrid_search(
        session, user.id, course.id, body.question, embedder.embed_query(body.question)
    )
    # End the transaction BEFORE the slow LLM call (up to 30 s): this returns the DB
    # connection to the pool, so a few slow answers can't use up all 7 connections.
    session.commit()
    answer = answer_question(body.question, sources, request.app.state.llm_router)
    return AskOut(
        answer=answer.text,
        sources=[
            SourceOut(
                number=number,
                document_id=source.document_id,
                filename=source.filename,
                page=source.page,
                snippet=snippet(source.text),
            )
            for number, source in enumerate(answer.sources, start=1)
        ],
        provider=answer.provider,
        degraded=answer.degraded,
    )
