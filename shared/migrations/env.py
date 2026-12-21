"""Alembic runs this file for every migration command.

It connects using the app's own settings (DATABASE_URL from the environment or .env),
so local Postgres and Neon are migrated the same way, and no URL is written in a file.
"""

from alembic import context
from sqlalchemy import create_engine, pool

from shared.config import get_settings
from shared.db import sqlalchemy_url
from shared.logs import configure_logging
from shared.models import Base

settings = get_settings()
configure_logging(settings.log_level)

# Lets `alembic revision --autogenerate` compare the models with the database.
target_metadata = Base.metadata

if context.is_offline_mode():
    raise SystemExit("Offline (SQL script) mode isn't used here; run against a database.")

# NullPool: a migration is a one-off command, so there's no point keeping a pool of connections.
engine = create_engine(sqlalchemy_url(settings.database_url), poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()
