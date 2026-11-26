"""Public storefront: catalog, placing an order, viewing and paying it (test mode)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from sqlalchemy import select

from dropshop.deps import DbSession
from dropshop.models import Order, Product
from dropshop.schemas import OrderIn, OrderOut, PlacedOrderOut, StoreProductOut
from dropshop.services import orders

router = APIRouter(prefix="/api/v1/store", tags=["store"])

OrderToken = Annotated[str | None, Header(alias="X-Order-Token", max_length=200)]


def store_product(product: Product, currency: str) -> StoreProductOut:
    return StoreProductOut(
        id=product.id,
        name=product.name,
        description=product.description,
        price=product.price,
        currency=currency,
        stock=product.stock,
        image_url=product.image_url,
    )


@router.get("/products")
def list_products(
    request: Request,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[StoreProductOut]:
    rows = db.scalars(
        select(Product)
        .where(Product.status == "published")
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(limit)
        .offset(offset)
    )
    currency = request.app.state.settings.currency
    return [store_product(p, currency) for p in rows]


@router.get("/products/{product_id}")
def get_product(product_id: uuid.UUID, request: Request, db: DbSession) -> StoreProductOut:
    product = db.get(Product, product_id)
    if product is None or product.status != "published":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return store_product(product, request.app.state.settings.currency)


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def place_order(body: OrderIn, request: Request, db: DbSession) -> PlacedOrderOut:
    client = request.client.host if request.client else "unknown"
    if not request.app.state.order_limiter.allow(client):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many orders. Try again in a minute."
        )
    # Release stock held by expired unpaid orders first, in its own short transaction (so
    # two shoppers never hold each other's locks).
    orders.expire_pending(db)
    db.commit()
    try:
        order, token = orders.place_order(db, body, currency=request.app.state.settings.currency)
    except orders.OutOfStock as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, {"code": "out_of_stock", "message": str(exc)}
        ) from None
    except orders.NotAvailable as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, {"code": "not_available", "message": str(exc)}
        ) from None
    db.commit()
    return PlacedOrderOut(order=OrderOut.model_validate(order), token=token)


def owned(db: DbSession, order_id: uuid.UUID, token: str | None) -> Order:
    """404 without the order's own token: nothing reveals that the order exists."""
    order = orders.get_by_token(db, order_id, token) if token else None
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


@router.get("/orders/{order_id}")
def get_order(order_id: uuid.UUID, db: DbSession, token: OrderToken = None) -> OrderOut:
    return OrderOut.model_validate(owned(db, order_id, token))


@router.post("/orders/{order_id}/pay")
def pay_order(order_id: uuid.UUID, db: DbSession, token: OrderToken = None) -> OrderOut:
    """Test mode: marks the order paid. No payment details are asked for or stored."""
    order = owned(db, order_id, token)
    try:
        orders.pay(db, order)
    except orders.Expired:
        db.commit()  # keep the cancellation and the returned stock
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This order expired. Please order again."
        ) from None
    except orders.InvalidTransition:
        raise HTTPException(status.HTTP_409_CONFLICT, "This order can no longer be paid") from None
    db.commit()
    return OrderOut.model_validate(order)
