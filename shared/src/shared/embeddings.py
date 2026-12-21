"""Local text embeddings (DESIGN.md D6): no API calls, no quota, works offline.

An embedding turns text into a list of numbers (a vector) so that texts with
similar MEANING get vectors that are close together. That's what makes
"find the passages about deadlocks" work even when the words differ.
"""

from fastembed import TextEmbedding

# 384 dimensions, which must match models.EMBEDDING_DIM. Small and fast on CPU.
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


class LocalEmbedder:
    """Loads the model once (slow: a ~130 MB download the first time, ~1–2 s after), then reuses it.

    Create ONE per process and share it.
    """

    def __init__(self, cache_dir: str) -> None:
        self._model = TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=cache_dir)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # "passage" vs "query": this model family is trained to embed stored passages
        # and search questions slightly differently, which improves retrieval.
        return [vector.tolist() for vector in self._model.passage_embed(texts, batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.query_embed(text))).tolist()
