"""The backup file: a ZIP with one CSV file for each table, and backup.json that says what is in it.

It holds the rows only. The tables themselves come from the migrations, so a backup can be restored on any
Oracle, also by a later version of IndusIQ. (The small Oracle image cannot run Oracle's own export.)
"""

import csv
import hashlib
import io
import json
import time
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import oracledb

from app.db.types import utc_now

CONTENTS = "backup.json"
# Restoring brings back no logins, so everyone signs in again. The migrations take care of their own table.
LEFT_OUT = ("ALEMBIC_VERSION", "REFRESH_TOKENS")
ROWS_AT_ONCE = 1000
# Oracle cannot show the same moment of all tables for some seconds after one of them was changed. A new
# installation makes its first backup right after the tables were created.
TABLE_WAS_JUST_CHANGED = 1466  # ORA-01466
SECONDS_TO_WAIT = 30

# How each kind of column gets back into Oracle. JSON is written as text.
BIND_TYPES = {
    "NUMBER": oracledb.DB_TYPE_NUMBER,
    "VARCHAR2": oracledb.DB_TYPE_VARCHAR,
    "DATE": oracledb.DB_TYPE_DATE,
    "TIMESTAMP(6)": oracledb.DB_TYPE_TIMESTAMP,
    "BOOLEAN": oracledb.DB_TYPE_BOOLEAN,
    "JSON": oracledb.DB_TYPE_CLOB,
}


class BackupError(Exception):
    """The message is for the person at the terminal."""


@dataclass(frozen=True)
class SavedTable:
    rows: int
    checksum: str


@dataclass(frozen=True)
class Contents:
    created_at: str
    revision: str  # Of the migrations. It says which columns the tables had.
    tables: dict[str, SavedTable]

    @property
    def rows(self) -> int:
        return sum(table.rows for table in self.tables.values())


def connect(user: str, password: str, dsn: str) -> oracledb.Connection:
    connection = oracledb.connect(user=user, password=password, dsn=dsn, tcp_connect_timeout=10)
    connection.outputtypehandler = _exact_values
    return connection


def _exact_values(cursor, column):
    """Numbers as decimals, because a float would round them, and long texts in one piece."""
    if column.type_code is oracledb.DB_TYPE_NUMBER:
        return cursor.var(Decimal, arraysize=cursor.arraysize)
    if column.type_code is oracledb.DB_TYPE_CLOB:
        return cursor.var(oracledb.DB_TYPE_LONG, arraysize=cursor.arraysize)
    return None


def table_names(cursor) -> list[str]:
    cursor.execute("SELECT table_name FROM user_tables ORDER BY table_name")
    return [name for (name,) in cursor.fetchall() if name not in LEFT_OUT]


def columns_of(cursor, table: str) -> dict[str, str]:
    """The name and the kind of each column, without those that Oracle calculates by itself."""
    cursor.execute(
        """
        SELECT column_name, data_type FROM user_tab_cols
        WHERE table_name = :name AND virtual_column = 'NO' AND hidden_column = 'NO' ORDER BY column_id
        """,
        name=table,
    )
    return dict(cursor.fetchall())


def save(connection: oracledb.Connection, path: Path) -> Contents:
    """Write every row to a new file. People can go on working: the file shows one single moment."""
    # Under its final name, a file is always complete.
    unfinished = path.with_suffix(".part")
    try:
        contents = _write_when_possible(connection, unfinished)
        unfinished.replace(path)
    finally:
        unfinished.unlink(missing_ok=True)
        connection.rollback()  # Ends the read-only transaction.
    return contents


def _write_when_possible(connection: oracledb.Connection, path: Path) -> Contents:
    give_up = time.monotonic() + SECONDS_TO_WAIT
    while True:
        try:
            return _write(connection, path)
        except oracledb.DatabaseError as error:
            if error.args[0].code != TABLE_WAS_JUST_CHANGED or time.monotonic() > give_up:
                raise
        connection.rollback()
        time.sleep(1)


def _write(connection: oracledb.Connection, path: Path) -> Contents:
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SELECT version_num FROM alembic_version")
        revision = cursor.fetchone()[0]
        tables = {}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for table in table_names(cursor):
                with archive.open(_file_name(table), "w") as file:
                    tables[table] = copy_out(cursor, table, file)
            contents = Contents(utc_now().isoformat(timespec="seconds"), revision, tables)
            listed = {table: vars(saved) for table, saved in tables.items()}
            archive.writestr(CONTENTS, json.dumps(vars(contents) | {"tables": listed}, indent=2))
    return contents


def copy_out(cursor, table: str, file=None) -> SavedTable:
    """Write the rows as CSV, in the order of the primary key. Without a file it only calculates."""
    columns = columns_of(cursor, table)
    chosen = ", ".join(
        f"JSON_SERIALIZE({name} RETURNING CLOB ORDERED)" if kind == "JSON" else name
        for name, kind in columns.items()
    )
    cursor.execute(
        """
        SELECT c.column_name FROM user_constraints k JOIN user_cons_columns c USING (constraint_name)
        WHERE k.table_name = :name AND k.constraint_type = 'P' ORDER BY c.position
        """,
        name=table,
    )
    key = ", ".join(name for (name,) in cursor.fetchall())

    count, checksum = 0, hashlib.sha256()

    def write(rows) -> None:
        text = io.StringIO(newline="")
        csv.writer(text).writerows(rows)
        data = text.getvalue().encode()
        checksum.update(data)
        if file:
            file.write(data)

    write([columns])
    cursor.arraysize = ROWS_AT_ONCE
    cursor.execute(f"SELECT {chosen} FROM {table} ORDER BY {key}")
    while rows := cursor.fetchmany():
        write([_as_text(value) for value in row] for row in rows)
        count += len(rows)
    return SavedTable(count, checksum.hexdigest())


def read_contents(path: Path) -> Contents:
    """Read the whole file once, and make sure that it is complete and unchanged."""
    try:
        with zipfile.ZipFile(path) as archive:
            data = json.loads(archive.read(CONTENTS))
            tables = {name: SavedTable(**saved) for name, saved in data["tables"].items()}
            for name, saved in tables.items():
                with archive.open(_file_name(name)) as file:
                    if hashlib.file_digest(file, "sha256").hexdigest() != saved.checksum:
                        raise BackupError(f"{path.name} is damaged: {_file_name(name)} was changed.")
            return Contents(data["created_at"], data["revision"], tables)
    except FileNotFoundError as error:
        raise BackupError(f"There is no file {path}") from error
    except (OSError, zipfile.BadZipFile, KeyError, TypeError, ValueError) as error:
        raise BackupError(f"{path.name} is damaged, or not a backup of IndusIQ: {error}") from error


def load(connection: oracledb.Connection, path: Path, contents: Contents) -> None:
    """Put the rows into tables that have the columns of the backup. Whatever is in them goes."""
    with connection.cursor() as cursor:
        if (found := set(table_names(cursor))) != set(contents.tables):
            raise BackupError(f"These tables do not match: {', '.join(found ^ set(contents.tables))}")
        cursor.execute("SELECT table_name, constraint_name FROM user_constraints WHERE constraint_type = 'R'")
        references = cursor.fetchall()
        cursor.execute("SELECT table_name, column_name FROM user_tab_identity_cols")
        numbered = [(table, column) for table, column in cursor.fetchall() if table in contents.tables]

        # The rows bring their own numbers, and a table may come before the one that it refers to.
        for table, name in references:
            cursor.execute(f"ALTER TABLE {table} DISABLE CONSTRAINT {name}")
        for table, column in numbered:
            cursor.execute(f"ALTER TABLE {table} MODIFY ({column} GENERATED BY DEFAULT AS IDENTITY)")
        with zipfile.ZipFile(path) as archive:
            for table in contents.tables:
                cursor.execute(f"DELETE FROM {table}")
                with archive.open(_file_name(table)) as file:
                    _copy_in(cursor, table, file)
        connection.commit()
        for table, column in numbered:
            # The next new row gets the number after the highest one.
            always = "GENERATED ALWAYS AS IDENTITY (START WITH LIMIT VALUE)"
            cursor.execute(f"ALTER TABLE {table} MODIFY ({column} {always})")
        for table, name in references:
            # Oracle checks every row now, and refuses if one refers to nothing.
            cursor.execute(f"ALTER TABLE {table} ENABLE CONSTRAINT {name}")


def differences(connection: oracledb.Connection, contents: Contents) -> list[str]:
    """The tables whose rows are not exactly those of the backup."""
    with connection.cursor() as cursor:
        return [table for table, saved in contents.tables.items() if copy_out(cursor, table) != saved]


def _copy_in(cursor, table: str, file) -> None:
    rows = csv.reader(io.TextIOWrapper(file, encoding="utf-8", newline=""))
    names = next(rows)
    all_kinds = columns_of(cursor, table)
    kinds = [all_kinds[name] for name in names]
    places = ", ".join(
        f"JSON(:{place})" if kind == "JSON" else f":{place}" for place, kind in enumerate(kinds, start=1)
    )
    statement = f"INSERT INTO {table} ({', '.join(names)}) VALUES ({places})"
    values = ([_from_text(text, kind) for text, kind in zip(row, kinds, strict=True)] for row in rows)
    for batch in _batches(values):
        cursor.setinputsizes(*(BIND_TYPES[kind] for kind in kinds))
        cursor.executemany(statement, batch)


def _batches(rows: Iterator[list]) -> Iterator[list[list]]:
    batch = []
    for row in rows:
        batch.append(row)
        if len(batch) == ROWS_AT_ONCE:
            yield batch
            batch = []
    if batch:
        yield batch


def _file_name(table: str) -> str:
    return f"{table.lower()}.csv"


def _as_text(value: Any) -> str:
    """Oracle does not know an empty text, so an empty field always means that there is no value."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    return value.isoformat() if isinstance(value, datetime) else value


def _from_text(text: str, kind: str) -> Any:
    if text == "":
        return None
    if kind == "NUMBER":
        return Decimal(text)
    if kind == "BOOLEAN":
        return text == "true"
    return datetime.fromisoformat(text) if kind in ("DATE", "TIMESTAMP(6)") else text


# A JSON document may be longer than the usual limit of a field.
csv.field_size_limit(100_000_000)
