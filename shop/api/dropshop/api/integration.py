"""Integration API for other apps (DropGenius), with an API key. It can read products and
create or update them; it can never delete, and new products default to draft. It can read
orders for analytics, without any personal data (Phase 11a)."""

import base64
import json
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select, tuple_
from sqlalchemy.orm import selectinload

from dropshop.api.admin_products import duplicate, found, product_out, stale
from dropshop.deps import DbSession, ReadKey, WriteKey
from dropshop.models import Order, Product
from dropshop.schemas import (
    IntegrationOrderOut,
    IntegrationOrdersPage,
    IntegrationProductIn,
    IntegrationProductUpdate,
    ProductOut,
    Sku,
)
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


def _encode_cursor(order: Order) -> str:
    raw = json.dumps([order.updated_at.isoformat(), str(order.id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        when, order_id = json.loads(base64.urlsafe_b64decode(padded))
        return datetime.fromisoformat(when), uuid.UUID(order_id)
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid cursor") from None


@router.get("/orders")
def list_orders(
    key: ReadKey,
    db: DbSession,
    updated_since: Annotated[datetime | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> IntegrationOrdersPage:
    """Orders oldest change first, for analytics. No name, email, address or token: only
    status, money, country, times and items."""
    query = select(Order).options(selectinload(Order.items))
    if updated_since is not None:
        query = query.where(Order.updated_at >= updated_since)
    if cursor is not None:
        after = _decode_cursor(cursor)
        query = query.where(tuple_(Order.updated_at, Order.id) > tuple_(*after))
    rows = list(db.scalars(query.order_by(Order.updated_at, Order.id).limit(limit + 1)))
    page, more = rows[:limit], len(rows) > limit
    return IntegrationOrdersPage(
        orders=[IntegrationOrderOut.model_validate(o) for o in page],
        next_cursor=_encode_cursor(page[-1]) if more and page else None,
    )
