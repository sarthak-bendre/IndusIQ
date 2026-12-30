"""Phase 0 gate: connect as both users, print the Oracle version, check privileges."""

import os
import sys
from pathlib import Path

import oracledb
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]


def connect(prefix: str) -> oracledb.Connection:
    """prefix is DB_APP or DB_OWNER."""
    return oracledb.connect(
        user=os.environ[f"{prefix}_USER"],
        password=os.environ[f"{prefix}_PASSWORD"],
        dsn=os.environ["DB_DSN"],
        tcp_connect_timeout=10,
    )


def describe(connection: oracledb.Connection) -> dict:
    with connection.cursor() as cursor:
        cursor.execute("SELECT banner_full FROM v$version")
        banner = cursor.fetchone()[0]
        cursor.execute("SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME') FROM dual")
        user, database = cursor.fetchone()
        cursor.execute("SELECT privilege FROM session_privs ORDER BY privilege")
        privileges = [row[0] for row in cursor]
    return {"banner": banner, "user": user, "database": database, "privileges": privileges}


def main() -> int:
    load_dotenv(BACKEND / ".env")
    try:
        for prefix in ("DB_OWNER", "DB_APP"):
            with connect(prefix) as connection:
                info = describe(connection)
            if prefix == "DB_OWNER":
                print(info["banner"])
            print(f"{info['user']} connected to {info['database']}: {', '.join(info['privileges'])}")
    except KeyError as error:
        print(f"Missing setting {error}. Run: python backend/scripts/create_env.py", file=sys.stderr)
        return 1
    except oracledb.Error as error:
        print(f"Cannot connect to Oracle: {error}", file=sys.stderr)
        return 1

    if info["privileges"] != ["CREATE SESSION"]:
        print("The app user has more than CREATE SESSION. Run setup_database.py again.", file=sys.stderr)
        return 1
    print("Phase 0 gate passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
