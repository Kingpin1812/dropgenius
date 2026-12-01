"""publish_listing: an approved listing becomes a DropShop draft (or a dry run). Runs the
real graph in the request's background task, with InMemorySaver and a FakeStore."""

import uuid
from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_checkpointer, get_research_connectors, get_session_scope, get_store
from app.core.config import Settings
from app.models import Approval, AuditEvent, Listing, Product
from app.research.service import ResearchConnectors
from app.stores.base import StoreAuthError, StoreProduct, StoreUnavailable
from app.stores.fake import FakeStore
from tests.conftest import Login, MakeUser
from tests.integration.test_research_api import FakeSearch, trends

pytestmark = pytest.mark.integration

DRAFT = {
    "sku": "DG-FAN-001",
    "title": "Portable neck fan",
    "description": "Quiet, rechargeable",
    "price": "999.00",
    "stock": 25,
    "image_url": None,
}


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def wired(api_client: TestClient, db_session: Session, store: FakeStore) -> TestClient:
    overrides = api_client.app.dependency_overrides  # type: ignore[attr-defined]
    saver = InMemorySaver()
    overrides[get_checkpointer] = lambda: saver
    overrides[get_session_scope] = lambda: lambda: nullcontext(db_session)
    connectors = ResearchConnectors(
        trends=trends(), searxng=FakeSearch("searxng"), youtube=FakeSearch("youtube")
    )
    overrides[get_research_connectors] = lambda: connectors
    overrides[get_store] = lambda: store
    return api_client


def live(client: TestClient) -> None:
    client.app.state.settings = Settings(  # type: ignore[attr-defined,call-arg]
        _env_file=None, app_env="test", external_writes_enabled=True, dry_run=False
    )


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


@pytest.fixture
def ready(product: Product, db_session: Session) -> Product:
    """A product an admin already approved for listing (Phase 6)."""
    product.status = "approved"
    product.ready_for_listing_at = datetime.now(UTC)
    db_session.flush()
    return product


def save(client: TestClient, headers: dict[str, str], p: Product, **fields: Any) -> Any:
    r = client.put(f"/api/v1/products/{p.id}/listing", headers=headers, json={**DRAFT, **fields})
    assert r.status_code == 200, r.text
    return r.json()


def publish(client: TestClient, headers: dict[str, str], p: Product) -> Any:
    return client.post(f"/api/v1/products/{p.id}/listing/publish", headers=headers)


def waiting(client: TestClient, headers: dict[str, str], p: Product) -> dict[str, Any]:
    save(client, headers, p)
    r = publish(client, headers, p)
    assert r.status_code == 202, r.text
    run = client.get(f"/api/v1/workflows/{r.json()['id']}", headers=headers).json()
    assert run["status"] == "waiting_approval", run
    approval = client.get(f"/api/v1/approvals/{run['approval_id']}", headers=headers).json()
    return {"run": run, "approval": approval}


def decide(client: TestClient, headers: dict[str, str], w: dict[str, Any], **body: Any) -> Any:
    payload = {"decision": "approve", "reason": "Checked the listing", **body}
    payload.setdefault("payload_hash", w["approval"]["payload_hash"])
    return client.post(
        f"/api/v1/approvals/{w['approval']['id']}/decision", headers=headers, json=payload
    )


def run_of(client: TestClient, headers: dict[str, str], w: dict[str, Any]) -> Any:
    return client.get(f"/api/v1/workflows/{w['run']['id']}", headers=headers).json()


def listing_of(client: TestClient, headers: dict[str, str], p: Product) -> Any:
    return client.get(f"/api/v1/products/{p.id}/listing", headers=headers).json()["listing"]


def test_the_approval_shows_the_exact_listing(
    wired: TestClient, op: dict[str, str], ready: Product
) -> None:
    w = waiting(wired, op, ready)
    payload = w["approval"]["payload"]
    assert w["approval"]["action_type"] == "publish_listing"
    assert (payload["sku"], payload["title"], payload["price"], payload["stock"]) == (
        "DG-FAN-001",
        "Portable neck fan",
        "999.00",
        25,
    )
    assert (payload["store"], payload["writes"]) == ("dropshop", "dry_run")
    # Everything that is sent is shown to the approver (review I3).
    assert (payload["currency"], payload["description"], payload["image_url"]) == (
        "INR",
        "Quiet, rechargeable",
        None,
    )
    assert "validated_price" in payload and "contribution" in payload
    assert listing_of(wired, op, ready)["status"] == "pending_approval"


def test_approve_live_creates_one_draft_in_store(
    wired: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    ready: Product,
    store: FakeStore,
    db_session: Session,
) -> None:
    live(wired)
    w = waiting(wired, op, ready)
    assert w["approval"]["payload"]["writes"] == "live"
    assert decide(wired, admin, w).status_code == 200
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"]) == ("completed", "listed")
    assert [c for c in store.calls if c.startswith("create")] == ["create DG-FAN-001"]
    listing = listing_of(wired, op, ready)
    made = store.products["DG-FAN-001"]
    assert (listing["status"], listing["store_product_id"], listing["store_name"]) == (
        "published",
        made.id,
        "dropshop",
    )
    assert listing["store_url"] == f"http://127.0.0.1:3100/admin/products/{made.id}"
    approval = db_session.get(Approval, uuid.UUID(w["approval"]["id"]))
    assert approval is not None and approval.executed_at is not None
    assert approval.outcome == "Created in DropShop as a draft"


def test_dry_run_never_calls_the_store(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"]) == ("completed", "dry_run")
    assert not [c for c in store.calls if c.startswith("create")]
    assert listing_of(wired, op, ready)["status"] == "dry_run"
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=op).json()
    assert approval["outcome"] == "Dry run: DropShop was not called"


def test_switching_to_live_after_the_request_needs_a_new_approval(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    w = waiting(wired, op, ready)  # requested as a dry run
    live(wired)
    decide(wired, admin, w)
    assert run_of(wired, op, w)["outcome"] == "stale"
    assert not [c for c in store.calls if c.startswith("create")]


def test_listing_change_after_request_is_stale(
    wired: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    ready: Product,
    store: FakeStore,
    db_session: Session,
) -> None:
    live(wired)
    w = waiting(wired, op, ready)
    listing = db_session.scalars(select(Listing).where(Listing.product_id == ready.id)).one()
    listing.price = listing.price + 1  # changed behind the approval's back
    db_session.flush()
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"]) == ("failed", "stale")
    assert not [c for c in store.calls if c.startswith("create")]
    assert listing_of(wired, op, ready)["status"] == "draft"


def test_not_ready_at_execution_refuses(
    wired: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    ready: Product,
    store: FakeStore,
    db_session: Session,
) -> None:
    live(wired)
    w = waiting(wired, op, ready)
    ready.ready_for_listing_at = None  # a recalculation or an override undid "ready"
    db_session.flush()
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"]) == ("failed", "not_ready")
    assert run["error"] == "The product is no longer ready for listing"
    assert not [c for c in store.calls if c.startswith("create")]
    assert listing_of(wired, op, ready)["status"] == "draft"


def test_reject_returns_listing_to_draft(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    live(wired)
    w = waiting(wired, op, ready)
    decide(wired, admin, w, decision="reject", reason="Fix the title first")
    assert run_of(wired, op, w)["outcome"] == "rejected_by_admin"
    assert listing_of(wired, op, ready)["status"] == "draft"
    assert not [c for c in store.calls if c.startswith("create")]


def test_execution_is_idempotent_on_store_retry(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    from decimal import Decimal

    live(wired)
    # A first attempt reached DropShop but its answer was lost: our own draft is there.
    store.products["DG-FAN-001"] = StoreProduct(
        "existing-id",
        "DG-FAN-001",
        "Portable neck fan",
        Decimal("999.00"),
        "draft",
        description="Quiet, rechargeable",
        stock=25,
        image_url=None,
        source="integration",
    )
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"]) == ("completed", "already_in_store")
    assert len(store.products) == 1
    assert listing_of(wired, op, ready)["store_product_id"] == "existing-id"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (StoreUnavailable("Can't reach DropShop"), "Can't reach DropShop"),
        (StoreAuthError("The DropShop key is read-only"), "The DropShop key is read-only"),
    ],
)
def test_store_errors_fail_cleanly(
    wired: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    ready: Product,
    store: FakeStore,
    db_session: Session,
    error: Exception,
    message: str,
) -> None:
    live(wired)
    store.fail_with = error  # type: ignore[assignment]
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["status"], run["outcome"], run["error"]) == ("failed", "store_error", message)
    listing = listing_of(wired, op, ready)
    assert (listing["status"], listing["error"]) == ("failed", message)
    audit = db_session.scalars(
        select(AuditEvent).where(AuditEvent.action == "listing.publish_failed")
    ).one()
    assert "dsk_" not in str(audit.details)
    # Fixed: the listing can be edited and published again.
    store.fail_with = None
    save(wired, op, ready)
    assert publish(wired, op, ready).status_code == 202


def test_not_connected_fails_cleanly(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product
) -> None:
    wired.app.dependency_overrides[get_store] = lambda: None  # type: ignore[attr-defined]
    live(wired)
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["outcome"], run["error"]) == ("store_error", "DropShop is not connected")


def test_publish_requires_ready_and_saved_listing(
    wired: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    r = publish(wired, op, product)
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "Approve the product first (it is not ready for listing)",
    )
    product.ready_for_listing_at = datetime.now(UTC)
    db_session.flush()
    r = publish(wired, op, product)
    assert (r.status_code, r.json()["detail"]) == (409, "Save the listing first")


def test_only_one_active_workflow_per_product(
    wired: TestClient, op: dict[str, str], ready: Product
) -> None:
    waiting(wired, op, ready)
    r = publish(wired, op, ready)
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "A workflow is already active for this product",
    )


def test_operator_cannot_decide(wired: TestClient, op: dict[str, str], ready: Product) -> None:
    w = waiting(wired, op, ready)
    assert decide(wired, op, w).status_code == 403


def test_viewer_cannot_publish(
    wired: TestClient, ready: Product, make_user: MakeUser, login: Login, op: dict[str, str]
) -> None:
    save(wired, op, ready)
    make_user(role="viewer", email="viewer@example.com")
    assert publish(wired, login("viewer@example.com"), ready).status_code == 403


def test_published_listing_cannot_be_published_again(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product
) -> None:
    live(wired)
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    r = publish(wired, op, ready)
    assert (r.status_code, r.json()["detail"]) == (409, "This listing is already in the shop")


def test_runs_can_be_listed_by_kind(wired: TestClient, op: dict[str, str], ready: Product) -> None:
    w = waiting(wired, op, ready)
    by_kind = wired.get(
        "/api/v1/workflows",
        headers=op,
        params={"product_id": str(ready.id), "kind": "publish_listing"},
    ).json()
    assert [r["id"] for r in by_kind] == [w["run"]["id"]]
    others = wired.get(
        "/api/v1/workflows",
        headers=op,
        params={"product_id": str(ready.id), "kind": "product_pipeline"},
    ).json()
    assert others == []


def test_existing_sku_from_someone_else_is_not_linked(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    from decimal import Decimal

    live(wired)
    # The shop admin already sells something else under this SKU.
    store.products["DG-FAN-001"] = StoreProduct(
        "theirs", "DG-FAN-001", "Desk lamp", Decimal("5.00"), "published", source="admin"
    )
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    run = run_of(wired, op, w)
    assert (run["outcome"], run["error"]) == (
        "store_error",
        "Another DropShop product already uses this SKU",
    )
    listing = listing_of(wired, op, ready)
    assert (listing["status"], listing["store_product_id"]) == ("failed", None)


def test_uncertain_send_is_recorded_as_unknown(
    wired: TestClient,
    op: dict[str, str],
    admin: dict[str, str],
    ready: Product,
    store: FakeStore,
    db_session: Session,
) -> None:
    from app.stores.base import StoreUncertain
    from app.stores.dropshop import UNCERTAIN

    live(wired)
    store.fail_with = StoreUncertain(UNCERTAIN)  # type: ignore[assignment]
    w = waiting(wired, op, ready)
    decide(wired, admin, w)
    approval = db_session.get(Approval, uuid.UUID(w["approval"]["id"]))
    assert approval is not None and approval.outcome is not None
    assert approval.outcome.startswith("Unknown:") and "Not sent" not in approval.outcome
    assert listing_of(wired, op, ready)["error"] == UNCERTAIN


def test_failed_store_call_is_traced_from_request_to_store(
    wired: TestClient, op: dict[str, str], admin: dict[str, str], ready: Product, store: FakeStore
) -> None:
    # Phase 8 exit criterion for the listing workflow (merge review): one trace from the
    # decision request through the workflow and its nodes down to the DropShop tool call.
    from app.stores.base import StoreUnavailable
    from tests.otel import by_name, captured_spans

    live(wired)
    w = waiting(wired, op, ready)
    store.fail_with = StoreUnavailable("Can't reach DropShop")
    spans = captured_spans()
    response = decide(wired, admin, w)
    assert response.status_code == 200
    assert run_of(wired, op, w)["status"] == "failed"
    finished = spans.get_finished_spans()
    tool = by_name(finished, "tool dropshop.create_draft")
    node = by_name(finished, "graph.node execute")
    workflow = [s for s in finished if s.name == "workflow publish_listing"]
    assert workflow, [s.name for s in finished]
    assert tool.parent is not None and tool.parent.span_id == node.context.span_id
    trace_id = format(tool.context.trace_id, "032x")
    assert response.headers["X-Trace-ID"] == trace_id
    assert tool.status.status_code.name == "ERROR"
