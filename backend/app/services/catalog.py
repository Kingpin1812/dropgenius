"""Core catalog records: products and suppliers.

Creation is audited in the same transaction. Callers commit.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, Supplier, User
from app.schemas.catalog import ProductCreate, SupplierCreate, VerificationChange
from app.services.audit import record_audit


def create_product(
    db: Session, *, data: ProductCreate, actor: User, request_id: str | None
) -> Product:
    product = Product(
        name=data.name,
        category=data.category,
        description=data.description,
        created_by_id=actor.id,
    )
    db.add(product)
    db.flush()
    db.refresh(product)  # load server defaults (status, timestamps)
    record_audit(
        db,
        action="product.created",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="product",
        entity_id=str(product.id),
    )
    return product


def list_products(db: Session, *, limit: int, offset: int) -> list[Product]:
    return list(
        db.scalars(
            select(Product)
            .order_by(Product.created_at.desc(), Product.id)
            .limit(limit)
            .offset(offset)
        )
    )


def get_product(db: Session, product_id: uuid.UUID) -> Product | None:
    return db.get(Product, product_id)


def create_supplier(
    db: Session, *, data: SupplierCreate, actor: User, request_id: str | None
) -> Supplier:
    supplier = Supplier(
        name=data.name,
        website=str(data.website) if data.website is not None else None,
        country=data.country,
        created_by_id=actor.id,
    )
    db.add(supplier)
    db.flush()
    db.refresh(supplier)
    record_audit(
        db,
        action="supplier.created",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="supplier",
        entity_id=str(supplier.id),
    )
    return supplier


def list_suppliers(db: Session, *, limit: int, offset: int) -> list[Supplier]:
    return list(
        db.scalars(
            select(Supplier)
            .order_by(Supplier.created_at.desc(), Supplier.id)
            .limit(limit)
            .offset(offset)
        )
    )


def get_supplier(db: Session, supplier_id: uuid.UUID) -> Supplier | None:
    return db.get(Supplier, supplier_id)


def set_supplier_verification(
    db: Session,
    supplier: Supplier,
    change: VerificationChange,
    *,
    actor: User,
    request_id: str | None,
) -> Supplier:
    """The only way a supplier's verification status changes: an admin decision with a
    reason, audited with the old and new status (caller commits)."""
    old = supplier.verification_status
    supplier.verification_status = change.status
    db.flush()
    db.refresh(supplier)
    record_audit(
        db,
        action="supplier.verification_changed",
        actor_user_id=actor.id,
        request_id=request_id,
        entity_type="supplier",
        entity_id=str(supplier.id),
        details={"old": old, "new": change.status, "reason": change.reason},
    )
    return supplier
