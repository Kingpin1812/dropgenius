import pytest
from pydantic import ValidationError

from dropshop.config import Settings


def test_database_url_is_built_from_postgres_settings() -> None:
    s = Settings(_env_file=None, postgres_password="p@ss", db_name="dropshop")  # type: ignore[call-arg]
    assert s.database_url == "postgresql+psycopg://dropgenius:p%40ss@127.0.0.1:5432/dropshop"


def test_currency_must_be_three_capitals() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, postgres_password="x", currency="inr")  # type: ignore[call-arg]
