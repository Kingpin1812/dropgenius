"""Workflow API + runner. The pipeline runs in the background task (TestClient runs it
right after the response). Checkpoints: in-memory for API tests; the real Postgres
checkpointer for the restart test."""

import uuid
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_checkpointer, get_research_connectors, get_session_scope
from app.models import Approval, PricingAssumptions, Product, Supplier, SupplierOffer, WorkflowRun
from app.research.service import ResearchConnectors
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


def test_restart_resumes_from_postgres_without_rerunning(
    db_session: Session, product: Product, make_user: MakeUser, test_database_url: str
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

    first = Checkpoints(test_database_url)
    first.setup()  # what the backend does at startup
    run_pipeline(
        run.id,
        resume=False,
        session_scope=scope,
        checkpointer=first.saver(),
        connectors=connectors,
        settings=settings,
    )
    first.close()
    db_session.refresh(run)
    assert run.status == "waiting_approval"
    assert len(search.queries) == 1
    approval = db_session.scalars(select(Approval).where(Approval.run_id == run.id)).one()
    approvals.decide(
        db_session, approval, "approve", "Numbers checked", approval.payload_hash, actor=admin
    )

    second = Checkpoints(test_database_url)  # "after a restart"
    run_pipeline(
        run.id,
        resume=True,
        session_scope=scope,
        checkpointer=second.saver(),
        connectors=connectors,
        settings=settings,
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
