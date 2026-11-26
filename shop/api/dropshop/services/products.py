"""Products. Callers commit."""

import uuid
from collections.abc import Callable

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dropshop.models import Product
from dropshop.schemas import IntegrationProductIn, ProductIn


class DuplicateSku(Exception):
    def __init__(self, existing_id: uuid.UUID) -> None:
        super().__init__("A product with this SKU already exists")
        self.existing_id = existing_id


class StaleProduct(Exception):
    """The product changed since the caller loaded it."""


def _existing_id(db: Session, sku: str, *, other_than: uuid.UUID | None = None) -> uuid.UUID | None:
    query = select(Product.id).where(Product.sku == sku)
    if other_than is not None:
        query = query.where(Product.id != other_than)
    return db.scalars(query).first()


def _write(db: Session, change: Callable[[], None], sku: str, *, product_id: uuid.UUID) -> None:
    """Apply the change and flush inside a savepoint. If another transaction took the SKU
    meanwhile, the savepoint is rolled back (the session stays usable) and the existing
    product is reported as DuplicateSku."""
    try:
        with db.begin_nested():
            change()
            db.flush()
    except IntegrityError as exc:
        if "uq_products_sku" not in str(exc.orig):
            raise
        existing = _existing_id(db, sku, other_than=product_id)
        raise DuplicateSku(existing or product_id) from None


def create_product(db: Session, data: ProductIn | IntegrationProductIn, *, source: str) -> Product:
    """Integration input has no status, so its products are always drafts."""
    existing = _existing_id(db, data.sku)
    if existing is not None:
        raise DuplicateSku(existing)
    product = Product(**data.model_dump(), source=source)
    _write(db, lambda: db.add(product), data.sku, product_id=product.id)
    return product


def update_product(
    db: Session, product: Product, data: ProductIn | IntegrationProductIn, *, expected_version: int
) -> Product:
    """Full replace, refused (StaleProduct) when the product changed since it was loaded."""
    if product.version != expected_version:
        raise StaleProduct
    existing = _existing_id(db, data.sku, other_than=product.id)
    if existing is not None:
        raise DuplicateSku(existing)
    values = data.model_dump(exclude={"version"})

    def change() -> None:
        for field, value in values.items():
            setattr(product, field, value)

    _write(db, change, data.sku, product_id=product.id)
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
