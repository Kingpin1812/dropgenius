"""Listing drafts. Callers commit."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Listing, Product, ProductValidation, User, WorkflowRun
from app.schemas.listings import ListingIn, ListingSuggestion
from app.services.audit import record_audit

EDITABLE = ("draft", "failed", "dry_run")
ACTIVE_RUN = ("running", "waiting_input", "waiting_approval")


class ListingLocked(Exception):
    """Waiting for approval or already in the store: it cannot change now."""


class SkuTaken(Exception):
    pass


def has_active_run(db: Session, product_id: object) -> bool:
    """Any workflow (product pipeline or publish) still active for this product."""
    return (
        db.scalars(
            select(WorkflowRun.id).where(
                WorkflowRun.product_id == product_id, WorkflowRun.status.in_(ACTIVE_RUN)
            )
        ).first()
        is not None
    )


def release_if_stuck(db: Session, product: Product) -> None:
    """A listing waiting for approval whose run is gone (failed, or the server restarted)
    goes back to draft, so it can be edited and published again (caller commits)."""
    listing = get_listing(db, product)
    if listing is not None and listing.status == "pending_approval":
        if not has_active_run(db, product.id):
            listing.status = "draft"
            db.flush()


def get_listing(db: Session, product: Product) -> Listing | None:
    return db.scalars(select(Listing).where(Listing.product_id == product.id)).first()


def suggestion(db: Session, product: Product) -> ListingSuggestion:
    latest = db.scalars(
        select(ProductValidation.selling_price)
        .where(ProductValidation.product_id == product.id)
        .order_by(ProductValidation.created_at.desc(), ProductValidation.id.desc())
    ).first()
    return ListingSuggestion(
        sku="DG-" + product.id.hex[:8].upper(),
        title=product.name,
        description=product.description or "",
        price=latest,
        stock=0,
        image_url=None,
    )


def save_draft(
    db: Session, product: Product, data: ListingIn, *, actor: User, request_id: str | None
) -> Listing:
    """Create or edit the product's listing. A failed or dry-run listing goes back to draft."""
    listing = get_listing(db, product)
    if listing is not None and listing.status not in EDITABLE:
        raise ListingLocked
    clash = db.scalars(
        select(Listing.id).where(Listing.sku == data.sku, Listing.product_id != product.id)
    ).first()
    if clash is not None:
        raise SkuTaken
    if listing is None:
        listing = Listing(product_id=product.id)
        db.add(listing)
    for field, value in data.model_dump().items():
        setattr(listing, field, value)
    listing.status, listing.error, listing.updated_by_id = "draft", None, actor.id
    db.flush()
    db.refresh(listing)
    record_audit(
        db,
        action="listing.saved",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
        details={
            "listing_id": str(listing.id),
            "sku": listing.sku,
            "price": f"{listing.price:.2f}",
        },
    )
    return listing
