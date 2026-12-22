"""Entry point: `uv run python -m worker` (from the repo root). Stop with Ctrl+C.

If it's stopped mid-job, that job's lease expires (5 minutes) and it's picked up
again automatically; chunks are rewritten, not duplicated.
"""

import logging

from shared.config import get_settings
from shared.db import make_engine, make_session_factory
from shared.embeddings import LocalEmbedder
from shared.llm import build_router
from shared.logs import configure_logging
from worker.handlers import build_handlers
from worker.loop import run_forever

logger = logging.getLogger("worker")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    session_factory = make_session_factory(make_engine(settings.database_url))

    logger.info("loading_embedding_model")  # first run downloads ~130 MB
    embedder = LocalEmbedder(cache_dir=settings.model_cache_dir)

    # Background jobs use the BULK provider chain (DESIGN.md §11).
    handlers = build_handlers(
        embedder, build_router(settings, "bulk"), settings.topic_match_threshold
    )
    logger.info("worker_started", extra={"poll_seconds": settings.worker_poll_seconds})
    try:
        run_forever(session_factory, handlers, settings.worker_poll_seconds)
    except KeyboardInterrupt:
        logger.info("worker_stopped")


if __name__ == "__main__":
    main()
