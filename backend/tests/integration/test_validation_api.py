from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, PricingAssumptions
from tests.conftest import Login, MakeUser
from tests.db_fixtures import alembic_config

pytestmark = pytest.mark.integration

ASSUMPTIONS = "/api/v1/pricing/assumptions"

SETTINGS: dict[str, Any] = {
    "currency": "INR",
    "price_includes_tax": True,
    "tax_rate": "0.18",
    "duty_rate": "0.10",
    "return_rate": "0.05",
    "payment_fee_rate": "0.02",
    "payment_fee_fixed": "3.00",
    "store_fee_rate": "0.01",
    "packaging_cost": "15.00",
    "fulfillment_cost": "20.00",
    "ad_cost_per_order": "150.00",
    "target_margin": "0.15",
}


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


# --- Task 3: assumptions ---------------------------------------------------------------


def test_assumptions_404_before_first_save(api_client: TestClient, op: dict[str, str]) -> None:
    r = api_client.get(ASSUMPTIONS, headers=op)
    assert r.status_code == 404
    assert r.json()["detail"] == "No pricing settings yet"


def test_admin_saves_new_version_old_kept(
    api_client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    first = api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    assert first.status_code == 200, first.text
    assert first.json()["tax_rate"] == "0.1800"
    second = api_client.put(ASSUMPTIONS, headers=admin, json={**SETTINGS, "tax_rate": "0.12"})
    assert second.json()["id"] != first.json()["id"]
    current = api_client.get(ASSUMPTIONS, headers=admin).json()
    assert (current["id"], current["tax_rate"]) == (second.json()["id"], "0.1200")
    assert db_session.scalar(select(func.count()).select_from(PricingAssumptions)) == 2
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "pricing.assumptions_changed")
    ).all()
    assert len(events) == 2


def test_unknown_rates_are_saved_as_unknown(api_client: TestClient, admin: dict[str, str]) -> None:
    r = api_client.put(
        ASSUMPTIONS, headers=admin, json={**SETTINGS, "duty_rate": None, "ad_cost_per_order": None}
    )
    assert r.status_code == 200
    assert (r.json()["duty_rate"], r.json()["ad_cost_per_order"]) == (None, None)


def test_operator_cannot_change_assumptions(api_client: TestClient, op: dict[str, str]) -> None:
    assert api_client.put(ASSUMPTIONS, headers=op, json=SETTINGS).status_code == 403


@pytest.mark.parametrize(
    "bad",
    [
        {"tax_rate": "1.5"},
        {"return_rate": "-0.1"},
        {"payment_fee_rate": None},  # fees are required (0 is allowed, unknown is not)
        {"packaging_cost": "-1.00"},
        {"currency": "inr"},
        {"target_margin": "2"},
        {"surprise": "field"},
    ],
)
def test_bad_settings_refused(
    api_client: TestClient, admin: dict[str, str], bad: dict[str, Any]
) -> None:
    assert api_client.put(ASSUMPTIONS, headers=admin, json={**SETTINGS, **bad}).status_code == 422


def test_migration_roundtrip_includes_0005(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)
    command.downgrade(cfg, "0004")
    command.upgrade(cfg, "head")
