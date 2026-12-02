"""Central application configuration.

All settings come from environment variables (or the repo-root `.env` file).
Secrets use `SecretStr` so they never show up in `repr()`, logs, or API output.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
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
    # Small model that is installed and fits a 7.6 GB / CPU-only laptop.
    ollama_model: str = "llama3.2:latest"
    vllm_base_url: str = ""
    vllm_model: str = ""
    vllm_api_key: SecretStr = SecretStr("")
    llm_allowed_models: list[str] = ["llama3.2:latest", "qwen3:latest", "llama3.1:latest"]
    llm_timeout_seconds: float = Field(120, ge=5, le=600)
    llm_max_output_tokens: int = Field(1024, ge=16, le=8192)
    llm_max_input_chars: int = Field(20000, ge=500, le=200000)
    llm_max_validation_retries: int = Field(1, ge=0, le=3)
    llm_temperature: float = Field(0.0, ge=0, le=2)
    llm_max_concurrency: int = Field(1, ge=1, le=16)
    tool_max_calls_per_run: int = Field(10, ge=1, le=100)

    # Observability (Langfuse Cloud EU by default; US: https://us.cloud.langfuse.com)
    langfuse_base_url: str = Field(
        "https://cloud.langfuse.com",
        validation_alias=AliasChoices("LANGFUSE_BASE_URL", "LANGFUSE_HOST", "langfuse_base_url"),
    )
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    # OpenTelemetry (Phase 8): spans always exist (trace ids in logs and responses) but are
    # sent only when enabled, over OTLP/HTTP to the local collector (port 4318).
    otel_export_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://127.0.0.1:4318"
    # Bearer token Prometheus sends to GET /metrics. Required in production (else 404).
    metrics_token: SecretStr = SecretStr("")
    # Where trace links point (the Jaeger UI from the `observability` compose profile).
    jaeger_ui_url: str = "http://127.0.0.1:16686"
    # Observer (FR-10): seconds between evaluations; 0 turns the background loop off.
    observer_interval_seconds: int = Field(60, ge=0, le=3600)
    # Optional Telegram alerts. Both empty = dry run (incidents are only logged).
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_chat_id: str = ""

    # Auth
    session_ttl_hours: int = Field(8, ge=1, le=168)
    login_max_attempts: int = Field(5, ge=1)  # per account, per window
    login_max_attempts_per_ip: int = Field(20, ge=1)  # per client address, per window
    login_window_seconds: int = Field(900, ge=60)
    rate_limit_backend: Literal["redis", "memory"] = "redis"

    # Product research (Phase 3)
    searxng_base_url: str = "http://127.0.0.1:8080"
    youtube_api_key: SecretStr = SecretStr("")

    # Research cache in Redis (Phase 10): research source answers only, never business data.
    cache_enabled: bool = True
    cache_ttl_trends_seconds: int = Field(1800, ge=60, le=86400)
    cache_ttl_search_seconds: int = Field(21600, ge=60, le=604800)
    cache_ttl_youtube_seconds: int = Field(21600, ge=60, le=604800)

    # Retention (Phase 10): days before `python -m app.cli prune --apply` removes old data
    # that is not a business record (see app/services/retention.py).
    retention_sessions_days: int = Field(7, ge=1, le=3650)
    retention_incidents_days: int = Field(90, ge=7, le=3650)
    retention_eval_reports_days: int = Field(90, ge=7, le=3650)
    retention_checkpoints_days: int = Field(30, ge=7, le=3650)

    # Store: DropShop, our own shop (Phase 7b). An empty key means "not connected".
    dropshop_api_url: str = "http://127.0.0.1:8020"
    dropshop_web_url: str = "http://127.0.0.1:3100"  # only for links in the dashboard
    dropshop_api_key: SecretStr = SecretStr("")
    research_http_timeout_seconds: float = Field(10, ge=1, le=60)
    research_run_timeout_minutes: int = Field(30, ge=5, le=240)
    # Background research may wait longer for the model than an interactive request:
    # measured ~122-152 s for 5-10 trend topics with llama3.2 on a CPU-only laptop.
    research_llm_timeout_seconds: float = Field(300, ge=30, le=1800)
    research_default_geo: str = Field("IN", pattern=r"^[A-Z]{2}$")

    # Verify HTTPS against the OS trust store (needed behind antivirus HTTPS scanning).
    tls_use_system_trust_store: bool = True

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

    @model_validator(mode="after")
    def _reject_unsafe_production_settings(self) -> "Settings":
        """Production refuses settings that would expose data or secrets (Phase 11b).
        Development keeps its local defaults."""
        if self.app_env != "production":
            return self
        if len(self.metrics_token.get_secret_value()) < 24:
            raise ValueError("METRICS_TOKEN must be set (24+ characters) in production")
        for name in (
            "dropshop_api_url",
            "ollama_base_url",
            "searxng_base_url",
            "langfuse_base_url",
            "vllm_base_url",  # carries VLLM_API_KEY
            "otel_exporter_otlp_endpoint",
        ):
            url = getattr(self, name)
            if not url:
                continue
            parts = urlsplit(url)
            if parts.username or parts.password:
                raise ValueError(f"{name.upper()} must not contain credentials")
            local = parts.hostname in ("127.0.0.1", "localhost", "::1")
            if parts.scheme != "https" and not local:
                raise ValueError(f"{name.upper()} must use https when it is on another machine")
        return self

    @model_validator(mode="after")
    def _check_otlp_endpoint(self) -> "Settings":
        parts = urlsplit(self.otel_exporter_otlp_endpoint)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("OTEL_EXPORTER_OTLP_ENDPOINT must be an http(s) URL")
        if parts.username or parts.password:
            raise ValueError("OTEL_EXPORTER_OTLP_ENDPOINT must not contain credentials")
        return self

    @model_validator(mode="after")
    def _check_llm_configuration(self) -> "Settings":
        if self.llm_provider == "vllm" and not self.vllm_base_url:
            raise ValueError("VLLM_BASE_URL is required when LLM_PROVIDER=vllm")
        model = self.active_model
        if self.llm_provider in ("ollama", "vllm") and model not in self.llm_allowed_models:
            raise ValueError(f"Model '{model}' is not in LLM_ALLOWED_MODELS")
        return self

    @property
    def active_model(self) -> str:
        """The model name the configured provider will be asked for."""
        if self.llm_provider == "ollama":
            return self.ollama_model
        if self.llm_provider == "vllm":
            return self.vllm_model
        return ""

    @property
    def langfuse_enabled(self) -> bool:
        """Tracing is on only when both Langfuse keys are configured."""
        return bool(self.langfuse_public_key and self.langfuse_secret_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once."""
    return Settings()
