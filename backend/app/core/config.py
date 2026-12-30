"""Settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[2]

_ENV = SettingsConfigDict(env_file=BACKEND / ".env", extra="ignore", hide_input_in_errors=True)


class Settings(BaseSettings):
    """What the API needs. The schema owner's password is left out on purpose."""

    model_config = _ENV

    db_dsn: str
    db_app_user: str
    db_app_password: SecretStr
    db_owner_user: str
    db_pool_size: int = 10
    db_connect_timeout_seconds: float = 4
    # oracledb may wait twice this long: once for the answer, once to cancel the call.
    db_idle_timeout_ms: int = 2_000
    db_call_timeout_ms: int = 10_000


class MigrationSettings(BaseSettings):
    """What Alembic needs. It logs in as the schema owner."""

    model_config = _ENV

    db_dsn: str
    db_owner_user: str
    db_owner_password: SecretStr
