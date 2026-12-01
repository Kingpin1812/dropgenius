"""The supervised product pipeline (LangGraph).

  load_product -> gather_leads -> require_offer -> validate
     -> rejected: finish
     -> otherwise: request_approval -> await_approval (interrupt) -> execute_approved -> finish

Rules (CLAUDE.md §6, §7):
- Typed state; small single-purpose nodes; no AI in any node.
- Business records stay in PostgreSQL; this state only says where the workflow is.
- The approval gate cannot be bypassed: `execute_approved` ignores the value the run was
  resumed with, re-reads the approval from the database, waits again while it is still
  pending, rebuilds the payload from current data and executes only if the approval is
  `approved` and the hash still matches; execution is claimed once.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Approval, Product, ProductValidation, SupplierOffer, User, WorkflowRun
from app.observability.spans import agent_span, finish_agent, finish_tool, tool_span, traced_node
from app.research.service import ResearchConnectors, SessionScope
from app.services import validation as validation_service
from app.services.audit import record_audit
from app.validation.risk import quote_is_current
from app.workflows import approvals

ACTION = "mark_ready_for_listing"
MAX_OFFER_WAITS = 3
LEADS_LIMIT = 10
STALE = approvals.STALE


class PipelineState(TypedDict, total=False):
    run_id: str
    product_id: str
    selling_price: str
    actor_id: str
    product_name: str
    lead_status: str
    lead_count: int
    lead_urls: list[str]
    has_offer: bool
    offer_waits: int
    validation_id: str
    recommendation: str
    approval_id: str
    outcome: str
    error: str


def _latest_validation(db: Session, product_id: uuid.UUID) -> ProductValidation | None:
    return db.scalars(
        select(ProductValidation)
        .where(ProductValidation.product_id == product_id)
        .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
    ).first()


def build_payload(db: Session, product_id: uuid.UUID, *, now: datetime) -> dict[str, Any] | None:
    """The exact action a human approves: the product's latest validation plus the live
    facts it depends on (current settings version, supplier verification, quote still
    current, product status and admin decision). Any change to these gives a different
    hash, so an approval never covers details that changed after it was requested."""
    product = db.get(Product, product_id)
    latest = _latest_validation(db, product_id)
    preferred = validation_service.preferred_offer(db, product_id)
    settings_now = validation_service.current_assumptions(db)
    if product is None or latest is None:
        return None
    offer = db.get(SupplierOffer, latest.offer_id)
    return {
        "action": ACTION,
        "product_id": str(product.id),
        "product_name": product.name,
        "validation_id": str(latest.id),
        "assumptions_id": str(latest.assumptions_id),
        "current_assumptions_id": str(settings_now.id) if settings_now else None,
        "offer_id": str(latest.offer_id),
        "preferred_offer_id": str(preferred.id) if preferred else None,
        "supplier_name": offer.supplier.name if offer else None,
        "supplier_verification": offer.supplier.verification_status if offer else None,
        "quote_current": bool(offer)
        and quote_is_current(
            offer.quoted_at if offer else None, offer.expires_at if offer else None, now
        ),
        "product_status": product.status,
        "decided_by_admin": product.decided_by_admin,
        "selling_price": str(latest.selling_price),
        "currency": latest.inputs.get("store_currency"),
        "landed_cost": latest.results.get("landed_cost"),
        "contribution": latest.results.get("contribution"),
        "contribution_rate": latest.results.get("contribution_rate"),
        "break_even_price": latest.results.get("break_even_price"),
        "recommendation": latest.recommendation,
        "reasons": list(latest.reasons),
    }


def build_pipeline(
    *,
    checkpointer: Any,
    session_scope: SessionScope,
    connectors: ResearchConnectors,
    settings: Settings,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Any:
    """Compile the graph. Services are closed over (never stored in checkpoints)."""

    def load_product(state: PipelineState) -> PipelineState:
        with session_scope() as db:
            product = db.get(Product, uuid.UUID(state["product_id"]))
            if product is None:
                return {"outcome": "failed", "error": "Product not found"}
            return {"product_name": product.name}

    def gather_leads(state: PipelineState) -> PipelineState:
        """The supplier discovery agent: one search tool call (traced as agent -> tool)."""
        search = connectors.searxng
        query = f"{state['product_name']} supplier wholesale"
        with agent_span("supplier_discovery") as agent:
            with tool_span("searxng.search", search.name) as tool:
                try:
                    result = search.search(
                        query, geo=settings.research_default_geo, limit=LEADS_LIMIT
                    )
                except (ConnectionError, TimeoutError):
                    raise  # temporary: the node's RetryPolicy tries again (bounded)
                except Exception:  # noqa: BLE001 - a broken source must not sink the run
                    finish_tool(tool, "error")
                    finish_agent(agent, "supplier_discovery", ok=False)
                    return {"lead_status": "error", "lead_count": 0, "lead_urls": []}
                finish_tool(tool, result.status)
            finish_agent(agent, "supplier_discovery", ok=result.status in ("success", "partial"))
        return {
            "lead_status": result.status,
            "lead_count": len(result.items),
            "lead_urls": [item.url for item in result.items[:5]],
        }

    def require_offer(state: PipelineState) -> PipelineState:
        with session_scope() as db:
            offer = validation_service.preferred_offer(db, uuid.UUID(state["product_id"]))
        if offer is not None:
            return {"has_offer": True}
        waits = state.get("offer_waits", 0)
        if waits >= MAX_OFFER_WAITS:
            return {
                "outcome": "failed",
                "error": f"No preferred offer after {MAX_OFFER_WAITS} tries",
            }
        interrupt(
            {
                "waiting_for": "preferred_offer",
                "message": "Mark a preferred supplier offer for this product, then press Continue.",
            }
        )
        return {"offer_waits": waits + 1, "has_offer": False}

    def validate(state: PipelineState) -> PipelineState:
        with session_scope() as db:
            product = db.get(Product, uuid.UUID(state["product_id"]))
            actor = db.get(User, uuid.UUID(state["actor_id"]))
            if product is None or actor is None:
                return {"outcome": "failed", "error": "Product or user no longer exists"}
            try:
                v = validation_service.validate_product(
                    db,
                    product,
                    Decimal(state["selling_price"]),
                    actor=actor,
                    request_id=None,
                    now=clock(),
                )
            except validation_service.NoAssumptions:
                return {"outcome": "failed", "error": "Save pricing settings first"}
            except validation_service.NoPreferredOffer:
                return {"has_offer": False}
            db.commit()
            return {"validation_id": str(v.id), "recommendation": v.recommendation}

    def finish_rejected(state: PipelineState) -> PipelineState:
        return {"outcome": "rejected"}

    def request_approval(state: PipelineState) -> PipelineState:
        """Create (or reuse) the pending approval. Separate from waiting: a node that pauses
        loses its return value, and the approval id must be in the saved state."""
        with session_scope() as db:
            run = db.get(WorkflowRun, uuid.UUID(state["run_id"]))
            actor = db.get(User, uuid.UUID(state["actor_id"]))
            payload = build_payload(db, uuid.UUID(state["product_id"]), now=clock())
            if run is None or payload is None:
                return {"outcome": "failed", "error": "Nothing to approve"}
            approval = approvals.request_approval(db, run, ACTION, payload, actor=actor)
            db.commit()
            return {"approval_id": str(approval.id)}

    def await_approval(state: PipelineState) -> PipelineState:
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            digest = approval.payload_hash if approval else ""
        interrupt(
            {"waiting_for": "approval", "approval_id": state["approval_id"], "payload_hash": digest}
        )
        return {}

    def execute_approved(state: PipelineState) -> PipelineState:
        # The resume value is deliberately ignored: only the database decides.
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            if approval is None:
                return {"outcome": "failed", "error": "Approval missing"}
            status, digest = approval.status, approval.payload_hash
        if status == "pending":
            # Resumed without a decision: wait again; nothing happens.
            interrupt(
                {
                    "waiting_for": "approval",
                    "approval_id": state["approval_id"],
                    "payload_hash": digest,
                }
            )
            return {}
        if status == "rejected":
            return {"outcome": "rejected_by_admin"}
        if status == "stale":
            return {"outcome": "stale", "error": STALE}
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            assert approval is not None  # noqa: S101 - read a moment ago in this run
            current = build_payload(db, uuid.UUID(state["product_id"]), now=clock())
            if current is None or approvals.payload_hash(current) != approval.payload_hash:
                marked = approvals.mark_stale(db, approval, actor=None)
                db.commit()
                if marked or approval.executed_at is None:
                    return {"outcome": "stale", "error": STALE}
                return {"outcome": "ready_for_listing"}  # executed meanwhile: no repeat
            if not approvals.claim_execution(db, approval):
                db.commit()
                return {"outcome": "ready_for_listing"}  # already executed once: no repeat
            product = db.get(Product, uuid.UUID(state["product_id"]))
            if product is not None:
                product.status = "approved"
                product.ready_for_listing_at = approval.executed_at
                product.ready_approval_id = approval.id
            approval.outcome = "Product marked ready for listing"
            record_audit(
                db,
                action="product.ready_for_listing",
                actor_user_id=approval.decided_by_id,
                request_id=None,
                entity_type="product",
                entity_id=state["product_id"],
                details={"approval_id": str(approval.id), "payload_hash": approval.payload_hash},
            )
            db.commit()
        return {"outcome": "ready_for_listing"}

    def after_load(state: PipelineState) -> str:
        return END if state.get("error") else "gather_leads"

    def after_offer(state: PipelineState) -> str:
        if state.get("error"):
            return END
        return "validate" if state.get("has_offer") else "require_offer"

    def after_validate(state: PipelineState) -> str:
        if state.get("error"):
            return END
        if not state.get("validation_id"):
            return "require_offer"  # the preferred offer disappeared meanwhile
        return (
            "finish_rejected" if state.get("recommendation") == "rejected" else "request_approval"
        )

    def after_request(state: PipelineState) -> str:
        return END if state.get("error") else "await_approval"

    def after_execute(state: PipelineState) -> str:
        return END if state.get("outcome") else "execute_approved"

    builder = StateGraph(PipelineState)
    # Every node is a `graph.node <name>` span (Phase 8); behaviour is unchanged.
    builder.add_node("load_product", traced_node("load_product", load_product))
    builder.add_node(
        "gather_leads",
        traced_node("gather_leads", gather_leads),
        retry_policy=RetryPolicy(
            max_attempts=3, initial_interval=0.2, retry_on=(ConnectionError, TimeoutError)
        ),
    )
    builder.add_node("require_offer", traced_node("require_offer", require_offer))
    builder.add_node("validate", traced_node("validate", validate))
    builder.add_node("finish_rejected", traced_node("finish_rejected", finish_rejected))
    builder.add_node("request_approval", traced_node("request_approval", request_approval))
    builder.add_node("await_approval", traced_node("await_approval", await_approval))
    builder.add_node("execute_approved", traced_node("execute_approved", execute_approved))
    builder.add_edge(START, "load_product")
    builder.add_conditional_edges("load_product", after_load)
    builder.add_edge("gather_leads", "require_offer")
    builder.add_conditional_edges("require_offer", after_offer)
    builder.add_conditional_edges("validate", after_validate)
    builder.add_edge("finish_rejected", END)
    builder.add_conditional_edges("request_approval", after_request)
    builder.add_edge("await_approval", "execute_approved")
    builder.add_conditional_edges("execute_approved", after_execute)
    return builder.compile(checkpointer=checkpointer)
