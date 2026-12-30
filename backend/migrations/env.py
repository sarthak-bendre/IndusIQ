"""Connects Alembic to Oracle as the schema owner."""

from logging.config import fileConfig

import app.models  # noqa: F401  Registers every table on Base.metadata.
from alembic import context
from app.core.config import MigrationSettings
from app.db.base import Base
from sqlalchemy import NullPool, create_engine

config = context.config
fileConfig(config.config_file_name, disable_existing_loggers=False)


def run_offline() -> None:
    """Print the SQL instead of running it: alembic upgrade head --sql"""
    context.configure(dialect_name="oracle", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    # Tests pass their own settings, so they never touch the development tables.
    settings = config.attributes.get("settings") or MigrationSettings()
    engine = create_engine(
        "oracle+oracledb://",
        connect_args={
            "user": settings.db_owner_user,
            "password": settings.db_owner_password.get_secret_value(),
            "dsn": settings.db_dsn,
            "tcp_connect_timeout": 10,
        },
        poolclass=NullPool,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
