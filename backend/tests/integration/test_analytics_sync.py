"""Copying store orders for analytics: idempotent, status changes kept, safe errors."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_store
from app.models import AuditEvent, StoreOrder, StoreOrderItem
from app.stores import base
from app.stores.fake import FakeStore
from tests.conftest import Login, MakeUser

pytestmark = pytest.mark.integration

T0 = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)


def order(status: str = "paid", *, minutes: int = 0, total: str = "1998.00") -> base.StoreOrder:
    when = T0 + timedelta(minutes=minutes)
    return base.StoreOrder(
        id=str(uuid.uuid4()),
        status=status,
        currency="INR",
        total=Decimal(total),
        country="IN",
        created_at=when,
        paid_at=when if status in ("paid", "shipped") else None,
        shipped_at=None,
        cancelled_at=None,
        updated_at=when,
        items=(
            base.StoreOrderItem(
                "p1", "DG-FAN", "Neck fan", Decimal("999.00"), 2, Decimal("1998.00")
            ),
        ),
    )


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def wired(api_client: TestClient, store: FakeStore) -> Iterator[TestClient]:
    app: Any = api_client.app
    app.dependency_overrides[get_store] = lambda: store
    yield api_client


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def viewer(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="viewer", email="view@example.com")
    return login("view@example.com")


def sync(client: TestClient, headers: dict[str, str]) -> Any:
    return client.post("/api/v1/analytics/sync", headers=headers)


def test_sync_copies_orders_and_is_idempotent(
    wired: TestClient, op: dict[str, str], store: FakeStore, db_session: Session
) -> None:
    store.orders = [order(minutes=i) for i in range(3)]
    first = sync(wired, op)
    assert first.status_code == 200, first.text
    assert (first.json()["created"], first.json()["updated"]) == (3, 0)
    again = sync(wired, op).json()
    assert (again["created"], again["updated"]) == (0, 0)  # overlap re-reads are "unchanged"
    assert again["unchanged"] == 3
    assert db_session.scalar(select(func.count()).select_from(StoreOrder)) == 3
    assert db_session.scalar(select(func.count()).select_from(StoreOrderItem)) == 3


def test_status_change_replaces_the_copy(
    wired: TestClient, op: dict[str, str], store: FakeStore, db_session: Session
) -> None:
    placed = order("paid")
    store.orders = [placed]
    sync(wired, op)
    cancelled = base.StoreOrder(
        **{
            **placed.__dict__,
            "status": "cancelled",
            "cancelled_at": T0 + timedelta(hours=1),
            "updated_at": T0 + timedelta(hours=1),
        }
    )
    store.orders = [cancelled]
    result = sync(wired, op).json()
    assert (result["created"], result["updated"]) == (0, 1)
    row = db_session.scalars(select(StoreOrder)).one()
    assert row.status == "cancelled" and len(row.items) == 1


def test_many_pages(wired: TestClient, op: dict[str, str], store: FakeStore) -> None:
    store.orders = [order(minutes=i) for i in range(450)]
    result = sync(wired, op).json()
    assert result["created"] == 450 and result["complete"] is True


def test_store_errors_are_fixed_messages(
    wired: TestClient, op: dict[str, str], store: FakeStore
) -> None:
    store.fail_with = base.StoreUnavailable("Can't read orders from DropShop right now")
    r = sync(wired, op)
    assert (r.status_code, r.json()["detail"]) == (503, "Can't read orders from DropShop right now")
    store.fail_with = base.StoreRejected("DropShop sent an unexpected answer")
    assert sync(wired, op).status_code == 502


def test_not_connected_is_503(api_client: TestClient, op: dict[str, str]) -> None:
    app: Any = api_client.app
    app.dependency_overrides[get_store] = lambda: None
    assert sync(api_client, op).status_code == 503
    status = api_client.get("/api/v1/analytics/sync", headers=op).json()
    assert status["connected"] is False


def test_viewer_reads_status_but_cannot_sync(
    wired: TestClient, viewer: dict[str, str], op: dict[str, str]
) -> None:
    assert sync(wired, viewer).status_code == 403
    sync(wired, op)
    status = wired.get("/api/v1/analytics/sync", headers=viewer).json()
    assert status["connected"] is True and status["last_synced_at"] is not None


def test_sync_is_audited(
    wired: TestClient, op: dict[str, str], store: FakeStore, db_session: Session
) -> None:
    store.orders = [order()]
    sync(wired, op)
    audit = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "analytics.orders_synced")
    ).one()
    assert audit.details["created"] == 1


def test_summary_after_sync_uses_validation_costs(
    wired: TestClient, op: dict[str, str], viewer: dict[str, str], store: FakeStore
) -> None:
    now = datetime.now(UTC)
    recent = base.StoreOrder(**{**order("paid").__dict__, "created_at": now - timedelta(days=1)})
    old = base.StoreOrder(**{**order("paid").__dict__, "created_at": now - timedelta(days=40)})
    store.orders = [recent, old]
    sync(wired, op)
    body = wired.get("/api/v1/analytics/summary", headers=viewer, params={"days": 30}).json()
    inr = body["summary"]["currencies"][0]
    assert (inr["paid_orders"], inr["revenue"], inr["previous_paid_orders"]) == (1, "1998.00", 1)
    fan = body["summary"]["products"][0]
    assert fan["sku"] == "DG-FAN" and fan["gross_margin"] is None  # no listing/validation yet
    assert body["ads_connected"] is False and body["last_synced_at"] is not None
    assert (
        wired.get("/api/v1/analytics/summary", headers=viewer, params={"days": 0}).status_code
        == 422
    )


def test_margin_comes_from_the_listed_products_latest_validation(
    wired: TestClient,
    op: dict[str, str],
    store: FakeStore,
    db_session: Session,
    product: Any,
) -> None:
    # Review finding: the order SKU -> listing -> latest validation path was untested.
    from app.models import Listing, ProductValidation

    r = wired.post(
        f"/api/v1/products/{product.id}/validations", headers=op, json={"selling_price": "999.00"}
    )
    assert r.status_code == 201, r.text
    db_session.add(
        Listing(product_id=product.id, sku="DG-FAN", title="Neck fan", price=Decimal("999.00"))
    )
    db_session.flush()
    first = db_session.scalars(select(ProductValidation)).one()
    landed = Decimal(str(first.results["landed_cost"]))
    now = datetime.now(UTC)
    one = base.StoreOrderItem("p1", "DG-FAN", "Neck fan", Decimal("999.00"), 1, Decimal("999.00"))
    store.orders = [
        base.StoreOrder(
            **{**order("paid").__dict__, "created_at": now - timedelta(days=1), "items": (one,)}
        )
    ]
    sync(wired, op)

    def fan() -> Any:
        body = wired.get("/api/v1/analytics/summary", headers=op).json()
        return body["summary"]["products"][0]

    got = fan()
    # The fixture's prices include 18% tax: the margin is on 999 / 1.18 = 846.61.
    assert got["net_revenue"] == "846.61"
    assert Decimal(got["gross_margin"]) == Decimal("846.61") - landed
    assert got["unknown_reason"] is None

    def newer(**changes: Any) -> None:
        db_session.add(
            ProductValidation(
                product_id=first.product_id,
                offer_id=first.offer_id,
                assumptions_id=first.assumptions_id,
                selling_price=first.selling_price,
                pricing_version=first.pricing_version,
                risk_version=first.risk_version,
                inputs={**first.inputs, **changes.get("inputs", {})},
                results={**first.results, **changes.get("results", {})},
                missing=[],
                reasons=[],
                recommendation=first.recommendation,
                created_at=now + timedelta(seconds=changes.get("later", 0)),
            )
        )
        db_session.flush()

    newer(results={"landed_cost": "700.00"})
    assert fan()["gross_margin"] == "146.61"  # the newest validation wins
    newer(inputs={"store_currency": "USD"}, later=1)
    assert (fan()["gross_margin"], fan()["unknown_reason"]) == (None, "other_currency")
