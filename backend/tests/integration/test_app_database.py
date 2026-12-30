import oracledb
import pytest
from alembic import command
from sqlalchemy import text

from app.core.config import MigrationSettings
from scripts.setup_database import TEST_APP, TEST_OWNER

pytestmark = pytest.mark.integration


def owner_tables():
    settings = MigrationSettings()
    with oracledb.connect(
        user=TEST_OWNER, password=settings.db_owner_password.get_secret_value(), dsn=settings.db_dsn
    ) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT table_name FROM user_tables")
        return {name for (name,) in cursor}


def test_health_is_up(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["database"]["status"] == "up"
    assert body["database"]["response_ms"] > 0


def test_api_logs_in_as_the_app_user_but_reads_the_owners_tables(client):
    with client.app.state.session_factory() as session:
        user, schema = session.execute(
            text("SELECT USER, SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual")
        ).one()
    assert (user, schema) == (TEST_APP, TEST_OWNER)


def test_pool_recovers_after_oracle_drops_an_idle_connection(client):
    with client.app.state.session_factory() as session:
        idle_connection = session.connection().connection.driver_connection
    # The pool has it back and still believes it works, as after an Oracle restart.
    idle_connection.close()
    assert client.get("/api/health").json()["status"] == "ok"


def test_only_connections_in_use_have_the_long_time_limit(client, app_settings):
    with client.app.state.session_factory() as session:
        connection = session.connection().connection.driver_connection
        assert connection.call_timeout == app_settings.db_call_timeout_ms
    assert connection.call_timeout == app_settings.db_idle_timeout_ms


def test_migrations_run_down_and_up_again(alembic_config, migrated_schema):
    command.downgrade(alembic_config, "base")
    assert owner_tables() <= {"ALEMBIC_VERSION"}
    command.upgrade(alembic_config, "head")


def test_models_match_the_migrations(alembic_config, migrated_schema):
    command.check(alembic_config)
