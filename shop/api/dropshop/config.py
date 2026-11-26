"""DropShop settings. The database password comes from the repo-root `.env` that the
Postgres container already uses (POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_PORT), so the
owner adds no new secret. Shop-specific keys use the DROPSHOP_ prefix."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DROPSHOP_",
        env_file=REPO_ENV,
        extra="ignore",
        populate_by_name=True,
    )

    env: Literal["development", "test"] = "development"
    postgres_user: str = Field(
        "dropgenius", validation_alias=AliasChoices("POSTGRES_USER", "postgres_user")
    )
    postgres_password: SecretStr = Field(
        validation_alias=AliasChoices("POSTGRES_PASSWORD", "postgres_password")
    )
    postgres_port: int = Field(
        5432, validation_alias=AliasChoices("POSTGRES_PORT", "postgres_port")
    )
    db_name: str = Field("dropshop", pattern=r"^[a-z][a-z0-9_]{0,62}$")
    currency: str = Field("INR", pattern=r"^[A-Z]{3}$")
    admin_session_hours: int = Field(12, ge=1, le=168)

    @property
    def database_url(self) -> str:
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password.get_secret_value(), safe="")
        return (
            f"postgresql+psycopg://{user}:{password}@127.0.0.1:{self.postgres_port}/{self.db_name}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # the password comes from the repo-root .env
