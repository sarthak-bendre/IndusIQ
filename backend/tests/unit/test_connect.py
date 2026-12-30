"""Oracle can accept a connection and then never answer. No request may hang on that."""

import socket
import time
from threading import Event

import oracledb
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.connect import OracleConnector
from app.main import create_app


@pytest.fixture
def frozen_oracle():
    """A listener that accepts connections and says nothing."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield f"127.0.0.1:{server.getsockname()[1]}/NONE"


def test_health_answers_while_oracle_is_frozen(frozen_oracle):
    settings = Settings(
        _env_file=None,
        db_dsn=frozen_oracle,
        db_app_user="nobody",
        db_app_password="unused",
        db_owner_user="nobody",
        db_connect_timeout_seconds=0.5,
    )
    started = time.perf_counter()
    response = TestClient(create_app(settings)).get("/api/health")
    assert response.json()["database"]["status"] == "down"
    assert time.perf_counter() - started < 3


def test_abandoned_logins_are_limited(frozen_oracle, monkeypatch):
    release, calls = Event(), []

    def never_answers(**_parameters):
        calls.append(1)
        release.wait(5)
        raise oracledb.OperationalError("released")

    monkeypatch.setattr(oracledb, "connect", never_answers)
    connector = OracleConnector(timeout_seconds=0.05, max_attempts=2)
    for _ in range(5):
        with pytest.raises(oracledb.OperationalError, match="did not complete the login"):
            connector()
    release.set()
    assert len(calls) == 2


def test_a_login_that_finishes_too_late_is_closed(monkeypatch):
    release, closed = Event(), Event()

    class LateConnection:
        close = staticmethod(closed.set)

    def slow_connect(**_parameters):
        release.wait(5)
        return LateConnection()

    monkeypatch.setattr(oracledb, "connect", slow_connect)
    connector = OracleConnector(timeout_seconds=0.05, max_attempts=1)
    with pytest.raises(oracledb.OperationalError):
        connector()
    release.set()
    assert closed.wait(2)


def test_login_errors_are_passed_on(monkeypatch):
    def refuse(**_parameters):
        raise oracledb.DatabaseError("ORA-01017")

    monkeypatch.setattr(oracledb, "connect", refuse)
    with pytest.raises(oracledb.DatabaseError, match="ORA-01017"):
        OracleConnector(timeout_seconds=1, max_attempts=1)()
