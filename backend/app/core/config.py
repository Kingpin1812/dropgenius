"""Central application configuration.

All settings come from environment variables (or the repo-root `.env` file).
Secrets use `SecretStr` so they never show up in `repr()`, logs, or API output.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the repository root.
REPO_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

PLACEHOLDER_DB_PASSWORD = "change-me"  # noqa: S105 - the known-insecure placeholder we reject


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Validation errors must never echo raw input: it contains secrets.
        hide_input_in_errors=True,
    )

    # App
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    app_base_url: str = "http://127.0.0.1:8000"

    # Data
    database_url: SecretStr = SecretStr(
        f"postgresql+psycopg://dropgenius:{PLACEHOLDER_DB_PASSWORD}@127.0.0.1:5432/dropgenius"
    )
    redis_url: str = "redis://127.0.0.1:6379/0"

    # LLM
    llm_provider: Literal["ollama", "vllm", "gemini"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"

    # Observability
    langfuse_host: str = "http://127.0.0.1:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    # Auth
    session_ttl_hours: int = Field(8, ge=1, le=168)
    login_max_attempts: int = Field(5, ge=1)
    login_window_seconds: int = Field(900, ge=60)
    rate_limit_backend: Literal["redis", "memory"] = "redis"

    # Safety switches
    dry_run: bool = True
    agents_enabled: bool = True  # kill switch for agent execution
    external_writes_enabled: bool = False

    @model_validator(mode="after")
    def _reject_placeholder_secrets_in_production(self) -> "Settings":
        if (
            self.app_env == "production"
            and PLACEHOLDER_DB_PASSWORD in self.database_url.get_secret_value()
        ):
            raise ValueError("DATABASE_URL still uses the placeholder password")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once."""
    return Settings()
