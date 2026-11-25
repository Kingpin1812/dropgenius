"""The product pipeline graph (LangGraph), with an in-memory checkpointer and the
rollback DB session. The Postgres checkpointer and the API are tested in Task 3/4."""

import uuid
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    Approval,
    PricingAssumptions,
    Product,
    Supplier,
    SupplierOffer,
    User,
    WorkflowRun,
)
from app.research.service import ResearchConnectors
from app.workflows import approvals
from app.workflows.pipeline import build_pipeline
from tests.conftest import MakeUser
from tests.integration.test_research_api import FakeSearch, trends

pytestmark = pytest.mark.integration

NOW = datetime.now(UTC)


@pytest.fixture
def actor(make_user: MakeUser) -> User:
    return make_user(role="admin", email="boss@example.com")


@pytest.fixture
def world(db_session: Session, actor: User) -> dict[str, Any]:
    """Fixture A: verified supplier, preferred fresh INR offer, store settings saved."""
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
        quoted_at=NOW - timedelta(days=2),
        is_preferred=True,
    )
    settings_row = PricingAssumptions(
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
    )
    db_session.add_all([offer, settings_row])
    db_session.flush()
    run = WorkflowRun(kind="product_pipeline", product_id=product.id, status="running")
    db_session.add(run)
    db_session.flush()
    return {"product": product, "supplier": supplier, "offer": offer, "run": run}


def graph_for(db_session: Session, search: Any = None) -> Any:
    connectors = ResearchConnectors(
        trends=trends(), searxng=search or FakeSearch("searxng"), youtube=FakeSearch("youtube")
    )
    return build_pipeline(
        checkpointer=InMemorySaver(),
        session_scope=lambda: nullcontext(db_session),
        connectors=connectors,
        settings=Settings(_env_file=None, app_env="test"),  # type: ignore[call-arg]
    )


def start(graph: Any, world: dict[str, Any], actor: User, price: str = "999.00") -> Any:
    cfg = {"configurable": {"thread_id": str(world["run"].id)}}
    state = {
        "run_id": str(world["run"].id),
        "product_id": str(world["product"].id),
        "selling_price": price,
        "actor_id": str(actor.id),
    }
    return graph.invoke(state, cfg), cfg


def waiting_for(result: Any) -> str | None:
    pending = result.get("__interrupt__") or []
    return pending[0].value["waiting_for"] if pending else None


def test_happy_path_stops_at_approval_with_a_pending_approval(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    result, _ = start(graph, world, actor)
    assert waiting_for(result) == "approval"
    assert result["recommendation"] == "approved"
    assert result["lead_status"] == "success" and result["lead_count"] == 1
    approval = db_session.get(Approval, uuid.UUID(result["approval_id"]))
    assert approval is not None and approval.status == "pending"
    assert approval.payload["contribution"] == "251.31"
    assert approval.payload["offer_id"] == str(world["offer"].id)
    db_session.refresh(world["product"])
    assert world["product"].status == "approved"  # the recommendation, not yet "ready"


def test_approved_decision_executes_once(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    result, cfg = start(graph, world, actor)
    approval = db_session.get(Approval, uuid.UUID(result["approval_id"]))
    assert approval is not None
    approvals.decide(
        db_session, approval, "approve", "Numbers checked", approval.payload_hash, actor=actor
    )
    done = graph.invoke(Command(resume="any value"), cfg)
    assert waiting_for(done) is None
    assert done["outcome"] == "ready_for_listing"
    db_session.refresh(approval)
    assert approval.executed_at is not None
    assert approvals.claim_execution(db_session, approval) is False  # never twice


def test_resume_without_a_decision_keeps_waiting(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    _, cfg = start(graph, world, actor)
    # A caller tries to push the run on with a fake "approved" value: it is ignored.
    again = graph.invoke(Command(resume={"approved": True}), cfg)
    assert waiting_for(again) == "approval"
    assert "outcome" not in again


def test_rejected_decision_ends_without_executing(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    result, cfg = start(graph, world, actor)
    approval = db_session.get(Approval, uuid.UUID(result["approval_id"]))
    assert approval is not None
    approvals.decide(
        db_session, approval, "reject", "Not this season", approval.payload_hash, actor=actor
    )
    done = graph.invoke(Command(resume="continue"), cfg)
    assert done["outcome"] == "rejected_by_admin"
    db_session.refresh(approval)
    assert approval.executed_at is None


def test_change_after_approval_makes_it_stale(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    from app.services.validation import validate_product

    graph = graph_for(db_session)
    result, cfg = start(graph, world, actor)
    approval = db_session.get(Approval, uuid.UUID(result["approval_id"]))
    assert approval is not None
    approvals.decide(
        db_session, approval, "approve", "Numbers checked", approval.payload_hash, actor=actor
    )
    # Someone recalculates at another price after the approval: the approved numbers are stale.
    validate_product(
        db_session,
        world["product"],
        Decimal("899.00"),
        actor=actor,
        request_id=None,
        now=datetime.now(UTC) + timedelta(seconds=1),
    )
    done = graph.invoke(Command(resume="continue"), cfg)
    assert done["outcome"] == "stale"
    assert done["error"] == "Details changed after approval; approve again"
    db_session.refresh(approval)
    assert (approval.status, approval.executed_at) == ("stale", None)


def test_rejected_validation_ends_without_an_approval(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    result, _ = start(graph, world, actor, price="500.00")
    assert waiting_for(result) is None
    assert (result["recommendation"], result["outcome"]) == ("rejected", "rejected")
    assert db_session.scalars(select(Approval)).all() == []


def test_no_offer_waits_then_continues_after_one_is_added(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    world["offer"].is_preferred = False
    db_session.flush()
    graph = graph_for(db_session)
    result, cfg = start(graph, world, actor)
    assert waiting_for(result) == "preferred_offer"
    world["offer"].is_preferred = True
    db_session.flush()
    resumed = graph.invoke(Command(resume="continue"), cfg)
    assert waiting_for(resumed) == "approval"


def test_no_offer_gives_up_after_three_waits(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    world["offer"].is_preferred = False
    db_session.flush()
    graph = graph_for(db_session)
    result, cfg = start(graph, world, actor)
    for _ in range(3):
        assert waiting_for(result) == "preferred_offer"
        result = graph.invoke(Command(resume="continue"), cfg)
    assert waiting_for(result) is None
    assert (result["outcome"], result["error"]) == ("failed", "No preferred offer after 3 tries")


def test_search_unavailable_does_not_stop_the_run(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session, search=FakeSearch("searxng", status="unavailable"))
    result, _ = start(graph, world, actor)
    assert result["lead_status"] == "unavailable" and result["lead_count"] == 0
    assert waiting_for(result) == "approval"


def test_a_flaky_search_is_retried(db_session: Session, world: dict[str, Any], actor: User) -> None:
    class Flaky(FakeSearch):
        def __init__(self) -> None:
            super().__init__("searxng")
            self.calls = 0

        def search(self, query: str, *, geo: str, limit: int) -> Any:
            self.calls += 1
            if self.calls == 1:
                raise ConnectionError("temporary")
            return super().search(query, geo=geo, limit=limit)

    flaky = Flaky()
    result, _ = start(graph_for(db_session, search=flaky), world, actor)
    assert flaky.calls == 2
    assert result["lead_status"] == "success"


def test_unknown_product_fails_cleanly(
    db_session: Session, world: dict[str, Any], actor: User
) -> None:
    graph = graph_for(db_session)
    cfg = {"configurable": {"thread_id": str(world["run"].id)}}
    result = graph.invoke(
        {
            "run_id": str(world["run"].id),
            "product_id": str(uuid.uuid4()),
            "selling_price": "999.00",
            "actor_id": str(actor.id),
        },
        cfg,
    )
    assert (result["outcome"], result["error"]) == ("failed", "Product not found")
