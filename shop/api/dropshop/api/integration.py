"""Integration API for other apps (DropGenius), with an API key. It can read products and
create or update them; it can never delete, and new products default to draft."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select

from dropshop.api.admin_products import duplicate, found, product_out, stale
from dropshop.deps import DbSession, ReadKey, WriteKey
from dropshop.models import Product
from dropshop.schemas import IntegrationProductIn, IntegrationProductUpdate, ProductOut, Sku
from dropshop.services import products

router = APIRouter(prefix="/api/v1/integration", tags=["integration"])


class MeOut(BaseModel):
    name: str
    scope: str
    currency: str


@router.get("/me")
def me(key: ReadKey, request: Request) -> MeOut:
    """Check that a key works, and what it may do."""
    return MeOut(name=key.name, scope=key.scope, currency=request.app.state.settings.currency)


@router.get("/products")
def list_products(
    key: ReadKey,
    request: Request,
    db: DbSession,
    sku: Annotated[Sku | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[ProductOut]:
    currency = request.app.state.settings.currency
    if sku is not None:
        rows = list(db.scalars(select(Product).where(Product.sku == sku)))
    else:
        rows = products.list_products(db, status=None, q=None, limit=limit, offset=offset)
    return [product_out(p, currency) for p in rows]


@router.get("/products/{product_id}")
def get_product(product_id: uuid.UUID, key: ReadKey, request: Request, db: DbSession) -> ProductOut:
    return product_out(found(db, product_id), request.app.state.settings.currency)


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(
    body: IntegrationProductIn, key: WriteKey, request: Request, db: DbSession
) -> ProductOut:
    """Always a draft: only an admin publishes."""
    try:
        product = products.create_product(db, body, source="integration")
    except products.DuplicateSku as exc:
        raise duplicate(exc) from None
    db.commit()
    return product_out(product, request.app.state.settings.currency)


@router.put("/products/{product_id}")
def update_product(
    product_id: uuid.UUID,
    body: IntegrationProductUpdate,
    key: WriteKey,
    request: Request,
    db: DbSession,
) -> ProductOut:
    product = found(db, product_id)
    if product.source != "integration" or product.status != "draft":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only drafts added through the API can be changed"
        )
    try:
        products.update_product(db, product, body, expected_version=body.version)
    except products.StaleProduct:
        raise stale() from None
    except products.DuplicateSku as exc:
        raise duplicate(exc) from None
    db.commit()
    return product_out(product, request.app.state.settings.currency)
