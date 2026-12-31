"""Settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import Field, SecretStr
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

    # Signs access tokens. Changing it makes everyone's current access token invalid.
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # This many failed logins in a row, within this time, block that email for a while.
    login_attempt_limit: int = 5
    login_attempt_minutes: int = 15
    # The same for one network address. Higher, because a whole office may share one.
    login_address_limit: int = 50
    # How many processes the API has. Uvicorn reads the same variable. Each counts failed logins by itself.
    web_concurrency: int = Field(1, ge=1)
    # In bytes. The longest form, an issue of 500 materials, needs less than a tenth of this.
    request_size_limit: int = 1_000_000

    # The assistant's language model. Ollama on this PC needs no key and sends nothing anywhere.
    llm_url: str = "http://127.0.0.1:11434/v1"
    llm_model: str = "llama3.2:3b"
    llm_api_key: SecretStr = SecretStr("")
    # The first question after a while takes longer, because the model has to be loaded.
    llm_timeout_seconds: float = 60


class MigrationSettings(BaseSettings):
    """What Alembic needs. It logs in as the schema owner and grants access to the app user."""

    model_config = _ENV

    db_dsn: str
    # It becomes part of a GRANT statement, which cannot take it as a parameter.
    db_app_user: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    db_owner_user: str
    db_owner_password: SecretStr
