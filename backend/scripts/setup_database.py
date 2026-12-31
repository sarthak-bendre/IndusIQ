"""Create the IndusIQ tablespace and its database users.

INDUSIQ_OWNER owns the tables and runs migrations.
INDUSIQ_APP runs the API and can only log in until a migration grants it more.
INDUSIQ_TEST_OWNER and INDUSIQ_TEST_APP are the same pair for the automated tests,
which drop and rebuild their tables and must never touch the development data.
A server needs no tests: --without-tests leaves these two out.

Safe to run again: existing users keep their data, and their passwords and
privileges are reset to match backend/.env and the lists below.
"""

import argparse
import os
import re
import sys
from pathlib import Path

import oracledb
from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[2]

OWNER_PRIVILEGES = (
    "CREATE SESSION",
    "CREATE TABLE",
    "CREATE VIEW",
    "CREATE SEQUENCE",
    "CREATE PROCEDURE",
    "CREATE TRIGGER",
)
APP_PRIVILEGES = ("CREATE SESSION",)
TABLESPACE = "INDUSIQ_DATA"
TEST_OWNER = "INDUSIQ_TEST_OWNER"
TEST_APP = "INDUSIQ_TEST_APP"


def safe_identifier(name: str) -> str:
    """Oracle cannot bind a user name, so allow only plain identifiers."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,127}", name):
        raise ValueError(f"Not a valid database user name: {name!r}")
    return name.upper()


def safe_password(password: str) -> str:
    """Oracle cannot bind a password either, so reject anything that could end the quotes."""
    if not password or '"' in password or "\n" in password or "\0" in password:
        raise ValueError("A password is empty or contains a double quote or line break")
    return password


def ensure_tablespace(cursor) -> str:
    """Keep IndusIQ tables out of SYSTEM, which is this image's default tablespace."""
    cursor.execute("SELECT COUNT(*) FROM dba_tablespaces WHERE tablespace_name = :name", name=TABLESPACE)
    if cursor.fetchone()[0]:
        return "already exists"

    cursor.execute("SELECT file_name FROM dba_data_files WHERE tablespace_name = 'SYSTEM' FETCH FIRST ROW ONLY")
    folder = cursor.fetchone()[0].rsplit("/", 1)[0]
    # Oracle Free allows 12 GB of user data, so stop a little below that.
    cursor.execute(
        f"CREATE TABLESPACE {TABLESPACE} DATAFILE '{folder}/indusiq_data01.dbf' "
        "SIZE 100M AUTOEXTEND ON NEXT 50M MAXSIZE 10G"
    )
    return "created"


def ensure_user(cursor, name: str, password: str, privileges: tuple[str, ...], quota: bool) -> str:
    name, password = safe_identifier(name), safe_password(password)
    cursor.execute("SELECT COUNT(*) FROM dba_users WHERE username = :name", name=name)
    exists = cursor.fetchone()[0] > 0

    verb = "ALTER" if exists else "CREATE"
    cursor.execute(
        f'{verb} USER {name} IDENTIFIED BY "{password}" DEFAULT TABLESPACE {TABLESPACE} ACCOUNT UNLOCK'
    )

    cursor.execute("SELECT privilege FROM dba_sys_privs WHERE grantee = :name", name=name)
    for (privilege,) in cursor.fetchall():
        if privilege not in privileges:
            cursor.execute(f"REVOKE {privilege} FROM {name}")
    cursor.execute(f"GRANT {', '.join(privileges)} TO {name}")

    if quota:
        cursor.execute(f"ALTER USER {name} QUOTA UNLIMITED ON {TABLESPACE}")
    return "updated" if exists else "created"


def connect_as_administrator() -> oracledb.Connection:
    """Raises KeyError if a setting is missing."""
    load_dotenv(ROOT / "backend" / ".env")
    # On a development PC it is read separately, so that it never enters the environment.
    password = os.getenv("ORACLE_ADMIN_PASSWORD") or dotenv_values(ROOT / ".env")["ORACLE_ADMIN_PASSWORD"]
    return oracledb.connect(user="SYSTEM", password=password, dsn=os.environ["DB_DSN"], tcp_connect_timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the IndusIQ tablespace and its database users.")
    parser.add_argument("--without-tests", action="store_true", help="leave out the users of the tests")
    with_tests = not parser.parse_args().without_tests

    try:
        with connect_as_administrator() as connection, connection.cursor() as cursor:
            print(f"{TABLESPACE}: {ensure_tablespace(cursor)}")
            owner_password = os.environ["DB_OWNER_PASSWORD"]
            app_password = os.environ["DB_APP_PASSWORD"]
            accounts = [
                (os.environ["DB_OWNER_USER"], owner_password, OWNER_PRIVILEGES, True),
                (os.environ["DB_APP_USER"], app_password, APP_PRIVILEGES, False),
            ]
            if with_tests:
                accounts += [
                    (TEST_OWNER, owner_password, OWNER_PRIVILEGES, True),
                    (TEST_APP, app_password, APP_PRIVILEGES, False),
                ]
            for user, password, privileges, quota in accounts:
                result = ensure_user(cursor, user, password, privileges, quota)
                print(f"{user}: {result} ({', '.join(privileges)})")
    except KeyError as error:
        print(f"Missing setting {error}. Run: python backend/scripts/create_env.py", file=sys.stderr)
        return 1
    except oracledb.Error as error:
        print(f"Database setup failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
