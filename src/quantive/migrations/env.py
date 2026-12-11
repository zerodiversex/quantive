"""Alembic runs against the direct Neon URL. The API uses the pooled URL."""

from sqlalchemy import create_engine, pool

from alembic import context
from quantive.db import direct_database_url
from quantive.tables import SQLModel

config = context.config
target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=direct_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        direct_database_url(),
        poolclass=pool.NullPool,
        connect_args={"prepare_threshold": None, "connect_timeout": 20},
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
