import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults_load_without_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    s = Settings(_env_file=None)
    assert s.app_env == "development"
    assert s.llm_provider == "ollama"


def test_write_safety_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.dry_run is True
    assert s.external_writes_enabled is False


def test_env_var_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DRY_RUN", "false")
    s = Settings(_env_file=None)
    assert s.app_env == "test"
    assert s.dry_run is False


def test_invalid_app_env_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="staging")


def test_secrets_hidden_in_repr() -> None:
    s = Settings(_env_file=None, langfuse_secret_key="sk-real-secret")  # noqa: S106 - fake value
    assert "sk-real-secret" not in repr(s)
    assert "change-me" not in repr(s)


def test_production_rejects_placeholder_db_password() -> None:
    with pytest.raises(ValidationError, match="placeholder password"):
        Settings(_env_file=None, app_env="production")


def test_validation_error_hides_secret_inputs() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            app_env="production",
            langfuse_secret_key="sk-SUPERSECRET",  # noqa: S106 - fake value
        )
    assert "sk-SUPERSECRET" not in str(exc_info.value)
    assert "change-me" not in str(exc_info.value)


def test_default_model_is_installed_small_model() -> None:
    s = Settings(_env_file=None)
    assert s.active_model == "llama3.2:latest"


def test_model_must_be_allowlisted() -> None:
    with pytest.raises(ValidationError, match="not in LLM_ALLOWED_MODELS"):
        Settings(_env_file=None, ollama_model="some-huge-model:70b")


def test_vllm_requires_base_url() -> None:
    with pytest.raises(ValidationError, match="VLLM_BASE_URL is required"):
        Settings(_env_file=None, llm_provider="vllm", vllm_model="llama3.2:latest")


def test_langfuse_enabled_needs_both_keys() -> None:
    assert Settings(_env_file=None).langfuse_enabled is False
    assert Settings(_env_file=None, langfuse_public_key="pk-lf-x").langfuse_enabled is False
    both = Settings(_env_file=None, langfuse_public_key="pk-lf-x", langfuse_secret_key="sk-lf-y")
    assert both.langfuse_enabled is True


def test_langfuse_defaults_to_eu_cloud() -> None:
    assert Settings(_env_file=None).langfuse_base_url == "https://cloud.langfuse.com"


def test_legacy_langfuse_host_env_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGFUSE_HOST", "https://us.cloud.langfuse.com")
    assert Settings(_env_file=None).langfuse_base_url == "https://us.cloud.langfuse.com"


def test_allowed_models_from_json_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ALLOWED_MODELS", '["llama3.2:latest","phi4:latest"]')
    assert Settings(_env_file=None).llm_allowed_models == ["llama3.2:latest", "phi4:latest"]


def test_tests_run_with_langfuse_disabled() -> None:
    # conftest blanks the keys so the real .env can never make tests export traces.
    assert Settings().langfuse_enabled is False


def test_research_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.research_default_geo == "IN"
    assert s.research_http_timeout_seconds == 10
    assert s.research_run_timeout_minutes == 30
    assert s.youtube_api_key.get_secret_value() == ""
    assert s.searxng_base_url == "http://127.0.0.1:8080"


def test_invalid_geo_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, research_default_geo="india")


# --- Phase 11b: production refuses unsafe settings ---------------------------------------

PROD_DB = "postgresql+psycopg://dropgenius:a-real-strong-password@db.internal:5432/dropgenius"


def prod(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "database_url": PROD_DB,
        "metrics_token": "m" * 32,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_a_safe_production_configuration_starts() -> None:
    assert prod().app_env == "production"


def test_production_needs_a_metrics_token() -> None:
    with pytest.raises(ValidationError, match="METRICS_TOKEN"):
        prod(metrics_token="")
    with pytest.raises(ValidationError, match="METRICS_TOKEN"):
        prod(metrics_token="short")


SERVICE_URLS = [
    "dropshop_api_url",
    "ollama_base_url",
    "searxng_base_url",
    "langfuse_base_url",
    "vllm_base_url",  # carries VLLM_API_KEY
    "otel_exporter_otlp_endpoint",
]


@pytest.mark.parametrize("field", SERVICE_URLS)
def test_production_refuses_plain_http_to_another_machine(field: str) -> None:
    with pytest.raises(ValidationError, match="https"):
        prod(**{field: "http://shop.example.com"})
    with pytest.raises(ValidationError, match="https"):
        prod(**{field: "http://localhost.example.com"})  # only the exact local names count
    assert prod(**{field: "https://shop.example.com"})  # https is fine
    for local in ("http://127.0.0.1:8020", "http://localhost:8020", "http://[::1]:8020"):
        assert prod(**{field: local})  # the same machine is fine


@pytest.mark.parametrize("field", SERVICE_URLS)
def test_production_refuses_credentials_in_service_urls(field: str) -> None:
    with pytest.raises(ValidationError, match="credentials"):
        prod(**{field: "https://user:pass@shop.example.com"})
    with pytest.raises(ValidationError, match="credentials"):
        prod(**{field: "http://user:pass@127.0.0.1:8020"})  # even on this machine


def test_development_keeps_local_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.app_env == "development" and s.dropshop_api_url.startswith("http://127.0.0.1")
