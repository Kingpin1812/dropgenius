"""Products. Callers commit."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dropshop.models import Product
from dropshop.schemas import ProductIn


class DuplicateSku(Exception):
    def __init__(self, existing_id: uuid.UUID) -> None:
        super().__init__("A product with this SKU already exists")
        self.existing_id = existing_id


def _existing_id(db: Session, sku: str, *, other_than: uuid.UUID | None = None) -> uuid.UUID | None:
    query = select(Product.id).where(Product.sku == sku)
    if other_than is not None:
        query = query.where(Product.id != other_than)
    return db.scalars(query).first()


def _flush(db: Session, sku: str, *, product_id: uuid.UUID) -> None:
    """Flush in a savepoint; a unique-SKU race still becomes DuplicateSku."""
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        if "uq_products_sku" not in str(exc.orig):
            raise
        existing = _existing_id(db, sku, other_than=product_id)
        raise DuplicateSku(existing or product_id) from None


def create_product(db: Session, data: ProductIn, *, source: str) -> Product:
    existing = _existing_id(db, data.sku)
    if existing is not None:
        raise DuplicateSku(existing)
    product = Product(**data.model_dump(), source=source)
    db.add(product)
    _flush(db, data.sku, product_id=product.id)
    return product


def update_product(db: Session, product: Product, data: ProductIn) -> Product:
    existing = _existing_id(db, data.sku, other_than=product.id)
    if existing is not None:
        raise DuplicateSku(existing)
    for field, value in data.model_dump().items():
        setattr(product, field, value)
    _flush(db, data.sku, product_id=product.id)
    db.refresh(product)
    return product


def get_product(db: Session, product_id: uuid.UUID) -> Product | None:
    return db.get(Product, product_id)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_products(
    db: Session, *, status: str | None, q: str | None, limit: int, offset: int
) -> list[Product]:
    query = select(Product).order_by(Product.created_at.desc(), Product.id.desc())
    if status:
        query = query.where(Product.status == status)
    if q:
        pattern = f"%{_escape_like(q)}%"
        query = query.where(
            or_(Product.name.ilike(pattern, escape="\\"), Product.sku.ilike(pattern, escape="\\"))
        )
    return list(db.scalars(query.limit(limit).offset(offset)))


def delete_product(db: Session, product: Product) -> None:
    db.delete(product)
    db.flush()
