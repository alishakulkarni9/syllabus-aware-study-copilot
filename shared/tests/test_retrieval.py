"""Rank fusion (pure logic) and hybrid search against real Postgres (data isolation)."""

from shared.ingest import process_document
from shared.retrieval import hybrid_search, rrf_merge
from shared.testing import FakeEmbedder, create_document, make_pdf


def test_rrf_prefers_items_ranked_well_in_both_lists():
    # 2 is second in both lists; 1 and 3 are first in only one list each.
    assert rrf_merge([1, 2], [3, 2]) == [2, 1, 3]


def test_rrf_handles_empty_lists():
    assert rrf_merge([], []) == []
    assert rrf_merge([5, 6], []) == [5, 6]


def test_hybrid_search_finds_keyword_match_and_only_searches_own_course(session_factory):
    embedder = FakeEmbedder()  # identical vectors: the keyword search decides the order
    with session_factory() as session:
        mine = create_document(
            session,
            make_pdf(["Paging splits memory into frames.", "A semaphore guards a resource."]),
        )
        theirs = create_document(session, make_pdf(["My semaphore notes, not yours."]))
        process_document(session, mine.id, embedder)
        process_document(session, theirs.id, embedder)

        sources = hybrid_search(
            session,
            mine.user_id,
            mine.course_id,
            "semaphore",
            embedder.embed_query("semaphore"),
        )

    assert {source.document_id for source in sources} == {mine.id}
    assert sources[0].page == 2  # the page that actually mentions semaphores
    assert sources[0].filename == "notes.pdf"
