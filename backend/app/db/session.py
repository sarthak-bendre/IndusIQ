"""Oracle connection pool, and one session per request."""

from collections.abc import Iterator
from typing import Annotated

import oracledb
from fastapi import Depends, Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import InvalidatePoolError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.connect import OracleConnector


def create_db_engine(settings: Settings) -> Engine:
    """Build the pool. Nothing connects until the first query, so the API starts without Oracle."""
    engine = create_engine(
        "oracle+oracledb://",
        creator=OracleConnector(
            timeout_seconds=settings.db_connect_timeout_seconds,
            max_attempts=settings.db_pool_size,
            user=settings.db_app_user,
            password=settings.db_app_password.get_secret_value(),
            dsn=settings.db_dsn,
        ),
        pool_size=settings.db_pool_size,
        max_overflow=0,
        pool_timeout=10,
        # Rows per trip to Oracle. Reports read thousands, and with the usual 100 the trips took longest.
        arraysize=1000,
        # Errors go to the log. The values in them may be names, prices or password hashes.
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def prepare_connection(connection, _record):
        # Table names resolve to the owner's tables; this grants no access to them.
        connection.current_schema = settings.db_owner_user
        connection.call_timeout = settings.db_idle_timeout_ms

    @event.listens_for(engine, "checkout")
    def test_connection(connection, _record, _proxy):
        """Test a pooled connection before use, so the API recovers when Oracle restarts.

        SQLAlchemy's pool_pre_ping does the same, but would wait for the full call timeout.
        """
        try:
            connection.ping()
        except oracledb.Error as error:
            # Every pooled connection is suspect now. The pool drops them and connects again.
            raise InvalidatePoolError() from error
        connection.call_timeout = settings.db_call_timeout_ms

    @event.listens_for(engine, "checkin")
    def shorten_timeout(connection, _record):
        # Closing a connection also waits for Oracle, so an idle one must not wait for long.
        if connection is not None:
            connection.call_timeout = settings.db_idle_timeout_ms

    return engine


def get_session(request: Request) -> Iterator[Session]:
    """Services commit. Anything not committed is rolled back when the session closes."""
    with request.app.state.session_factory() as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
