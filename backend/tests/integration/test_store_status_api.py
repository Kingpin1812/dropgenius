"""GET /api/v1/store/status: is DropShop connected, and are writes live or a dry run?"""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_store
from app.core.config import Settings
from app.stores.fake import FakeStore
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

URL = "/api/v1/store/status"


@pytest.fixture
def viewer(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="viewer", email="viewer@example.com")
    return login("viewer@example.com")


def set_flags(client: TestClient, *, live: bool) -> None:
    client.app.state.settings = Settings(  # type: ignore[attr-defined,call-arg]
        _env_file=None,
        app_env="test",
        external_writes_enabled=live,
        dry_run=not live,
    )


def test_not_connected(api_client: TestClient, viewer: dict[str, str]) -> None:
    api_client.app.dependency_overrides[get_store] = lambda: None  # type: ignore[attr-defined]
    body = api_client.get(URL, headers=viewer).json()
    assert body == {
        "provider": "dropshop",
        "configured": False,
        "reachable": False,
        "scope": None,
        "currency": None,
        "writes": "dry_run",
        "message": "DropShop is not connected: add DROPSHOP_API_KEY to .env and restart",
        "web_url": "http://127.0.0.1:3100",
    }


def test_connected_dry_run_by_default(api_client: TestClient, viewer: dict[str, str]) -> None:
    store = FakeStore()
    api_client.app.dependency_overrides[get_store] = lambda: store  # type: ignore[attr-defined]
    body = api_client.get(URL, headers=viewer).json()
    assert (body["configured"], body["reachable"], body["scope"], body["writes"]) == (
        True,
        True,
        "read_write",
        "dry_run",
    )
    assert store.calls == ["health"]


@pytest.mark.parametrize(("live", "writes"), [(True, "live"), (False, "dry_run")])
def test_writes_are_live_only_with_both_flags(
    api_client: TestClient, viewer: dict[str, str], live: bool, writes: str
) -> None:
    api_client.app.dependency_overrides[get_store] = lambda: FakeStore()  # type: ignore[attr-defined]
    set_flags(api_client, live=live)
    assert api_client.get(URL, headers=viewer).json()["writes"] == writes


def test_one_flag_alone_is_still_a_dry_run(api_client: TestClient, viewer: dict[str, str]) -> None:
    api_client.app.dependency_overrides[get_store] = lambda: FakeStore()  # type: ignore[attr-defined]
    api_client.app.state.settings = Settings(  # type: ignore[attr-defined,call-arg]
        _env_file=None, app_env="test", external_writes_enabled=True, dry_run=True
    )
    assert api_client.get(URL, headers=viewer).json()["writes"] == "dry_run"


def test_needs_login(api_client: TestClient) -> None:
    assert api_client.get(URL).status_code == 401


def test_store_is_built_only_with_a_key() -> None:
    import httpx

    from app.stores import make_store

    client = httpx.Client()
    try:
        assert make_store(Settings(_env_file=None, app_env="test"), client) is None  # type: ignore[call-arg]
        made = make_store(
            Settings(_env_file=None, app_env="test", dropshop_api_key="dsk_x"),  # type: ignore[call-arg]
            client,
        )
        assert made is not None and made.name == "dropshop"
    finally:
        client.close()
