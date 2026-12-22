"""The Q&A job: batching, resuming, citations, and both modes."""

import json
import uuid

import pytest
from sqlalchemy import select

from shared.ingest import process_document
from shared.llm import LLMRouter
from shared.models import Course, QaItem, QaSet
from shared.qa import batch_size, mark_set_failed, qa_step, renumber_citations, words_for
from shared.retrieval import Source
from shared.testing import FakeEmbedder, FakeProvider, create_course, create_document, make_pdf

# ---------- Pure logic ----------


def test_answer_length_follows_the_marks():
    assert (words_for(2), words_for(5), words_for(10)) == (50, 150, 375)
    assert words_for(7) == 259  # not in the table: about 37 words per mark
    assert (batch_size(2), batch_size(5), batch_size(10)) == (5, 5, 3)


def _source(n: int) -> Source:
    return Source(chunk_id=n, document_id=uuid.uuid4(), filename=f"f{n}.pdf", page=n, text="t")


def test_citations_are_renumbered_per_answer():
    sources = [_source(1), _source(2), _source(3)]

    text, cited = renumber_citations("A [3]. B 【1】[3]. C [9].", sources)

    assert text == "A [1]. B [2][1]. C ."  # [9] matches no source: dropped
    assert [s.page for s in cited] == [3, 1]


# ---------- The job (needs Postgres) ----------


def _answers(*entries: tuple[int, str, bool]) -> str:
    return json.dumps({"answers": [{"n": n, "answer": a, "from_notes": f} for n, a, f in entries]})


def _course_with_notes(session) -> Course:
    course = create_course(session)
    notes = create_document(session, make_pdf(["A semaphore guards a shared resource."]), course)
    process_document(session, notes.id, FakeEmbedder())
    return course


def _questions_set(session, course: Course, questions: list[tuple[str, int]]) -> QaSet:
    qa_set = QaSet(user_id=course.user_id, course_id=course.id, title="T", mode="questions")
    session.add(qa_set)
    session.flush()
    session.add_all(
        QaItem(user_id=course.user_id, set_id=qa_set.id, position=i, question=q, marks=m)
        for i, (q, m) in enumerate(questions)
    )
    session.commit()
    return qa_set


def _items(session, qa_set: QaSet) -> list[QaItem]:
    return list(
        session.scalars(
            select(QaItem)
            .where(QaItem.set_id == qa_set.id)
            .order_by(QaItem.position)
            .execution_options(populate_existing=True)
        )
    )


def test_questions_are_answered_from_the_notes_then_the_set_is_done(session_factory):
    reply = _answers((1, "A semaphore guards it [1].", True), (2, "General answer.", False))
    provider = FakeProvider("fake", reply=reply)
    with session_factory() as session:
        qa_set = _questions_set(
            session, _course_with_notes(session), [("What is a semaphore?", 5), ("What is AI?", 2)]
        )

        qa_step(session, qa_set.id, LLMRouter([provider]), FakeEmbedder())  # one batch
        qa_step(session, qa_set.id, LLMRouter([provider]), FakeEmbedder())  # nothing left

        first, second = _items(session, qa_set)
        assert (first.answer, first.from_notes) == ("A semaphore guards it [1].", True)
        assert first.sources[0]["filename"] == "notes.pdf"
        assert (second.from_notes, second.sources) == (False, [])
        session.refresh(qa_set)
        assert qa_set.status == "done"
    prompt = provider.calls[0][1]["content"]
    assert "(5 marks, about 150 words) What is a semaphore?" in prompt
    assert "A semaphore guards a shared resource." in prompt  # the notes were sent
    assert len(provider.calls) == 1  # the second step needed no LLM call


def test_a_skipped_question_is_answered_on_the_next_run(session_factory):
    # The model answered only question 1 of 2. Question 2 stays unanswered (resumable).
    with session_factory() as session:
        qa_set = _questions_set(
            session, _course_with_notes(session), [("Q one?", 2), ("Q two?", 2)]
        )

        qa_step(
            session,
            qa_set.id,
            LLMRouter([FakeProvider("a", _answers((1, "One.", True)))]),
            FakeEmbedder(),
        )
        assert [i.answer for i in _items(session, qa_set)] == ["One.", None]

        qa_step(
            session,
            qa_set.id,
            LLMRouter([FakeProvider("b", _answers((1, "Two.", True)))]),
            FakeEmbedder(),
        )
        assert [i.answer for i in _items(session, qa_set)] == ["One.", "Two."]


def test_a_batch_with_no_usable_answers_fails_and_saves_nothing(session_factory):
    with session_factory() as session:
        qa_set = _questions_set(session, _course_with_notes(session), [("Q?", 2)])
        provider = FakeProvider("a", _answers((7, "Wrong number.", True)))

        with pytest.raises(RuntimeError):
            qa_step(session, qa_set.id, LLMRouter([provider]), FakeEmbedder())

        session.rollback()
        assert _items(session, qa_set)[0].answer is None


def test_generate_mode_writes_questions_first_then_answers_them(session_factory):
    with session_factory() as session:
        course = _course_with_notes(session)
        qa_set = QaSet(
            user_id=course.user_id,
            course_id=course.id,
            title="Generated",
            mode="generate",
            marks=10,
            requested_count=2,
        )
        session.add(qa_set)
        session.commit()
        writer = FakeProvider(
            "w",
            json.dumps(
                {"questions": ["Explain semaphores.", "Explain semaphores.", "What is a deadlock?"]}
            ),
        )

        qa_step(session, qa_set.id, LLMRouter([writer]), FakeEmbedder())

        items = _items(session, qa_set)
        # duplicates removed, then cut to the requested count; marks come from the set
        assert [(i.question, i.marks) for i in items] == [
            ("Explain semaphores.", 10),
            ("What is a deadlock?", 10),
        ]
        assert (
            "Write exactly 2 different questions, each worth 10 marks"
            in writer.calls[0][0]["content"]
        )

        answerer = FakeProvider("a", _answers((1, "Long answer [1].", True), (2, "Another.", True)))
        qa_step(session, qa_set.id, LLMRouter([answerer]), FakeEmbedder())
        assert all(i.answer for i in _items(session, qa_set))


def test_a_set_that_gives_up_is_paused_with_a_message(session_factory):
    with session_factory() as session:
        qa_set = _questions_set(session, _course_with_notes(session), [("Q?", 2)])

        mark_set_failed(session, qa_set.id)

        session.refresh(qa_set)
        assert qa_set.status == "failed"
        assert "Resume" in qa_set.error
