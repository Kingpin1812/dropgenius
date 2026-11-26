"""Workflow API + runner. The pipeline runs in the background task (TestClient runs it
right after the response). Checkpoints: in-memory for API tests; the real Postgres
checkpointer for the restart test."""

import threading
import uuid
from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_checkpointer, get_research_connectors, get_session_scope
from app.models import Approval, PricingAssumptions, Product, Supplier, SupplierOffer, WorkflowRun
from app.research.service import ResearchConnectors
from app.workflows import approvals as approval_service
from tests.conftest import Login, MakeUser
from tests.integration.test_research_api import FakeSearch, trends

pytestmark = pytest.mark.integration

START = "/api/v1/workflows/product-pipeline"
NOW = datetime.now(UTC)


@pytest.fixture
def product(db_session: Session) -> Product:
    p = Product(name="Portable neck fan", status="shortlisted")
    s = Supplier(name="Fan Factory", verification_status="verified")
    db_session.add_all([p, s])
    db_session.flush()
    db_session.add_all(
        [
            SupplierOffer(
                product_id=p.id,
                supplier_id=s.id,
                source="manual",
                product_match="USB neck fan",
                unit_price=Decimal("250.00"),
                shipping_cost=Decimal("60.00"),
                currency="INR",
                quoted_at=NOW - timedelta(days=2),
                is_preferred=True,
            ),
            PricingAssumptions(
                currency="INR",
                price_includes_tax=True,
                tax_rate=Decimal("0.18"),
                duty_rate=Decimal("0.10"),
                return_rate=Decimal("0.05"),
                payment_fee_rate=Decimal("0.02"),
                payment_fee_fixed=Decimal("3.00"),
                store_fee_rate=Decimal("0.01"),
                packaging_cost=Decimal("15.00"),
                fulfillment_cost=Decimal("20.00"),
                ad_cost_per_order=Decimal("150.00"),
                target_margin=Decimal("0.15"),
                created_at=NOW - timedelta(hours=1),
            ),
        ]
    )
    db_session.flush()
    return p


@pytest.fixture
def wired(api_client: TestClient, db_session: Session) -> TestClient:
    overrides = api_client.app.dependency_overrides  # type: ignore[attr-defined]
    saver = InMemorySaver()
    overrides[get_checkpointer] = lambda: saver
    overrides[get_session_scope] = lambda: lambda: nullcontext(db_session)
    connectors = ResearchConnectors(
        trends=trends(), searxng=FakeSearch("searxng"), youtube=FakeSearch("youtube")
    )
    overrides[get_research_connectors] = lambda: connectors
    return api_client


@pytest.fixture
def op(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="operator", email="op@example.com")
    return login("op@example.com")


def start(
    client: TestClient, headers: dict[str, str], product: Product, price: str = "999.00"
) -> Any:
    return client.post(
        START, headers=headers, json={"product_id": str(product.id), "selling_price": price}
    )


def test_start_runs_until_waiting_for_approval(
    wired: TestClient, op: dict[str, str], product: Product
) -> None:
    r = start(wired, op, product)
    assert r.status_code == 202, r.text
    run = wired.get(f"/api/v1/workflows/{r.json()['id']}", headers=op).json()
    assert (run["status"], run["waiting_for"]) == ("waiting_approval", "approval")
    assert run["approval_id"]
    assert run["message"] == "Waiting for an admin to approve."


def test_one_active_pipeline_per_product(
    wired: TestClient, op: dict[str, str], product: Product
) -> None:
    assert start(wired, op, product).status_code == 202
    again = start(wired, op, product)
    assert again.status_code == 409
    assert again.json()["detail"] == "A workflow is already active for this product"


def test_resume_is_only_for_runs_waiting_for_input(
    wired: TestClient, op: dict[str, str], product: Product
) -> None:
    run_id = start(wired, op, product).json()["id"]
    r = wired.post(f"/api/v1/workflows/{run_id}/resume", headers=op)
    assert r.status_code == 409
    assert r.json()["detail"] == "This run is waiting for an approval decision, not for input"


def test_waiting_for_an_offer_then_continue(
    wired: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    offer = db_session.scalars(select(SupplierOffer)).one()
    offer.is_preferred = False
    db_session.flush()
    run_id = start(wired, op, product).json()["id"]
    run = wired.get(f"/api/v1/workflows/{run_id}", headers=op).json()
    assert (run["status"], run["waiting_for"]) == ("waiting_input", "preferred_offer")
    offer.is_preferred = True
    db_session.flush()
    assert wired.post(f"/api/v1/workflows/{run_id}/resume", headers=op).status_code == 202
    run = wired.get(f"/api/v1/workflows/{run_id}", headers=op).json()
    assert run["status"] == "waiting_approval"


def test_rejected_validation_completes_without_approval(
    wired: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    run_id = start(wired, op, product, price="500.00").json()["id"]
    run = wired.get(f"/api/v1/workflows/{run_id}", headers=op).json()
    assert (run["status"], run["outcome"], run["approval_id"]) == ("completed", "rejected", None)


def test_list_by_product_and_viewer_rules(
    wired: TestClient, op: dict[str, str], product: Product, make_user: MakeUser, login: Login
) -> None:
    run_id = start(wired, op, product).json()["id"]
    listed = wired.get(f"/api/v1/workflows?product_id={product.id}", headers=op).json()
    assert [r["id"] for r in listed] == [run_id]
    make_user(role="viewer", email="v@example.com")
    viewer = login("v@example.com")
    assert wired.get(f"/api/v1/workflows/{run_id}", headers=viewer).status_code == 200
    assert start(wired, viewer, product).status_code == 403


def test_unknown_product_404(wired: TestClient, op: dict[str, str]) -> None:
    r = wired.post(
        START, headers=op, json={"product_id": str(uuid.uuid4()), "selling_price": "9.99"}
    )
    assert r.status_code == 404


@pytest.fixture(scope="session")
def checkpoint_tables(test_database_url: str) -> str:
    """LangGraph's tables, set up before any test transaction is open: the setup's
    CREATE INDEX CONCURRENTLY waits for every open snapshot (see test_checkpoints.py)."""
    from app.workflows.runner import Checkpoints

    setup = Checkpoints(test_database_url)
    setup.setup()
    setup.close()
    return test_database_url


def test_restart_resumes_from_postgres_without_rerunning(
    checkpoint_tables: str, db_session: Session, product: Product, make_user: MakeUser
) -> None:
    """A brand-new runner (new connection pool, new graph) continues a run that was waiting
    for approval: nothing earlier re-runs and no second approval appears."""
    from app.core.config import Settings
    from app.models import User
    from app.workflows import approvals
    from app.workflows.runner import Checkpoints, run_pipeline

    admin: User = make_user(role="admin", email="boss@example.com")
    run = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status="running",
        selling_price=Decimal("999.00"),
        created_by_id=admin.id,
    )
    db_session.add(run)
    db_session.flush()
    search = FakeSearch("searxng")
    connectors = ResearchConnectors(trends=trends(), searxng=search, youtube=FakeSearch("youtube"))
    settings = Settings(_env_file=None, app_env="test")  # type: ignore[call-arg]
    scope = lambda: nullcontext(db_session)  # noqa: E731

    first = Checkpoints(checkpoint_tables)
    run_pipeline(
        run.id,
        resume=False,
        session_scope=scope,
        checkpointer=first.saver(),
        connectors=connectors,
        settings=settings,
        executor_id="first-server",
    )
    first.close()
    db_session.refresh(run)
    assert run.status == "waiting_approval"
    assert len(search.queries) == 1
    approval = db_session.scalars(select(Approval).where(Approval.run_id == run.id)).one()
    approvals.decide(
        db_session, approval, "approve", "Numbers checked", approval.payload_hash, actor=admin
    )

    second = Checkpoints(checkpoint_tables)  # "after a restart"
    run_pipeline(
        run.id,
        resume=True,
        session_scope=scope,
        checkpointer=second.saver(),
        connectors=connectors,
        settings=settings,
        executor_id="second-server",
    )
    second.close()
    db_session.refresh(run)
    assert (run.status, run.outcome) == ("completed", "ready_for_listing")
    assert len(search.queries) == 1  # leads were not fetched again
    count = db_session.scalar(
        select(func.count()).select_from(Approval).where(Approval.run_id == run.id)
    )
    assert count == 1


# --- Task 4: the approval gate --------------------------------------------------------


@pytest.fixture
def admin(make_user: MakeUser, login: Login) -> dict[str, str]:
    make_user(role="admin", email="boss@example.com")
    return login("boss@example.com")


def waiting_run(client: TestClient, headers: dict[str, str], product: Product) -> dict[str, Any]:
    run_id = start(client, headers, product).json()["id"]
    run = client.get(f"/api/v1/workflows/{run_id}", headers=headers).json()
    approval = client.get(f"/api/v1/approvals/{run['approval_id']}", headers=headers).json()
    return {"run": run, "approval": approval}


def decide(
    client: TestClient, headers: dict[str, str], approval: dict[str, Any], **body: Any
) -> Any:
    payload = {
        "decision": "approve",
        "reason": "Numbers checked",
        "payload_hash": approval["payload_hash"],
    }
    payload.update(body)
    return client.post(
        f"/api/v1/approvals/{approval['id']}/decision", headers=headers, json=payload
    )


def test_pending_approvals_list_shows_the_exact_action(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    pending = wired.get("/api/v1/approvals?status=pending", headers=admin).json()
    assert [a["id"] for a in pending] == [w["approval"]["id"]]
    payload = pending[0]["payload"]
    assert (payload["selling_price"], payload["contribution"], payload["supplier_name"]) == (
        "999.00",
        "251.31",
        "Fan Factory",
    )


def test_admin_approval_executes_and_completes_the_run(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    r = decide(wired, admin, w["approval"])
    assert r.status_code == 200, r.text
    run = wired.get(f"/api/v1/workflows/{w['run']['id']}", headers=admin).json()
    assert (run["status"], run["outcome"]) == ("completed", "ready_for_listing")
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=admin).json()
    assert approval["executed_at"] and approval["outcome"] == "Product marked ready for listing"


def test_wrong_hash_is_refused_and_the_run_keeps_waiting(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    r = decide(wired, admin, w["approval"], payload_hash="0" * 64)
    assert r.status_code == 409
    assert (
        r.json()["detail"]
        == "This approval does not match what you saw. Reload and check it again."
    )
    run = wired.get(f"/api/v1/workflows/{w['run']['id']}", headers=admin).json()
    assert run["status"] == "waiting_approval"


def test_operator_cannot_decide(
    wired: TestClient, admin: dict[str, str], op: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    assert decide(wired, op, w["approval"]).status_code == 403


def test_deciding_twice_is_refused(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    assert decide(wired, admin, w["approval"]).status_code == 200
    again = decide(wired, admin, w["approval"], decision="reject", reason="Changed my mind")
    assert (again.status_code, again.json()["detail"]) == (409, "This approval was already decided")


def test_change_after_the_request_makes_the_approval_stale(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    # Someone recalculates at another price before the admin decides.
    wired.post(
        f"/api/v1/products/{product.id}/validations",
        headers=admin,
        json={"selling_price": "899.00"},
    )
    assert decide(wired, admin, w["approval"]).status_code == 200
    run = wired.get(f"/api/v1/workflows/{w['run']['id']}", headers=admin).json()
    assert (run["status"], run["outcome"]) == ("failed", "stale")
    assert run["error"] == "Details changed after approval; approve again"
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=admin).json()
    assert (approval["status"], approval["executed_at"]) == ("stale", None)


def test_rejection_completes_without_executing(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"], decision="reject", reason="Not this season")
    run = wired.get(f"/api/v1/workflows/{w['run']['id']}", headers=admin).json()
    assert (run["status"], run["outcome"]) == ("completed", "rejected_by_admin")
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=admin).json()
    assert approval["executed_at"] is None


# --- Final review fixes ---------------------------------------------------------------
# Each test below pins one finding of the Phase 6 whole-branch review.

SETTINGS = {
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


def product_json(client: TestClient, headers: dict[str, str], product: Product) -> Any:
    return client.get(f"/api/v1/products/{product.id}", headers=headers).json()


def run_json(client: TestClient, headers: dict[str, str], run_id: str) -> Any:
    return client.get(f"/api/v1/workflows/{run_id}", headers=headers).json()


# C1: only an executed approval makes a product ready for listing.


def test_only_an_executed_approval_makes_the_product_ready(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    before = product_json(wired, admin, product)
    assert (before["status"], before["ready_for_listing_at"]) == ("approved", None)
    assert decide(wired, admin, w["approval"]).status_code == 200
    assert product_json(wired, admin, product)["ready_for_listing_at"] is not None
    db_session.refresh(product)
    assert product.ready_approval_id == uuid.UUID(w["approval"]["id"])


def test_rejected_approval_leaves_the_product_not_ready(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"], decision="reject", reason="Not this season")
    assert product_json(wired, admin, product)["ready_for_listing_at"] is None


def test_new_calculation_clears_ready_for_listing(
    wired: TestClient, admin: dict[str, str], op: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"])
    wired.post(
        f"/api/v1/products/{product.id}/validations",
        headers=op,
        json={"selling_price": "999.00"},
    )
    assert product_json(wired, admin, product)["ready_for_listing_at"] is None


def test_admin_override_clears_ready_for_listing(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"])
    r = wired.post(
        f"/api/v1/products/{product.id}/decision",
        headers=admin,
        json={"status": "approved", "reason": "Checked by hand"},
    )
    assert r.status_code == 200, r.text
    assert product_json(wired, admin, product)["ready_for_listing_at"] is None


# I6: the execution check uses live data, not the validation snapshot.


def test_settings_change_after_the_request_makes_the_approval_stale(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    r = wired.put(
        "/api/v1/pricing/assumptions", headers=admin, json={**SETTINGS, "target_margin": "0.10"}
    )
    assert r.status_code == 200, r.text
    decide(wired, admin, w["approval"])
    assert run_json(wired, admin, w["run"]["id"])["outcome"] == "stale"
    assert product_json(wired, admin, product)["ready_for_listing_at"] is None


def test_supplier_downgrade_after_the_request_makes_the_approval_stale(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    supplier = db_session.scalars(select(Supplier).where(Supplier.name == "Fan Factory")).one()
    r = wired.post(
        f"/api/v1/suppliers/{supplier.id}/verification",
        headers=admin,
        json={"status": "unverified", "reason": "Licence expired"},
    )
    assert r.status_code == 200, r.text
    decide(wired, admin, w["approval"])
    assert run_json(wired, admin, w["run"]["id"])["outcome"] == "stale"


def test_override_after_the_request_makes_the_approval_stale(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    wired.post(
        f"/api/v1/products/{product.id}/decision",
        headers=admin,
        json={"status": "rejected", "reason": "Brand risk"},
    )
    decide(wired, admin, w["approval"])
    assert run_json(wired, admin, w["run"]["id"])["outcome"] == "stale"
    after = product_json(wired, admin, product)
    assert (after["status"], after["ready_for_listing_at"]) == ("rejected", None)


def test_quote_ageing_changes_the_payload(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    from app.workflows.pipeline import build_payload

    waiting_run(wired, admin, product)
    now = datetime.now(UTC)
    fresh = build_payload(db_session, product.id, now=now)
    later = build_payload(db_session, product.id, now=now + timedelta(days=40))
    assert fresh is not None and later is not None
    assert approval_service.payload_hash(fresh) != approval_service.payload_hash(later)


# I7: an approval belongs to a live run, and a run that ends closes its approvals.


def test_decision_refused_when_the_run_is_over(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    run = db_session.get(WorkflowRun, uuid.UUID(w["run"]["id"]))
    assert run is not None
    run.status = "failed"
    db_session.flush()
    r = decide(wired, admin, w["approval"])
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "This workflow is no longer waiting for this approval",
    )


def test_unexpected_failure_closes_the_pending_approval(
    wired: TestClient,
    admin: dict[str, str],
    product: Product,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings
    from app.workflows.runner import run_pipeline

    w = waiting_run(wired, admin, product)

    class Broken:
        def invoke(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("boom")

    monkeypatch.setattr("app.workflows.runner.build_pipeline", lambda **kwargs: Broken())
    run_pipeline(
        uuid.UUID(w["run"]["id"]),
        resume=True,
        session_scope=lambda: nullcontext(db_session),
        checkpointer=InMemorySaver(),
        connectors=ResearchConnectors(
            trends=trends(), searxng=FakeSearch("searxng"), youtube=FakeSearch("youtube")
        ),
        settings=Settings(_env_file=None, app_env="test"),  # type: ignore[call-arg]
        executor_id="test-boot",
    )
    run = run_json(wired, admin, w["run"]["id"])
    assert (run["status"], run["error"]) == ("failed", "Unexpected error (RuntimeError)")
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=admin).json()
    assert (approval["status"], approval["outcome"]) == (
        "stale",
        "The workflow stopped before a decision",
    )


# I3: a decision made while the run is still recording its pause is picked up.


def test_runner_resumes_when_the_decision_came_first(
    db_session: Session, product: Product, make_user: MakeUser
) -> None:
    from langgraph.types import Interrupt

    from app.workflows.runner import record_pass

    user = make_user(role="admin", email="boss@example.com")
    run = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status="running",
        selling_price=Decimal("999.00"),
        created_by_id=user.id,
    )
    db_session.add(run)
    db_session.flush()
    approval = approval_service.request_approval(
        db_session, run, "mark_ready_for_listing", {"x": 1}, actor=user
    )
    paused = {"__interrupt__": [Interrupt(value={"waiting_for": "approval"})]}
    assert record_pass(db_session, run.id, paused) is False  # still pending: wait
    assert run.status == "waiting_approval"

    run.status = "running"
    approval_service.decide(
        db_session, approval, "approve", "Checked", approval.payload_hash, actor=user
    )
    assert record_pass(db_session, run.id, paused) is True  # decided already: go on
    assert run.status == "running"


# I4: a run left "running" by an earlier server process does not block the product.


def test_run_left_running_by_an_earlier_server_does_not_block_the_product(
    wired: TestClient, op: dict[str, str], product: Product, db_session: Session
) -> None:
    old = WorkflowRun(
        kind="product_pipeline",
        product_id=product.id,
        status="running",
        selling_price=Decimal("999.00"),
        executor_id="an-earlier-server",
    )
    db_session.add(old)
    db_session.flush()
    r = start(wired, op, product)
    assert r.status_code == 202, r.text
    db_session.refresh(old)
    assert (old.status, old.error) == (
        "failed",
        "Interrupted: the server restarted. Start the workflow again.",
    )
    new = db_session.get(WorkflowRun, uuid.UUID(r.json()["id"]))
    boot_id = wired.app.state.boot_id  # type: ignore[attr-defined]
    assert new is not None and new.executor_id == boot_id


# Minor: an executed approval is never marked stale; a rejection records its outcome.


def test_mark_stale_never_touches_an_executed_approval(
    wired: TestClient, admin: dict[str, str], product: Product, db_session: Session
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"])
    approval = db_session.get(Approval, uuid.UUID(w["approval"]["id"]))
    assert approval is not None and approval.executed_at is not None
    assert approval_service.mark_stale(db_session, approval, actor=None) is False
    db_session.refresh(approval)
    assert approval.status == "approved"


def test_rejection_is_recorded_as_the_outcome(
    wired: TestClient, admin: dict[str, str], product: Product
) -> None:
    w = waiting_run(wired, admin, product)
    decide(wired, admin, w["approval"], decision="reject", reason="Not this season")
    approval = wired.get(f"/api/v1/approvals/{w['approval']['id']}", headers=admin).json()
    assert approval["outcome"] == "Rejected by an admin"


# C2 and I5: races, with two real database connections (rows committed, then removed).


@pytest.fixture
def committed(test_engine: Engine) -> Iterator[dict[str, Any]]:
    from app.models import AuditEvent, User

    payload = {"action": "mark_ready_for_listing", "x": 1}
    with Session(test_engine) as s:
        user = User(
            email=f"race-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", role="admin"
        )
        item = Product(name="Race fan", status="approved")
        s.add_all([user, item])
        s.flush()
        run = WorkflowRun(
            kind="product_pipeline",
            product_id=item.id,
            status="waiting_approval",
            selling_price=Decimal("999.00"),
            created_by_id=user.id,
        )
        s.add(run)
        s.flush()
        approval = Approval(
            run_id=run.id,
            action_type="mark_ready_for_listing",
            payload=payload,
            payload_hash=approval_service.payload_hash(payload),
            status="pending",
        )
        s.add(approval)
        s.commit()
        ids = {
            "user": user.id,
            "product": item.id,
            "run": run.id,
            "approval": approval.id,
            "hash": approval.payload_hash,
        }
    yield ids
    with Session(test_engine) as s:
        s.execute(
            delete(AuditEvent).where(
                AuditEvent.entity_id.in_([str(ids["approval"]), str(ids["run"])])
            )
        )
        s.execute(delete(Approval).where(Approval.run_id == ids["run"]))
        s.execute(delete(WorkflowRun).where(WorkflowRun.id == ids["run"]))
        s.execute(delete(Product).where(Product.id == ids["product"]))
        s.execute(delete(User).where(User.id == ids["user"]))
        s.commit()


def in_thread(fn: Any) -> tuple[threading.Thread, dict[str, Any]]:
    out: dict[str, Any] = {}

    def target() -> None:
        try:
            out["value"] = fn()
        except BaseException as exc:  # inspected by the test
            out["error"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    return t, out


def test_two_admins_deciding_at_once_only_one_wins(
    committed: dict[str, Any], test_engine: Engine
) -> None:
    from app.models import User

    first, second = Session(test_engine), Session(test_engine)
    try:
        a1 = first.get(Approval, committed["approval"])
        a2 = second.get(Approval, committed["approval"])  # both loaded while pending
        u1, u2 = first.get(User, committed["user"]), second.get(User, committed["user"])
        assert a1 and a2 and u1 and u2
        approval_service.decide(
            first, a1, "approve", "Numbers checked", committed["hash"], actor=u1
        )

        def reject() -> str:
            approval_service.decide(
                second, a2, "reject", "Changed my mind", committed["hash"], actor=u2
            )
            second.commit()
            return "decided"

        t, out = in_thread(reject)
        t.join(1.0)
        assert t.is_alive()  # waits for the first decision
        first.commit()
        t.join(10)
        assert isinstance(out.get("error"), approval_service.AlreadyDecided)
        second.rollback()
        with Session(test_engine) as check:
            final = check.get(Approval, committed["approval"])
            assert final is not None and final.status == "approved"
    finally:
        first.close()
        second.close()


def test_continue_is_single_flight(committed: dict[str, Any], test_engine: Engine) -> None:
    from app.workflows.runner import claim_run

    with Session(test_engine) as s:
        run = s.get(WorkflowRun, committed["run"])
        assert run is not None
        run.status = "waiting_input"
        s.commit()
    first, second = Session(test_engine), Session(test_engine)
    try:
        assert claim_run(first, committed["run"], expected="waiting_input", executor_id="a")
        t, out = in_thread(
            lambda: claim_run(second, committed["run"], expected="waiting_input", executor_id="b")
        )
        t.join(1.0)
        assert t.is_alive()  # waits for the first claim
        first.commit()
        t.join(10)
        assert out == {"value": False}
    finally:
        first.close()
        second.close()
