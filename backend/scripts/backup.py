"""Save every record of IndusIQ in one file. People can go on working meanwhile.

python backend/scripts/backup.py           saves now
python backend/scripts/backup.py --daily   keeps running, and saves once a day. Docker Compose starts this

The files are in the folder "backups", or in BACKUP_FOLDER from .env. They hold everything, also names, prices
and the hashed passwords, so keep them as safe as the database itself.
"""

import argparse
import logging
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import oracledb
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import BACKEND, MigrationSettings
from app.core.dates import COMPANY_TIME, company_today
from app.core.errors import first_line
from app.db.types import utc_now
from scripts.backup_file import BackupError, Contents, connect, save

ROOT = BACKEND.parent
DAILY = "daily-"
DAYS_TO_KEEP = 14
CHECK_EVERY = timedelta(minutes=5)

logger = logging.getLogger("backup")


def backup_folder() -> Path:
    chosen = os.getenv("BACKUP_FOLDER") or dotenv_values(ROOT / ".env").get("BACKUP_FOLDER")
    folder = ROOT / (chosen or "backups")  # An absolute path stays as it is.
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def new_file(folder: Path, kind: str) -> Path:
    """Such as indusiq-2026-12-31-181530.zip"""
    return folder / f"{kind}-{utc_now().astimezone(COMPANY_TIME):%Y-%m-%d-%H%M%S}.zip"


def connect_as_owner(settings: MigrationSettings) -> oracledb.Connection:
    return connect(settings.db_owner_user, settings.db_owner_password.get_secret_value(), settings.db_dsn)


def save_now(settings: MigrationSettings, path: Path) -> Contents:
    with connect_as_owner(settings) as connection:
        return save(connection, path)


def save_today(settings: MigrationSettings, folder: Path) -> Path | None:
    """Save unless today's file is there, and remove the oldest. Others in the folder are never removed."""
    path = folder / f"{DAILY}{company_today()}.zip"
    if path.exists():
        return None
    save_now(settings, path)
    for old in sorted(folder.glob(f"{DAILY}*.zip"))[:-DAYS_TO_KEEP]:
        old.unlink()
    return path


def run_daily(settings: MigrationSettings, folder: Path) -> None:
    """Looks often, so a PC that was off at night saves as soon as it is on."""
    while True:
        try:
            if path := save_today(settings, folder):
                logger.info("Saved %s, %s KB", path.name, path.stat().st_size // 1024)
        except (oracledb.Error, OSError, BackupError) as error:
            logger.error("There is no backup of today yet: %s", first_line(error))
        time.sleep(CHECK_EVERY.total_seconds())


def main() -> int:
    parser = argparse.ArgumentParser(description="Save every record of IndusIQ in one file.")
    parser.add_argument("--daily", action="store_true", help="keep running, and save once a day")
    parser.add_argument("--is-recent", action="store_true", help="only say whether the daily backup works")
    options = parser.parse_args()
    folder = backup_folder()

    if options.is_recent:
        # Yesterday's file is enough just after midnight.
        days = (company_today(), company_today() - timedelta(days=1))
        return 0 if any((folder / f"{DAILY}{day}.zip").exists() for day in days) else 1
    settings = MigrationSettings()
    if options.daily:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        run_daily(settings, folder)
    try:
        path = new_file(folder, "indusiq")
        contents = save_now(settings, path)
    except (oracledb.Error, OSError, BackupError) as error:
        print(f"Nothing was saved: {first_line(error)}", file=sys.stderr)
        return 1
    print(f"Saved {contents.rows} rows of {len(contents.tables)} tables in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
