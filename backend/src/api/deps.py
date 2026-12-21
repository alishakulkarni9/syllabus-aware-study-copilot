"""Dependencies shared by routes: a DB session per request, and the current user.

Routes declare what they need with these type aliases, e.g.
    def create_course(body: CourseIn, user: CurrentUser, session: DbSession): ...
"""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from shared.models import User
from shared.retrieval import QueryEmbedder

DEV_USER_EMAIL = "dev@localhost"


def get_session(request: Request) -> Iterator[Session]:
    """One session per request, closed afterwards. Routes commit explicitly."""
    with request.app.state.session_factory() as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]


def get_current_user(request: Request, session: DbSession) -> User:
    """TEMPORARY until auth exists: every request acts as one local dev user.

    WHY it's safe to build everything on this now: every query already filters by
    user.id, so adding real login later only changes THIS function. It refuses to
    run in production, so it can never become a hole in a live system.
    """
    if request.app.state.settings.app_env == "production":
        raise HTTPException(status_code=401, detail="authentication required")

    # Create the dev user on first use. ON CONFLICT DO NOTHING makes this safe if two
    # requests do it at the same moment (no "duplicate email" error).
    session.execute(
        insert(User).values(email=DEV_USER_EMAIL).on_conflict_do_nothing(index_elements=["email"])
    )
    session.commit()
    return session.scalars(select(User).where(User.email == DEV_USER_EMAIL)).one()


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_embedder(request: Request) -> QueryEmbedder:
    """The embedding model, loaded on FIRST use and then shared by all requests.

    WHY lazily: loading takes seconds and ~100+ MB of RAM; doing it at startup would
    slow every restart and every test, even ones that never search.
    WHY the lock: two requests arriving together must not both load the model.
    The second `is None` check (inside the lock) is "double-checked locking".
    """
    state = request.app.state
    if state.embedder is None:
        with state.embedder_lock:
            if state.embedder is None:
                from shared.embeddings import LocalEmbedder  # heavy import, only when needed

                state.embedder = LocalEmbedder(cache_dir=state.settings.model_cache_dir)
    return state.embedder


EmbedderDep = Annotated[QueryEmbedder, Depends(get_embedder)]
