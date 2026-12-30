"""Point the app and the migrations at the test schema, never at development data."""

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import BACKEND, MigrationSettings, Settings
from app.main import create_app
from scripts.setup_database import TEST_APP, TEST_OWNER


@pytest.fixture(scope="session")
def app_settings():
    return Settings(db_app_user=TEST_APP, db_owner_user=TEST_OWNER)


@pytest.fixture(scope="session")
def alembic_config():
    config = Config(BACKEND / "alembic.ini")
    config.attributes["settings"] = MigrationSettings(db_owner_user=TEST_OWNER)
    return config


@pytest.fixture(scope="session")
def migrated_schema(alembic_config):
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session")
def client(app_settings, migrated_schema):
    with TestClient(create_app(app_settings)) as client:
        yield client
