"""Supplier offers: record, list. Callers commit; every write is audited in the same
transaction. Verification status is never touched here (FR-03)."""

import uuid
from typing import Literal

from sqlalchemy import func, select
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
    """Reuse a supplier with the same name (case-insensitive), else create one as
    `unverified`. Matching is by name only: two different companies with one name must
    be told apart by hand."""
    existing = db.scalars(
        select(Supplier)
        .where(func.lower(Supplier.name) == data.name.lower())
        .order_by(Supplier.created_at, Supplier.id)
    ).first()
    if existing is not None:
        return existing
    return catalog.create_supplier(db, data=data, actor=actor, request_id=request_id)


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
