"""publish_listing: put an approved listing into the store, as a draft there.

request_approval -> await_approval (a human decides) -> execute.

Execution re-checks everything first (Phase 6 rules): the approval must be approved and
match a payload rebuilt from the database (listing fields, product readiness, store and
writes mode), and the product must still be ready for listing. It runs once. With writes
off (the default) it is recorded as a dry run and the store is never called.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Approval, Listing, Product, ProductValidation, User, WorkflowRun
from app.observability.spans import mark_error, tool_span, traced_node
from app.research.service import SessionScope
from app.services import validation as validation_service
from app.services.audit import record_audit
from app.stores import writes_mode
from app.stores.base import ListingPayload, StoreAdapter, StoreError, StoreUncertain
from app.workflows import approvals

KIND = "publish_listing"
ACTION = "publish_listing"
NOT_READY = "The product is no longer ready for listing"
NOT_CONNECTED = "DropShop is not connected"


class ListingState(TypedDict, total=False):
    run_id: str
    product_id: str
    actor_id: str
    approval_id: str
    outcome: str
    error: str


def _listing(db: Session, product_id: uuid.UUID) -> Listing | None:
    return db.scalars(select(Listing).where(Listing.product_id == product_id)).first()


def build_listing_payload(
    db: Session, product_id: uuid.UUID, *, settings: Settings
) -> dict[str, Any] | None:
    """Exactly what the admin approves. A change to any of these after the request (an
    edited listing, readiness undone, writes switched on) makes the approval stale."""
    product = db.get(Product, product_id)
    listing = _listing(db, product_id)
    if product is None or listing is None:
        return None
    settings_now = validation_service.current_assumptions(db)
    latest = db.scalars(
        select(ProductValidation)
        .where(ProductValidation.product_id == product_id)
        .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
    ).first()
    return {
        "action": ACTION,
        "product_id": str(product.id),
        "product_name": product.name,
        "ready_for_listing": product.ready_for_listing_at is not None,
        "ready_approval_id": str(product.ready_approval_id) if product.ready_approval_id else None,
        "listing_id": str(listing.id),
        "sku": listing.sku,
        "title": listing.title,
        "description": listing.description,
        "price": f"{listing.price:.2f}",
        "stock": listing.stock,
        "image_url": listing.image_url,
        "currency": settings_now.currency if settings_now else "INR",
        # For the approver: what the costs-and-margin calculation said.
        "validated_price": f"{latest.selling_price:.2f}" if latest else None,
        "contribution": latest.results.get("contribution") if latest else None,
        "store": "dropshop",
        "writes": writes_mode(settings),
    }


def build_listing_graph(
    *,
    checkpointer: Any,
    session_scope: SessionScope,
    settings: Settings,
    store: StoreAdapter | None,
) -> Any:
    def audit(
        db: Session, action: str, product_id: str, actor: uuid.UUID | None, **details: Any
    ) -> None:
        record_audit(
            db,
            action=action,
            actor_user_id=actor,
            request_id=None,
            entity_type="product",
            entity_id=product_id,
            details=details,
        )

    def back_to_draft(db: Session, product_id: str) -> None:
        listing = _listing(db, uuid.UUID(product_id))
        if listing is not None and listing.status == "pending_approval":
            listing.status = "draft"

    def request_approval(state: ListingState) -> ListingState:
        with session_scope() as db:
            run = db.get(WorkflowRun, uuid.UUID(state["run_id"]))
            actor = db.get(User, uuid.UUID(state["actor_id"]))
            payload = build_listing_payload(db, uuid.UUID(state["product_id"]), settings=settings)
            if run is None or payload is None:
                back_to_draft(db, state["product_id"])
                db.commit()
                return {"outcome": "failed", "error": "Nothing to publish"}
            approval = approvals.request_approval(db, run, ACTION, payload, actor=actor)
            db.commit()
            return {"approval_id": str(approval.id)}

    def await_approval(state: ListingState) -> ListingState:
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            digest = approval.payload_hash if approval else ""
        interrupt(
            {"waiting_for": "approval", "approval_id": state["approval_id"], "payload_hash": digest}
        )
        return {}

    def execute(state: ListingState) -> ListingState:
        # The resume value is ignored: only the database decides.
        product_id = uuid.UUID(state["product_id"])
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            if approval is None:
                return {"outcome": "failed", "error": "Approval missing"}
            status, digest = approval.status, approval.payload_hash
        if status == "pending":
            interrupt(
                {
                    "waiting_for": "approval",
                    "approval_id": state["approval_id"],
                    "payload_hash": digest,
                }
            )
            return {}
        with session_scope() as db:
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            assert approval is not None  # noqa: S101 - read a moment ago in this run
            if approval.status == "rejected":
                back_to_draft(db, state["product_id"])
                db.commit()
                return {"outcome": "rejected_by_admin"}
            if approval.status == "stale":
                back_to_draft(db, state["product_id"])
                db.commit()
                return {"outcome": "stale", "error": approvals.STALE}
            product = db.get(Product, product_id)
            if product is None or product.ready_for_listing_at is None:
                approvals.mark_stale(db, approval, actor=None)
                back_to_draft(db, state["product_id"])
                db.commit()
                return {"outcome": "not_ready", "error": NOT_READY}
            current = build_listing_payload(db, product_id, settings=settings)
            if current is None or approvals.payload_hash(current) != approval.payload_hash:
                approvals.mark_stale(db, approval, actor=None)
                back_to_draft(db, state["product_id"])
                db.commit()
                return {"outcome": "stale", "error": approvals.STALE}
            if not approvals.claim_execution(db, approval):
                db.commit()
                return {"outcome": "listed"}  # already executed once: never twice
            listing = _listing(db, product_id)
            assert listing is not None  # noqa: S101 - part of the payload just checked
            if current["writes"] != "live":
                listing.status = "dry_run"
                approval.outcome = "Dry run: DropShop was not called"
                audit(
                    db,
                    "listing.dry_run",
                    state["product_id"],
                    approval.decided_by_id,
                    listing_id=str(listing.id),
                    sku=listing.sku,
                )
                db.commit()
                return {"outcome": "dry_run"}
            payload = ListingPayload(
                sku=listing.sku,
                name=listing.title,
                description=listing.description,
                price=listing.price,
                stock=listing.stock,
                image_url=listing.image_url,
            )
            decided_by = approval.decided_by_id
            db.commit()  # the execution claim is kept even if the store call fails
        try:
            if store is None:
                raise StoreError(NOT_CONNECTED)
            with tool_span("dropshop.create_draft", "dropshop") as tool:
                try:
                    made, existed = store.create_draft(payload)
                except StoreError as exc:
                    tool.set_attribute("tool.status", "error")
                    mark_error(tool, f"Store error ({type(exc).__name__})")
                    raise
                tool.set_attribute("tool.status", "existing" if existed else "created")
        except StoreError as exc:
            with session_scope() as db:
                listing = _listing(db, product_id)
                approval = db.get(Approval, uuid.UUID(state["approval_id"]))
                if listing is not None:
                    listing.status, listing.error = "failed", exc.message[:300]
                if approval is not None:
                    # A request that may have arrived is never called "not sent".
                    prefix = "Unknown" if isinstance(exc, StoreUncertain) else "Not sent"
                    approval.outcome = f"{prefix}: {exc.message}"[:200]
                audit(
                    db,
                    "listing.publish_failed",
                    state["product_id"],
                    decided_by,
                    sku=payload.sku,
                    error=exc.message,
                )
                db.commit()
            return {"outcome": "store_error", "error": exc.message}
        with session_scope() as db:
            listing = _listing(db, product_id)
            approval = db.get(Approval, uuid.UUID(state["approval_id"]))
            assert listing is not None and approval is not None  # noqa: S101
            listing.status, listing.error = "published", None
            listing.store_name, listing.store_product_id = store.name, made.id
            listing.published_at = datetime.now(UTC)
            approval.outcome = (
                "Already in DropShop (same SKU): linked"
                if existed
                else "Created in DropShop as a draft"
            )
            audit(
                db,
                "listing.published",
                state["product_id"],
                decided_by,
                sku=made.sku,
                store="dropshop",
                store_product_id=made.id,
                already=existed,
            )
            db.commit()
        return {"outcome": "already_in_store" if existed else "listed"}

    def after_request(state: ListingState) -> str:
        return END if state.get("outcome") else "await_approval"

    def after_execute(state: ListingState) -> str:
        return END if state.get("outcome") else "execute"

    builder = StateGraph(ListingState)
    builder.add_node("request_approval", traced_node("request_approval", request_approval))
    builder.add_node("await_approval", traced_node("await_approval", await_approval))
    builder.add_node("execute", traced_node("execute", execute))
    builder.add_edge(START, "request_approval")
    builder.add_conditional_edges("request_approval", after_request)
    builder.add_edge("await_approval", "execute")
    builder.add_conditional_edges("execute", after_execute)
    return builder.compile(checkpointer=checkpointer)
