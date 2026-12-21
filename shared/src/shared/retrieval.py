"""Hybrid search over a course's chunks (DESIGN.md §6.2).

Two searches, each good at something different:
- VECTOR search finds passages with similar MEANING ("mutual exclusion" ≈ "only one
  process at a time"), even when the words differ.
- KEYWORD search (Postgres full-text) finds EXACT terms: names, acronyms and formulas
  like "LRU" or "Banker's algorithm", which embeddings can blur.
Their rankings are merged with Reciprocal Rank Fusion (RRF).

Every query filters by user_id AND course_id (multi-tenancy, DESIGN.md §10).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from shared.models import Chunk, Document

CANDIDATES_PER_SEARCH = 20
# The standard RRF constant: it stops the #1 result of one list from dominating.
RRF_K = 60


class QueryEmbedder(Protocol):
    def embed_query(self, text: str) -> list[float]: ...


@dataclass(frozen=True)
class Source:
    chunk_id: int
    document_id: uuid.UUID
    filename: str
    page: int
    text: str


def rrf_merge(*rankings: list[int], k: int = RRF_K) -> list[int]:
    """Merge ranked lists: each item scores the sum of 1 / (k + rank) over the lists.

    WHY ranks and not raw scores: cosine distances and text-search scores are on
    completely different scales and can't be added. Ranks can. An item ranked well
    in BOTH lists beats one ranked first in only one.
    """
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] += 1 / (k + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))


def hybrid_search(
    session: Session,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    query: str,
    query_vector: list[float],
    limit: int = 5,
) -> list[Source]:
    owned = (Chunk.user_id == user_id, Chunk.course_id == course_id)

    # pgvector: the HNSW index finds nearest neighbours across ALL users, then the
    # WHERE filter removes other users' chunks, which can leave fewer than 20.
    # An iterative scan keeps searching the index until enough rows pass the filter.
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    vector_ids = session.scalars(
        select(Chunk.id)
        .where(*owned)
        .order_by(Chunk.embedding.cosine_distance(query_vector))
        .limit(CANDIDATES_PER_SEARCH)
    ).all()

    # websearch_to_tsquery understands normal user input ("banker's algorithm",
    # quotes, -exclusions) and never raises a syntax error.
    tsquery = func.websearch_to_tsquery("english", query)
    keyword_ids = session.scalars(
        select(Chunk.id)
        .where(*owned, Chunk.tsv.op("@@")(tsquery))
        .order_by(func.ts_rank_cd(Chunk.tsv, tsquery).desc())
        .limit(CANDIDATES_PER_SEARCH)
    ).all()

    best_ids = rrf_merge(list(vector_ids), list(keyword_ids))[:limit]
    if not best_ids:
        return []
    rows = session.execute(
        select(Chunk.id, Chunk.document_id, Document.filename, Chunk.page, Chunk.text)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id.in_(best_ids), *owned)
    ).all()
    by_id = {row.id: row for row in rows}
    return [
        Source(
            chunk_id=row.id,
            document_id=row.document_id,
            filename=row.filename,
            page=row.page,
            text=row.text,
        )
        for row in (by_id[chunk_id] for chunk_id in best_ids if chunk_id in by_id)
    ]
