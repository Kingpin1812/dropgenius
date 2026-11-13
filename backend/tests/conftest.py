import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

pytest_plugins = ["tests.db_fixtures"]


@pytest.fixture
def test_settings() -> Settings:
    return Settings(_env_file=None, app_env="test")


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    return TestClient(create_app(test_settings))
