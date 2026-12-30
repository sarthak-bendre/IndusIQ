import pytest

from app.core.config import Settings


@pytest.fixture
def make_settings():
    """Build settings without reading backend/.env. Nothing listens on port 1."""

    def make(**changes):
        values = {
            "db_dsn": "127.0.0.1:1/NONE",
            "db_app_user": "nobody",
            "db_app_password": "unused",
            "db_owner_user": "nobody",
            "jwt_secret": "x" * 32,
        }
        return Settings(_env_file=None, **{**values, **changes})

    return make
