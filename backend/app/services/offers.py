"""Supplier offers: record, list. Callers commit; every write is audited in the same
transaction. Verification status is never touched here (FR-03)."""

import uuid
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Product, Supplier, SupplierOffer, User
from app.schemas.catalog import SupplierCreate
from app.schemas.offers import OfferCreate
from app.services import catalog
from app.services.audit import record_audit


class SupplierNotFound(Exception):
    pass


def find_or_create_supplier(
    db: Session, data: SupplierCreate, *, actor: User, request_id: str | None
) -> Supplier:
    """Reuse a supplier with the same name (case-insensitive) unless the website or country
    given contradicts the stored one; otherwise create a new, `unverified` supplier.

    The contradiction check stops a different company that shares a name from inheriting
    another supplier's verification. A name alone still matches (documented limitation).
    """
    candidates = db.scalars(
        select(Supplier)
        .where(func.lower(Supplier.name) == data.name.lower())
        .order_by(Supplier.created_at, Supplier.id)
    ).all()
    website = _norm_url(str(data.website)) if data.website is not None else None
    for existing in candidates:
        if website and existing.website and _norm_url(existing.website) != website:
            continue
        if data.country and existing.country and existing.country.upper() != data.country.upper():
            continue
        return existing
    return catalog.create_supplier(db, data=data, actor=actor, request_id=request_id)


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def create_offer(
    db: Session,
    product: Product,
    data: OfferCreate,
    *,
    source: Literal["manual", "csv"],
    actor: User,
    request_id: str | None,
    audit: bool = True,
) -> SupplierOffer:
    """Store one offer. Raises SupplierNotFound for an unknown `supplier_id`.
    `audit=False` when the caller records one event for a whole batch (CSV import)."""
    # OfferCreate guarantees exactly one of supplier_id / supplier.
    if data.supplier is not None:
        supplier = find_or_create_supplier(db, data.supplier, actor=actor, request_id=request_id)
    else:
        found = db.get(Supplier, data.supplier_id) if data.supplier_id is not None else None
        if found is None:
            raise SupplierNotFound
        supplier = found

    fields = data.model_dump(exclude={"supplier_id", "supplier", "source_url"})
    offer = SupplierOffer(
        product_id=product.id,
        supplier_id=supplier.id,
        source=source,
        source_url=str(data.source_url) if data.source_url is not None else None,
        created_by_id=actor.id,
        **fields,
    )
    db.add(offer)
    db.flush()
    db.refresh(offer)
    if not audit:
        return offer
    record_audit(
        db,
        action="offer.created",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="supplier_offer",
        entity_id=str(offer.id),
        details={"product_id": str(product.id), "supplier_id": str(supplier.id), "source": source},
    )
    return offer


def list_offers(db: Session, product_id: uuid.UUID) -> list[SupplierOffer]:
    return list(
        db.scalars(
            select(SupplierOffer)
            .where(SupplierOffer.product_id == product_id)
            .order_by(SupplierOffer.created_at, SupplierOffer.id)
        )
    )


def _clear_other_preferred(db: Session, offer: SupplierOffer) -> uuid.UUID | None:
    """Unset the flag on the product's other offers; return the one that had it."""
    previous = db.scalars(
        select(SupplierOffer.id).where(
            SupplierOffer.product_id == offer.product_id,
            SupplierOffer.is_preferred,
            SupplierOffer.id != offer.id,
        )
    ).first()
    db.execute(
        update(SupplierOffer)
        .where(SupplierOffer.product_id == offer.product_id, SupplierOffer.id != offer.id)
        .values(is_preferred=False)
        .execution_options(synchronize_session=False)
    )
    return previous


def prefer_offer(
    db: Session, offer: SupplierOffer, *, actor: User, request_id: str | None
) -> SupplierOffer:
    """Make this the product's preferred offer (caller commits).

    The product row is locked first, so two people choosing different offers at the same
    moment are served one after the other: the later choice wins, nobody gets an error,
    and the partial unique index guarantees at most one preferred offer.
    """
    # Without this lock, two requests each clear the *other* offer's row first, then each
    # wait for the row the other holds: a deadlock, and one user gets an error.
    db.execute(select(Product.id).where(Product.id == offer.product_id).with_for_update())
    previous = _clear_other_preferred(db, offer)
    # Explicit UPDATE, not `offer.is_preferred = True`: if this request loaded the offer
    # while it was still preferred, the ORM would see "no change" and skip the write,
    # leaving the product with no preferred offer after another request cleared it.
    db.execute(
        update(SupplierOffer)
        .where(SupplierOffer.id == offer.id)
        .values(is_preferred=True)
        .execution_options(synchronize_session=False)
    )
    db.refresh(offer)
    record_audit(
        db,
        action="offer.preferred",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="supplier_offer",
        entity_id=str(offer.id),
        details={"previous_offer_id": str(previous) if previous else None},
    )
    return offer
