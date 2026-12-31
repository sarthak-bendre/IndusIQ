"""The schema that tests may empty. Your own data is in another one, which nothing here touches."""

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND, MigrationSettings, Settings
from scripts.setup_database import TEST_APP, TEST_OWNER


def app_settings() -> Settings:
    return Settings(db_owner_user=TEST_OWNER, db_app_user=TEST_APP)


def owner_settings() -> MigrationSettings:
    return MigrationSettings(db_owner_user=TEST_OWNER, db_app_user=TEST_APP)


def rebuild() -> None:
    """Remove every table and create them again, empty."""
    config = Config(BACKEND / "alembic.ini")
    config.attributes["settings"] = owner_settings()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
