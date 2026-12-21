"""Database engine and sessions (SQLAlchemy 2.0, synchronous, psycopg 3 driver).

WHY synchronous: simpler to read and debug, and simpler migrations. FastAPI runs
normal `def` routes in a thread pool, which is plenty for this project's scale.
"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def sqlalchemy_url(url: str) -> str:
    """Name the driver in the URL.

    Neon and most platforms give `postgresql://…` (sometimes the older `postgres://…`).
    SQLAlchemy needs `postgresql+psycopg://…` to know it should use psycopg 3.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def make_engine(database_url: str) -> Engine:
    # The engine holds a POOL of connections that are reused across requests,
    # because opening a new Postgres connection is slow (tens of ms, more over TLS).
    return create_engine(
        sqlalchemy_url(database_url),
        pool_size=5,  # small on purpose: Neon's free tier limits connections
        max_overflow=2,
        # Checks a pooled connection is still alive before using it. Neon's
        # scale-to-zero silently closes idle connections; without this, the
        # first query after an idle period would fail.
        pool_pre_ping=True,
        pool_recycle=300,  # replace connections older than 5 minutes
        connect_args={"connect_timeout": 3},  # fail fast instead of hanging when the DB is down
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False: objects stay readable after commit (no surprise extra queries).
    return sessionmaker(engine, expire_on_commit=False)
