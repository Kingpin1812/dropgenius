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
