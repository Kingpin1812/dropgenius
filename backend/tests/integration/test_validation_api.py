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


# --- Task 4: validate a product ---------------------------------------------------------


@pytest.fixture
def offered(db_session: Session) -> dict[str, Any]:
    """A product with a preferred, fresh INR offer from a verified supplier (fixture A)."""
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.models import Product, Supplier, SupplierOffer

    product = Product(name="Portable neck fan", status="shortlisted")
    supplier = Supplier(name="Fan Factory", verification_status="verified")
    db_session.add_all([product, supplier])
    db_session.flush()
    offer = SupplierOffer(
        product_id=product.id,
        supplier_id=supplier.id,
        source="manual",
        product_match="USB neck fan",
        unit_price=Decimal("250.00"),
        shipping_cost=Decimal("60.00"),
        currency="INR",
        quoted_at=datetime.now(UTC) - timedelta(days=3),
        is_preferred=True,
    )
    db_session.add(offer)
    db_session.flush()
    return {"product": product, "supplier": supplier, "offer": offer}


def validate(
    client: TestClient, headers: dict[str, str], product_id: Any, price: str = "999.00"
) -> Any:
    return client.post(
        f"/api/v1/products/{product_id}/validations", headers=headers, json={"selling_price": price}
    )


def history_of(client: TestClient, headers: dict[str, str], product_id: Any) -> Any:
    return client.get(f"/api/v1/products/{product_id}/validations", headers=headers).json()


def test_validation_uses_preferred_offer_and_latest_assumptions(
    api_client: TestClient, admin: dict[str, str], op: dict[str, str], offered: dict[str, Any]
) -> None:
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    r = validate(api_client, op, offered["product"].id)
    assert r.status_code == 201, r.text
    body = r.json()
    # Same numbers as the hand-worked fixture A in tests/unit/test_pricing.py.
    assert body["results"]["contribution"] == "251.31"
    assert body["results"]["contribution_rate"] == "0.2968"
    assert body["results"]["break_even_price"] == "674.77"
    assert body["results"]["break_even_roas"] == "2.49"
    assert body["inputs"]["unit_cost"] == "250.00"
    assert body["inputs"]["tax_rate"] == "0.1800"
    assert body["offer"] == {
        "id": str(offered["offer"].id),
        "supplier_name": "Fan Factory",
        "product_match": "USB neck fan",
    }
    assert (body["recommendation"], body["reasons"], body["missing"]) == ("approved", [], [])
    assert body["formulas"]["break_even_price"].startswith("Lowest price")


def test_no_preferred_offer_409(
    api_client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    from app.models import Product

    product = Product(name="Lonely product", status="shortlisted")
    db_session.add(product)
    db_session.flush()
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    r = validate(api_client, admin, product.id)
    assert (r.status_code, r.json()["detail"]) == (409, "Mark a preferred supplier offer first")


def test_no_assumptions_409(
    api_client: TestClient, op: dict[str, str], offered: dict[str, Any]
) -> None:
    r = validate(api_client, op, offered["product"].id)
    assert (r.status_code, r.json()["detail"]) == (409, "Save pricing settings first")


def test_snapshot_survives_assumption_change(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any]
) -> None:
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    first = validate(api_client, admin, pid).json()
    api_client.put(ASSUMPTIONS, headers=admin, json={**SETTINGS, "tax_rate": "0.05"})
    second = validate(api_client, admin, pid).json()
    history = history_of(api_client, admin, pid)
    assert [h["id"] for h in history] == [second["id"], first["id"]]  # newest first
    old = history[1]
    assert old["inputs"]["tax_rate"] == "0.1800"
    assert old["results"]["contribution"] == "251.31"
    assert history[0]["inputs"]["tax_rate"] == "0.0500"
    assert old["assumptions_id"] != history[0]["assumptions_id"]


def test_snapshot_survives_new_preferred_offer(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    from decimal import Decimal

    from app.models import SupplierOffer

    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    validate(api_client, admin, pid)
    offered["offer"].is_preferred = False
    db_session.flush()
    newer = SupplierOffer(
        product_id=pid,
        supplier_id=offered["supplier"].id,
        source="manual",
        product_match="Another fan",
        unit_price=Decimal("400.00"),
        currency="INR",
        is_preferred=True,
    )
    db_session.add(newer)
    db_session.flush()
    history = history_of(api_client, admin, pid)
    assert history[0]["offer"]["id"] == str(offered["offer"].id)
    assert history[0]["inputs"]["unit_cost"] == "250.00"


def test_product_status_follows_recommendation(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    pid = offered["product"].id
    offered["supplier"].verification_status = "unverified"
    db_session.flush()
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    body = validate(api_client, admin, pid).json()
    assert (body["recommendation"], body["reasons"]) == ("needs_review", ["Supplier not verified"])
    db_session.refresh(offered["product"])
    assert offered["product"].status == "needs_review"

    losing = validate(api_client, admin, pid, price="500.00").json()
    assert losing["recommendation"] == "rejected"
    db_session.refresh(offered["product"])
    assert offered["product"].status == "rejected"


def test_currency_mismatch_is_not_calculated(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    offered["offer"].currency = "USD"
    db_session.flush()
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    body = validate(api_client, admin, offered["product"].id).json()
    assert body["recommendation"] == "needs_review"
    expected = "Offer is in USD but your store sells in INR; prices are never converted"
    assert expected in body["reasons"]
    assert all(v is None for k, v in body["results"].items() if k != "unreachable")


def test_validation_is_audited(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    body = validate(api_client, admin, offered["product"].id).json()
    event = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "product.validated")
    ).one()
    assert event.entity_id == str(offered["product"].id)
    assert event.details == {
        "validation_id": body["id"],
        "offer_id": str(offered["offer"].id),
        "recommendation": "approved",
        "previous_status": "shortlisted",
        "override_kept": False,
        "ready_cleared": False,
    }


def test_viewer_cannot_validate_but_can_read(
    api_client: TestClient,
    admin: dict[str, str],
    make_user: MakeUser,
    login: Login,
    offered: dict[str, Any],
) -> None:
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    make_user(role="viewer", email="v@example.com")
    viewer = login("v@example.com")
    assert validate(api_client, viewer, pid).status_code == 403
    url = f"/api/v1/products/{pid}/validations"
    assert api_client.get(url, headers=viewer).status_code == 200


# --- Task 5: admin override ------------------------------------------------------------


def decide(client: TestClient, headers: dict[str, str], product_id: Any, **body: Any) -> Any:
    return client.post(f"/api/v1/products/{product_id}/decision", headers=headers, json=body)


def test_admin_override_with_reason_audited(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    v = validate(api_client, admin, pid, price="500.00").json()
    assert v["recommendation"] == "rejected"
    reason = "Launch price test approved by owner"
    r = decide(api_client, admin, pid, status="approved", reason=reason)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    db_session.refresh(offered["product"])
    assert offered["product"].status == "approved"
    event = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "product.decision_overridden")
    ).one()
    assert event.entity_id == str(pid)
    assert event.details == {
        "old": "rejected",
        "new": "approved",
        "reason": reason,
        "validation_id": v["id"],
        "ready_cleared": False,
    }


def test_override_without_any_validation_records_none(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    pid = offered["product"].id
    r = decide(api_client, admin, pid, status="rejected", reason="Not for our store")
    assert r.status_code == 200
    event = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "product.decision_overridden")
    ).one()
    assert event.details["validation_id"] is None
    assert event.details["old"] == "shortlisted"


def test_operator_cannot_override_403(
    api_client: TestClient, op: dict[str, str], offered: dict[str, Any]
) -> None:
    r = decide(api_client, op, offered["product"].id, status="approved", reason="Looks fine")
    assert r.status_code == 403


@pytest.mark.parametrize(
    "body",
    [
        {"status": "approved"},
        {"status": "approved", "reason": "ok"},
        {"status": "shortlisted", "reason": "Back to the list"},
        {"status": "approved", "reason": "x" * 501},
    ],
)
def test_override_needs_valid_status_and_reason_422(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], body: dict[str, Any]
) -> None:
    assert decide(api_client, admin, offered["product"].id, **body).status_code == 422


def test_override_unknown_product_404(api_client: TestClient, admin: dict[str, str]) -> None:
    import uuid

    r = decide(api_client, admin, uuid.uuid4(), status="approved", reason="Some good reason")
    assert r.status_code == 404


# --- final review fixes ----------------------------------------------------------------


def test_unreachable_is_returned_and_kept_in_the_snapshot(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any]
) -> None:
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json={**SETTINGS, "return_rate": "1.00"})
    body = validate(api_client, admin, pid).json()
    assert body["unreachable"] == ["break_even_price", "break_even_roas"]
    assert history_of(api_client, admin, pid)[0]["unreachable"] == body["unreachable"]


def test_operator_calculate_does_not_undo_admin_override(
    api_client: TestClient,
    admin: dict[str, str],
    op: dict[str, str],
    offered: dict[str, Any],
    db_session: Session,
) -> None:
    # Review I-3: re-running Calculate silently replaced an audited admin decision.
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    assert validate(api_client, op, pid).json()["recommendation"] == "approved"
    decide(api_client, admin, pid, status="rejected", reason="Owner does not want it")
    again = validate(api_client, op, pid).json()
    assert again["recommendation"] == "approved"
    assert again["override_kept"] is True
    db_session.refresh(offered["product"])
    assert offered["product"].status == "rejected"
    events = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "product.validated")
    ).all()
    last = next(e for e in events if e.details["validation_id"] == again["id"])
    assert last.details["override_kept"] is True
    assert last.details["previous_status"] == "rejected"


def test_admin_calculate_replaces_their_own_override(
    api_client: TestClient, admin: dict[str, str], offered: dict[str, Any], db_session: Session
) -> None:
    pid = offered["product"].id
    api_client.put(ASSUMPTIONS, headers=admin, json=SETTINGS)
    decide(api_client, admin, pid, status="rejected", reason="Owner does not want it")
    again = validate(api_client, admin, pid).json()
    assert again["override_kept"] is False
    db_session.refresh(offered["product"])
    assert offered["product"].status == "approved"
