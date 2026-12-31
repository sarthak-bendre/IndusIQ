"""Replace every record of IndusIQ with those of a backup.

python backend/scripts/restore.py daily-2026-12-31.zip

What is there now is saved first, as before-restore-....zip. Nobody can work while it runs, and afterwards
everyone signs in again.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import oracledb
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import BACKEND, MigrationSettings
from app.core.dates import COMPANY_TIME
from app.core.errors import first_line
from scripts.backup import backup_folder, connect_as_owner, new_file, save_now
from scripts.backup_file import BackupError, Contents, differences, load, read_contents
from scripts.setup_database import connect_as_administrator, safe_identifier

SESSION_IS_GONE = (30, 31)  # ORA-00030, ORA-00031


def find_file(name: str, folder: Path) -> Path:
    """A path, or only the name of a file in the backup folder."""
    path = Path(name)
    return path if path.exists() else folder / path.name


def migration_config(settings: MigrationSettings) -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.attributes["settings"] = settings
    return config


def restore(settings: MigrationSettings, path: Path, folder: Path) -> Path | None:
    """Return the file with what was there before, or None if there was nothing."""
    contents = read_contents(path)
    config = migration_config(settings)
    _require_known(config, contents)

    before = None
    with connect_as_administrator() as administrator:
        close_to_everyone(administrator, settings)
        try:
            if has_records(settings):
                before = new_file(folder, "before-restore")
                save_now(settings, before)
        except BaseException:
            open_again(administrator, settings)
            raise
        # From here on IndusIQ stays closed if something goes wrong, so nobody works with half of the records.
        _replace_everything(settings, config, path, contents)
        open_again(administrator, settings)
    return before


def _require_known(config: Config, contents: Contents) -> None:
    try:
        ScriptDirectory.from_config(config).get_revision(contents.revision)
    except CommandError as error:
        message = "This backup was made by a newer version of IndusIQ. Update IndusIQ first."
        raise BackupError(message) from error


def _replace_everything(settings: MigrationSettings, config: Config, path: Path, contents: Contents) -> None:
    with connect_as_owner(settings) as connection:
        remove_tables(connection)
        # The tables as they were at the backup. The later migrations then change them with the rows.
        command.upgrade(config, contents.revision)
        load(connection, path, contents)
        if different := differences(connection, contents):
            raise BackupError(f"These tables are not the same as in the backup: {', '.join(different)}")
    command.upgrade(config, "head")


def has_records(settings: MigrationSettings) -> bool:
    with connect_as_owner(settings) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM user_tables WHERE table_name = 'ALEMBIC_VERSION'")
        if not cursor.fetchone()[0]:
            return False
        cursor.execute("SELECT COUNT(*) FROM alembic_version")
        return cursor.fetchone()[0] > 0


def remove_tables(connection: oracledb.Connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT view_name FROM user_views")
        for (name,) in cursor.fetchall():
            cursor.execute(f"DROP VIEW {name}")
        cursor.execute("SELECT table_name FROM user_tables")
        for (name,) in cursor.fetchall():
            cursor.execute(f"DROP TABLE {name} CASCADE CONSTRAINTS PURGE")


def close_to_everyone(administrator: oracledb.Connection, settings: MigrationSettings) -> None:
    """Lock the account of the API, and end what is open. The API then says that the database is down."""
    app, owner = safe_identifier(settings.db_app_user), safe_identifier(settings.db_owner_user)
    with administrator.cursor() as cursor:
        cursor.execute(f"ALTER USER {app} ACCOUNT LOCK")
        for _attempt in range(20):
            cursor.execute(
                "SELECT sid, serial# FROM v$session WHERE username IN (:app, :owner)", app=app, owner=owner
            )
            if not (sessions := cursor.fetchall()):
                return
            for sid, serial in sessions:
                try:
                    cursor.execute(f"ALTER SYSTEM KILL SESSION '{sid},{serial}' IMMEDIATE")
                except oracledb.DatabaseError as error:
                    if error.args[0].code not in SESSION_IS_GONE:
                        raise
            time.sleep(0.5)
    raise BackupError("Someone is still connected to the database. Nothing was changed.")


def open_again(administrator: oracledb.Connection, settings: MigrationSettings) -> None:
    with administrator.cursor() as cursor:
        cursor.execute(f"ALTER USER {safe_identifier(settings.db_app_user)} ACCOUNT UNLOCK")


def main() -> int:
    parser = argparse.ArgumentParser(description="Replace every record of IndusIQ with those of a backup.")
    parser.add_argument("file", help="its name in the backup folder, or its path")
    parser.add_argument("--yes", action="store_true", help="do not ask")
    parser.add_argument("--check", action="store_true", help="only make sure that the file is complete")
    options = parser.parse_args()
    folder = backup_folder()
    path = find_file(options.file, folder)

    try:
        contents = read_contents(path)
        saved = datetime.fromisoformat(contents.created_at).astimezone(COMPANY_TIME)
        size = f"{contents.rows} rows of {len(contents.tables)} tables"
        print(f"{path.name}: {size}, saved {saved:%d %b %Y, %H:%M}")
        if options.check:
            print("OK: the file is complete.")
            return 0
        if not options.yes and input("This replaces every record. Type yes to go on: ").strip() != "yes":
            print("Nothing was changed.")
            return 1
        before = restore(MigrationSettings(), path, folder)
    except KeyError as error:
        print(f"Missing setting {error}. Run: python backend/scripts/create_env.py", file=sys.stderr)
        return 1
    except (oracledb.Error, OSError, BackupError, CommandError) as error:
        print(f"Not restored: {first_line(error)}", file=sys.stderr)
        return 1
    print("OK: every table has exactly the rows of the backup. Everyone has to sign in again.")
    if before:
        print(f"What was there before is in {before.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
