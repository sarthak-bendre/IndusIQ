"""The app user must not be able to change the schema; the owner must be able to."""

import uuid

import oracledb
import pytest
from dotenv import load_dotenv

from scripts.check_oracle import BACKEND, connect, describe

pytestmark = pytest.mark.integration

ORA_INSUFFICIENT_PRIVILEGES = 1031
ORA_TABLE_NOT_FOUND = 942


@pytest.fixture(scope="module", autouse=True)
def settings():
    load_dotenv(BACKEND / ".env")


@pytest.fixture
def table_name():
    return f"PHASE0_{uuid.uuid4().hex[:12]}".upper()


def test_both_users_reach_the_application_database():
    for prefix, user in (("DB_OWNER", "INDUSIQ_OWNER"), ("DB_APP", "INDUSIQ_APP")):
        with connect(prefix) as connection:
            info = describe(connection)
        assert info["user"] == user
        assert info["database"] == "FREEPDB1"


def test_tables_are_not_stored_in_the_system_tablespace():
    with connect("DB_OWNER") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT default_tablespace FROM user_users")
        assert cursor.fetchone()[0] == "INDUSIQ_DATA"


def test_app_user_can_only_log_in():
    with connect("DB_APP") as connection:
        assert describe(connection)["privileges"] == ["CREATE SESSION"]


def test_app_user_cannot_create_a_table(table_name):
    with connect("DB_APP") as connection, connection.cursor() as cursor:
        with pytest.raises(oracledb.DatabaseError) as error:
            cursor.execute(f"CREATE TABLE {table_name} (id NUMBER)")
    assert error.value.args[0].code == ORA_INSUFFICIENT_PRIVILEGES


def test_owner_can_store_rows_the_app_user_cannot_see(table_name):
    with connect("DB_OWNER") as owner, owner.cursor() as cursor:
        cursor.execute(f"CREATE TABLE {table_name} (id NUMBER)")
        try:
            cursor.execute(f"INSERT INTO {table_name} VALUES (1)")
            owner.commit()
            with connect("DB_APP") as app, app.cursor() as app_cursor:
                with pytest.raises(oracledb.DatabaseError) as error:
                    app_cursor.execute(f"SELECT id FROM INDUSIQ_OWNER.{table_name}")
            assert error.value.args[0].code == ORA_TABLE_NOT_FOUND
        finally:
            cursor.execute(f"DROP TABLE {table_name} PURGE")
