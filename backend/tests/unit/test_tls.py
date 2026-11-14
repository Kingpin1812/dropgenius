import pytest

from app.core import tls
from app.core.config import Settings
from app.main import create_app


def test_system_trust_store_on_by_default() -> None:
    assert Settings(_env_file=None).tls_use_system_trust_store is True


def test_create_app_injects_system_trust_store(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(tls, "_injected", False)
    monkeypatch.setattr(tls.truststore, "inject_into_ssl", lambda: calls.append("inject"))
    create_app(Settings(_env_file=None, app_env="test"))
    create_app(Settings(_env_file=None, app_env="test"))  # idempotent
    assert calls == ["inject"]


def test_trust_store_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(tls, "_injected", False)
    monkeypatch.setattr(tls.truststore, "inject_into_ssl", lambda: calls.append("inject"))
    create_app(Settings(_env_file=None, app_env="test", tls_use_system_trust_store=False))
    assert calls == []
