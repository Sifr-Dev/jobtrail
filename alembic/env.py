import os

from alembic import context
from sqlalchemy import create_engine

from app.db import Base
from app import models  # noqa: F401  registers the tables

target_metadata = Base.metadata


def _url() -> str:
    return context.config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL", "sqlite:///./jobtrail.db")


def run_migrations_online() -> None:
    conn = context.config.attributes.get("connection")
    if conn is None:
        engine = create_engine(_url())
        with engine.connect() as c:
            _run(c)
    else:
        _run(conn)


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
